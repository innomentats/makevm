"""Cloud-init seed image management."""

import asyncio
import tempfile
from pathlib import Path
from typing import Any

import aiofiles
import structlog
import yaml

from .config import MakevmSettings
from .libvirt_client import LibvirtClient

logger = structlog.get_logger(__name__)


class SeedImageError(Exception):
    """Custom exception for seed image operations."""

    pass


class SeedImageManager:
    """Manages cloud-init seed images."""

    def __init__(self, config: MakevmSettings, libvirt_client: LibvirtClient) -> None:
        self.config = config
        self.libvirt_client = libvirt_client

    async def prepare_seed_image(
        self, user_data: dict[str, Any] | None = None
    ) -> Path:
        """Prepare cloud-init seed image."""
        seed_image_path = self.config.seed_image_path

        if seed_image_path.exists():
            logger.info(
                "Seed image already exists, skipping creation",
                path=str(seed_image_path),
            )
            return seed_image_path

        if user_data is None:
            user_data = self.config.cloud_init.user_data_template

        logger.info("Creating cloud-init seed image", path=str(seed_image_path))

        await self._create_seed_image(user_data, seed_image_path)

        await self.libvirt_client.refresh_storage_pool(
            self.config.libvirt.storage_pool_name
        )

        logger.info("Seed image prepared successfully", path=str(seed_image_path))
        return seed_image_path

    async def _create_seed_image(
        self, user_data: dict[str, Any], output_path: Path
    ) -> None:
        """Create cloud-init seed image using cloud-localds equivalent."""
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            user_data_path = temp_path / "user-data"
            user_data_yaml = "#cloud-config\n" + yaml.dump(
                user_data, default_flow_style=False
            )

            async with aiofiles.open(user_data_path, "w") as f:
                await f.write(user_data_yaml)

            meta_data_path = temp_path / "meta-data"
            meta_data_content = "instance-id: makevm-seed\nlocal-hostname: makevm\n"

            async with aiofiles.open(meta_data_path, "w") as f:
                await f.write(meta_data_content)

            await self._create_iso_image(temp_path, output_path)

    async def _create_iso_image(self, source_dir: Path, output_path: Path) -> None:
        """Create ISO image from source directory."""
        iso_tools = [
            [
                "genisoimage",
                "-output",
                str(output_path),
                "-volid",
                "cidata",
                "-joliet",
                "-rock",
                str(source_dir),
            ],
            [
                "mkisofs",
                "-o",
                str(output_path),
                "-V",
                "cidata",
                "-J",
                "-R",
                str(source_dir),
            ],
            [
                "xorriso",
                "-as",
                "mkisofs",
                "-o",
                str(output_path),
                "-V",
                "cidata",
                "-J",
                "-R",
                str(source_dir),
            ],
        ]

        last_error = None
        for tool_cmd in iso_tools:
            try:
                process = await asyncio.create_subprocess_exec(
                    *tool_cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, stderr = await process.communicate()

                if process.returncode == 0:
                    logger.info(
                        "ISO image created successfully",
                        tool=tool_cmd[0],
                        path=str(output_path),
                    )
                    return
                else:
                    logger.warning(
                        "ISO tool failed",
                        tool=tool_cmd[0],
                        returncode=process.returncode,
                        stderr=stderr.decode(),
                    )
                    last_error = (
                        f"{tool_cmd[0]} failed with return code {process.returncode}"
                    )

            except FileNotFoundError:
                logger.debug("ISO tool not found", tool=tool_cmd[0])
                last_error = f"{tool_cmd[0]} not found"
                continue
            except Exception as e:
                logger.warning("ISO tool error", tool=tool_cmd[0], error=str(e))
                last_error = f"{tool_cmd[0]} error: {e}"
                continue

        try:
            await self._create_iso_python(source_dir, output_path)
            return
        except Exception as e:
            logger.error("Python ISO creation failed", error=str(e))
            last_error = f"Python ISO creation failed: {e}"

        raise SeedImageError(f"Failed to create ISO image: {last_error}")

    async def _create_iso_python(self, source_dir: Path, output_path: Path) -> None:
        """Create ISO image using Python (fallback method)."""
        try:
            import pycdlib  # type: ignore[import-not-found]
        except ImportError:
            raise SeedImageError("pycdlib not available for ISO creation") from None

        iso = pycdlib.PyCdlib()
        iso.new(interchange_level=1)

        for file_path in source_dir.iterdir():
            if file_path.is_file():
                with open(file_path, "rb") as f:
                    iso.add_fp(
                        f,
                        length=file_path.stat().st_size,
                        file_path=f"/{file_path.name.upper()}",
                    )

        with open(output_path, "wb") as f:
            iso.write_fp(f)

        iso.close()
        logger.info("ISO image created with pycdlib", path=str(output_path))

    async def load_user_data_template(
        self, template_path: Path | None = None
    ) -> dict[str, Any]:
        """Load user-data template from file."""
        if template_path is None:
            template_path = Path("cloud-init/user-data.yaml")

        if not template_path.exists():
            logger.info("No user-data template found, using default configuration")
            return self.config.cloud_init.user_data_template

        logger.info("Loading user-data template", path=str(template_path))

        try:
            async with aiofiles.open(template_path) as f:
                content = await f.read()

            if content.startswith("#cloud-config"):
                content = content.split("\n", 1)[1] if "\n" in content else ""

            user_data = yaml.safe_load(content)
            logger.info(
                "User-data template loaded successfully",
                keys=list(user_data.keys()) if user_data else [],
            )
            return user_data or {}

        except Exception as e:
            logger.error(
                "Failed to load user-data template",
                path=str(template_path),
                error=str(e),
            )
            raise SeedImageError(f"Failed to load user-data template: {e}") from e

    def get_seed_image_info(self) -> dict[str, Any]:
        """Get information about the seed image."""
        seed_image_path = self.config.seed_image_path

        if not seed_image_path.exists():
            return {"exists": False}

        stat = seed_image_path.stat()
        return {
            "exists": True,
            "path": str(seed_image_path),
            "size": stat.st_size,
            "modified": stat.st_mtime,
            "filename": self.config.cloud_init.seed_image_name,
        }

    async def show_user_data_template(
        self, template_path: Path | None = None
    ) -> str:
        """Show the current user-data template."""
        user_data = await self.load_user_data_template(template_path)
        return "#cloud-config\n" + yaml.dump(user_data, default_flow_style=False)
