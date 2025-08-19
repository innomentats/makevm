from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # VM Configurations
    VM_CONF_VCPUS: int = 1
    VM_CONF_MEMORY: int = 4096
    VM_CONF_DISK_SIZE: str = "40G"
    VM_CONF_NETWORK: str = "network=default"

    # OS Configurations
    UBUNTU_VERSION: str = "24.04"
    UBUNTU_CODENAME: str = "noble"

    # Image Configurations
    UBUNTU_BASE_URL: str = "https://cloud-images.ubuntu.com"

    # Libvirt Configurations
    LIBVIRT_STORAGE_POOL_NAME: str = "default"
    LIBVIRT_STORAGE_POOL_PATH: Path = Path("/var/lib/libvirt/images")

    @property
    def base_image_filename(self) -> str:
        """The name of the base image file as it is stored on disk."""
        return f"ubuntu-{self.UBUNTU_VERSION}-server-cloudimg-amd64-base.img"

    @property
    def base_image_url(self) -> str:
        """The URL from which to download the base image."""
        download_filename = f"{self.UBUNTU_CODENAME}-server-cloudimg-amd64.img"
        return f"{self.UBUNTU_BASE_URL}/{self.UBUNTU_CODENAME}/current/{download_filename}"

    @property
    def base_image_path(self) -> Path:
        """The full path where the base image is stored."""
        return self.LIBVIRT_STORAGE_POOL_PATH / self.base_image_filename

    @property
    def seed_image_filename(self) -> str:
        """The name of the seed image file."""
        return "seed.img"

    @property
    def seed_image_path(self) -> Path:
        """The full path where the seed image is stored."""
        return self.LIBVIRT_STORAGE_POOL_PATH / self.seed_image_filename

    @property
    def ubuntu_os_variant(self) -> str:
        """The OS variant string for libvirt."""
        return f"ubuntu{self.UBUNTU_VERSION}"


settings = Settings()
