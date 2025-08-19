"""Virtual machine management."""

import asyncio
import subprocess
from pathlib import Path
from typing import Any

import structlog

from .config import MakevmSettings
from .libvirt_client import LibvirtClient

logger = structlog.get_logger(__name__)


class VMError(Exception):
    """Custom exception for VM operations."""

    pass


class VMManager:
    """Manages virtual machine creation and lifecycle."""

    def __init__(self, config: MakevmSettings, libvirt_client: LibvirtClient) -> None:
        self.config = config
        self.libvirt_client = libvirt_client

    async def create_vm(self, vm_name: str) -> None:
        """Create a new virtual machine."""
        if not vm_name:
            raise VMError("VM name cannot be empty")

        if not vm_name.replace("-", "").replace("_", "").isalnum():
            raise VMError(
                "VM name must contain only alphanumeric characters, hyphens, and underscores"
            )

        vm_disk_path = self.config.vm_disk_path(vm_name)
        base_image_path = self.config.base_image_path
        seed_image_path = self.config.seed_image_path

        if await self.libvirt_client.vm_exists(vm_name):
            raise VMError(f"VM '{vm_name}' already exists")

        if vm_disk_path.exists():
            raise VMError(f"VM disk already exists: {vm_disk_path}")

        if not base_image_path.exists():
            raise VMError(
                f"Base image does not exist: {base_image_path}. Run 'makevm prepare-base' first."
            )

        if not seed_image_path.exists():
            raise VMError(
                f"Seed image does not exist: {seed_image_path}. Run 'makevm prepare-seed' first."
            )

        logger.info("Creating VM", vm_name=vm_name, disk_path=str(vm_disk_path))

        try:
            await self._create_vm_disk(base_image_path, vm_disk_path)

            await self._resize_vm_disk(vm_disk_path, self.config.vm.disk_size)

            await self.libvirt_client.create_vm(
                name=vm_name,
                vcpus=self.config.vm.vcpus,
                memory=self.config.vm.memory,
                disk_path=vm_disk_path,
                cdrom_path=seed_image_path,
                network=self.config.vm.network,
                os_variant=self.config.ubuntu.os_variant,
            )

            logger.info("VM created successfully", vm_name=vm_name)

        except Exception as e:
            if vm_disk_path.exists():
                try:
                    vm_disk_path.unlink()
                    logger.info(
                        "Cleaned up VM disk after failure", path=str(vm_disk_path)
                    )
                except Exception as cleanup_error:
                    logger.warning(
                        "Failed to clean up VM disk",
                        path=str(vm_disk_path),
                        error=str(cleanup_error),
                    )

            logger.error("Failed to create VM", vm_name=vm_name, error=str(e))
            raise VMError(f"Failed to create VM '{vm_name}': {e}") from e

    async def _create_vm_disk(self, base_image_path: Path, vm_disk_path: Path) -> None:
        """Create VM disk with backing file."""
        logger.info(
            "Creating VM disk with backing file",
            base_image=str(base_image_path),
            vm_disk=str(vm_disk_path),
        )

        vm_disk_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            "qemu-img",
            "create",
            "-f",
            "qcow2",
            "-F",
            "qcow2",
            "-o",
            f"backing_file={base_image_path}",
            str(vm_disk_path),
        ]

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                error_msg = stderr.decode().strip()
                raise VMError(f"qemu-img create failed: {error_msg}")

            logger.info("VM disk created successfully", path=str(vm_disk_path))

        except FileNotFoundError:
            raise VMError(
                "qemu-img command not found. Please install qemu-utils package."
            ) from None
        except Exception as e:
            raise VMError(f"Failed to create VM disk: {e}") from e

    async def _resize_vm_disk(self, vm_disk_path: Path, size: str) -> None:
        """Resize VM disk to specified size."""
        logger.info("Resizing VM disk", path=str(vm_disk_path), size=size)

        cmd = ["qemu-img", "resize", str(vm_disk_path), size]

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                error_msg = stderr.decode().strip()
                raise VMError(f"qemu-img resize failed: {error_msg}")

            logger.info(
                "VM disk resized successfully", path=str(vm_disk_path), size=size
            )

        except FileNotFoundError:
            raise VMError(
                "qemu-img command not found. Please install qemu-utils package."
            ) from None
        except Exception as e:
            raise VMError(f"Failed to resize VM disk: {e}") from e

    async def get_vm_status(self, vm_name: str) -> dict[str, Any]:
        """Get VM status and information."""
        if not await self.libvirt_client.vm_exists(vm_name):
            return {"exists": False}

        try:
            vm_info = await self.libvirt_client.get_vm_info(vm_name)
            vm_disk_path = self.config.vm_disk_path(vm_name)

            disk_info = {}
            if vm_disk_path.exists():
                stat = vm_disk_path.stat()
                disk_info = {
                    "path": str(vm_disk_path),
                    "size": stat.st_size,
                    "modified": stat.st_mtime,
                }

            return {
                "exists": True,
                "name": vm_name,
                "state": vm_info["state"],
                "memory": vm_info["memory"],
                "vcpus": vm_info["vcpus"],
                "disk": disk_info,
            }

        except Exception as e:
            logger.error("Failed to get VM status", vm_name=vm_name, error=str(e))
            return {"exists": True, "error": str(e)}

    async def list_vms(self) -> list[dict[str, Any]]:
        """List all VMs managed by this system."""
        vm_disks = []
        storage_path = self.config.libvirt.storage_pool_path

        if storage_path.exists():
            for disk_file in storage_path.glob("*.img"):
                if disk_file.name not in [
                    self.config.ubuntu.base_image_filename,
                    self.config.cloud_init.seed_image_name,
                ]:
                    vm_name = disk_file.stem
                    vm_status = await self.get_vm_status(vm_name)
                    vm_disks.append(vm_status)

        return vm_disks

    def validate_dependencies(self) -> list[str]:
        """Validate that required dependencies are available."""
        missing_deps = []

        try:
            subprocess.run(["qemu-img", "--version"], capture_output=True, check=True)
        except (FileNotFoundError, subprocess.CalledProcessError):
            missing_deps.append("qemu-img (install qemu-utils package)")

        iso_tools = ["genisoimage", "mkisofs", "xorriso"]
        iso_available = False
        for tool in iso_tools:
            try:
                subprocess.run([tool, "--version"], capture_output=True, check=True)
                iso_available = True
                break
            except (FileNotFoundError, subprocess.CalledProcessError):
                continue

        if not iso_available:
            missing_deps.append(
                "ISO creation tool (install genisoimage, mkisofs, or xorriso)"
            )

        return missing_deps
