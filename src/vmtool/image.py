import asyncio
import httpx
import structlog
import subprocess
from pathlib import Path
import importlib.resources

from vmtool.config import settings
from vmtool.hypervisor import LibvirtHypervisor

log = structlog.get_logger()

async def download_file(url: str, dest: Path) -> None:
    """Download a file asynchronously."""
    log.info("Downloading file...", url=url, destination=str(dest))
    async with httpx.AsyncClient(follow_redirects=True) as client:
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with open(dest, "wb") as f:
                async with client.stream("GET", url, timeout=None) as response:
                    response.raise_for_status()
                    total_size = int(response.headers.get("content-length", 0))
                    log.info("Download started.", size_bytes=total_size)

                    downloaded_bytes = 0
                    for chunk in response.aiter_bytes():
                        f.write(chunk)
                        downloaded_bytes += len(chunk)
                        if total_size > 0:
                            progress = (downloaded_bytes / total_size) * 100
                            if downloaded_bytes % (1024 * 1024 * 10) == 0:  # Log every 10MB
                                log.info(f"Download progress: {progress:.2f}%")

            log.info("File downloaded successfully.", destination=str(dest))
        except httpx.HTTPStatusError as e:
            log.error("HTTP error while downloading file.", url=url, status_code=e.response.status_code)
            raise
        except Exception as e:
            log.error("An error occurred during download.", url=url, error=e)
            if dest.exists():
                dest.unlink()  # Clean up partial download
            raise

async def prepare_base_image() -> None:
    """
    Ensures the base image is downloaded and available in the libvirt storage pool.
    """
    log.info("Starting base image preparation...")

    try:
        with LibvirtHypervisor() as hypervisor:
            vol_exists = hypervisor.storage_vol_exists(
                pool_name=settings.LIBVIRT_STORAGE_POOL_NAME,
                vol_name=settings.base_image_filename,
            )
    except Exception as e:
        log.error("Could not check libvirt for base image. Aborting.", error=e, exc_info=True)
        return

    if vol_exists:
        log.info("Base image already exists in libvirt storage pool.", volume=settings.base_image_filename)
        if not settings.base_image_path.exists():
            log.warning("Image volume exists in libvirt but file is missing! Refreshing pool to fix state.", path=str(settings.base_image_path))
            try:
                with LibvirtHypervisor() as hypervisor:
                    hypervisor.refresh_storage_pool(settings.LIBVIRT_STORAGE_POOL_NAME)
            except Exception as e:
                log.error("Failed to refresh storage pool.", error=e, exc_info=True)
        return

    if settings.base_image_path.exists():
        log.info("Base image file found on disk, but not in libvirt. Refreshing pool.", path=str(settings.base_image_path))
    else:
        log.info("Base image not found. Downloading...", url=settings.base_image_url)
        try:
            await download_file(settings.base_image_url, settings.base_image_path)
        except Exception as e:
            log.error("Failed to download base image.", error=e, exc_info=True)
            return

    try:
        with LibvirtHypervisor() as hypervisor:
            hypervisor.refresh_storage_pool(settings.LIBVIRT_STORAGE_POOL_NAME)
        log.info("Base image is ready.")
    except Exception as e:
        log.error("Failed to refresh storage pool after obtaining image.", error=e, exc_info=True)


def prepare_seed_image() -> None:
    """
    Creates the cloud-init seed image.
    """
    log.info("Starting seed image preparation...")

    try:
        with LibvirtHypervisor() as hypervisor:
            vol_exists = hypervisor.storage_vol_exists(
                pool_name=settings.LIBVIRT_STORAGE_POOL_NAME,
                vol_name=settings.seed_image_filename,
            )
    except Exception as e:
        log.error("Could not check libvirt for seed image. Aborting.", error=e, exc_info=True)
        return

    if vol_exists:
        log.info("Seed image already exists in libvirt storage pool.", volume=settings.seed_image_filename)
        return

    log.info("Seed image not found. Creating...")

    # Get path to user-data.yaml template
    try:
        with importlib.resources.path("vmtool.templates", "user-data.yaml") as user_data_path:
            cmd = [
                "cloud-localds",
                str(settings.seed_image_path),
                str(user_data_path),
            ]
            log.info("Running cloud-localds to create seed image.", command=" ".join(cmd))

            result = subprocess.run(cmd, capture_output=True, text=True, check=False)

            if result.returncode != 0:
                log.error(
                    "cloud-localds command failed.",
                    returncode=result.returncode,
                    stdout=result.stdout,
                    stderr=result.stderr,
                )
                return
            log.info("cloud-localds command successful.", stdout=result.stdout)

    except FileNotFoundError:
        log.error("user-data.yaml template not found.")
        return
    except Exception as e:
        log.error("An error occurred while creating the seed image.", error=e, exc_info=True)
        return

    # Refresh the storage pool
    try:
        with LibvirtHypervisor() as hypervisor:
            hypervisor.refresh_storage_pool(settings.LIBVIRT_STORAGE_POOL_NAME)
        log.info("Seed image is ready.")
    except Exception as e:
        log.error("Failed to refresh storage pool after creating seed image.", error=e, exc_info=True)
