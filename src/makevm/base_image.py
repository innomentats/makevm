"""Base image management for Ubuntu cloud images."""

import asyncio
import hashlib
from pathlib import Path
from typing import Any, Optional

import aiofiles
import aiohttp
import structlog

from .config import MakevmSettings
from .libvirt_client import LibvirtClient

logger = structlog.get_logger(__name__)


class BaseImageError(Exception):
    """Custom exception for base image operations."""

    pass


class BaseImageManager:
    """Manages Ubuntu cloud base images."""

    def __init__(self, config: MakevmSettings, libvirt_client: LibvirtClient) -> None:
        self.config = config
        self.libvirt_client = libvirt_client

    async def prepare_base_image(self) -> Path:
        """Prepare Ubuntu cloud base image."""
        base_image_path = self.config.base_image_path

        if base_image_path.exists():
            logger.info(
                "Base image already exists, skipping download",
                path=str(base_image_path),
            )
            return base_image_path

        logger.info(
            "Downloading Ubuntu cloud base image",
            url=self.config.ubuntu.image_url,
            path=str(base_image_path),
        )

        try:
            await self._download_image(self.config.ubuntu.image_url, base_image_path)
        except Exception as e:
            logger.warning(
                "Primary download failed, trying fallback",
                error=str(e),
                fallback_url=self.config.ubuntu.fallback_image_url,
            )
            try:
                await self._download_image(
                    self.config.ubuntu.fallback_image_url, base_image_path
                )
            except Exception as fallback_error:
                logger.error("Fallback download also failed", error=str(fallback_error))
                raise BaseImageError(
                    f"Failed to download base image: {fallback_error}"
                ) from fallback_error

        await self.libvirt_client.refresh_storage_pool(
            self.config.libvirt.storage_pool_name
        )

        logger.info("Base image prepared successfully", path=str(base_image_path))
        return base_image_path

    async def _download_image(self, url: str, destination: Path) -> None:
        """Download image from URL to destination."""
        destination.parent.mkdir(parents=True, exist_ok=True)

        temp_path = destination.with_suffix(destination.suffix + ".tmp")

        try:
            async with aiohttp.ClientSession() as session:
                response = await session.get(url)
                async with response:
                    response.raise_for_status()

                    total_size = int(response.headers.get("content-length", 0))
                    downloaded = 0

                    logger.info("Starting download", url=url, total_size=total_size)

                    async with aiofiles.open(temp_path, "wb") as f:
                        while True:
                            chunk = await response.content.read(8192)
                            if not chunk:
                                break
                            await f.write(chunk)
                            downloaded += len(chunk)

                            if total_size > 0:
                                progress = (downloaded / total_size) * 100
                                if (
                                    downloaded % (1024 * 1024 * 10) == 0
                                ):  # Log every 10MB
                                    logger.info(
                                        "Download progress",
                                        progress=f"{progress:.1f}%",
                                        downloaded=downloaded,
                                        total=total_size,
                                    )

            temp_path.rename(destination)
            logger.info(
                "Download completed", url=url, path=str(destination), size=downloaded
            )

        except Exception as e:
            if temp_path.exists():
                temp_path.unlink()
            raise BaseImageError(f"Download failed: {e}") from e

    async def verify_base_image(self, expected_hash: str | None = None) -> bool:
        """Verify base image integrity."""
        base_image_path = self.config.base_image_path

        if not base_image_path.exists():
            logger.error("Base image does not exist", path=str(base_image_path))
            return False

        if expected_hash:
            logger.info("Verifying base image hash", path=str(base_image_path))
            actual_hash = await self._calculate_file_hash(base_image_path)

            if actual_hash != expected_hash:
                logger.error(
                    "Base image hash mismatch",
                    expected=expected_hash,
                    actual=actual_hash,
                )
                return False

            logger.info("Base image hash verified", hash=actual_hash)

        file_size = base_image_path.stat().st_size
        if file_size < 1024 * 1024:  # Less than 1MB is suspicious
            logger.error("Base image file too small", size=file_size)
            return False

        logger.info(
            "Base image verification passed", path=str(base_image_path), size=file_size
        )
        return True

    async def _calculate_file_hash(self, file_path: Path) -> str:
        """Calculate SHA256 hash of file."""
        hash_sha256 = hashlib.sha256()

        async with aiofiles.open(file_path, "rb") as f:
            while chunk := await f.read(8192):
                hash_sha256.update(chunk)

        return hash_sha256.hexdigest()

    def get_base_image_info(self) -> dict[str, Any]:
        """Get information about the base image."""
        base_image_path = self.config.base_image_path

        if not base_image_path.exists():
            return {"exists": False}

        stat = base_image_path.stat()
        return {
            "exists": True,
            "path": str(base_image_path),
            "size": stat.st_size,
            "modified": stat.st_mtime,
            "url": self.config.ubuntu.image_url,
            "filename": self.config.ubuntu.base_image_filename,
        }
