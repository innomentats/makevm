"""Configuration management for makevm."""

import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class VMConfiguration(BaseModel):
    """VM hardware configuration."""

    vcpus: int = Field(default=1, ge=1, le=32)
    memory: int = Field(default=4096, ge=512, le=65536)  # MB
    disk_size: str = Field(default="40G", pattern=r"^\d+[GMK]$")
    network: str = Field(default="network=default")


class UbuntuConfiguration(BaseModel):
    """Ubuntu image configuration."""

    version: str = Field(default="24.04")
    codename: str = Field(default="noble")
    base_url: str = Field(
        default="https://mirrors.tuna.tsinghua.edu.cn/ubuntu-cloud-images"
    )
    fallback_url: str = Field(default="https://cloud-images.ubuntu.com")

    @field_validator("codename")
    @classmethod
    def validate_codename_version_match(cls, v: str, info: Any) -> str:
        """Validate that codename matches version."""
        version_codename_map = {
            "24.04": "noble",
            "22.04": "jammy",
            "20.04": "focal",
        }
        version = info.data.get("version", "24.04") if info.data else "24.04"
        expected_codename = version_codename_map.get(version)
        if expected_codename and v != expected_codename:
            raise ValueError(
                f"Codename '{v}' does not match version '{version}'. Expected '{expected_codename}'"
            )
        return v

    @property
    def base_image_filename(self) -> str:
        """Generate base image filename."""
        return f"ubuntu-{self.version}-server-cloudimg-amd64-base.img"

    @property
    def os_variant(self) -> str:
        """Generate OS variant for virt-install."""
        return f"ubuntu{self.version}"

    @property
    def image_url(self) -> str:
        """Generate image download URL."""
        return f"{self.base_url}/{self.codename}/current/{self.codename}-server-cloudimg-amd64.img"

    @property
    def fallback_image_url(self) -> str:
        """Generate fallback image download URL."""
        return f"{self.fallback_url}/{self.codename}/current/{self.codename}-server-cloudimg-amd64.img"


class LibvirtConfiguration(BaseModel):
    """Libvirt storage configuration."""

    storage_pool_name: str = Field(default="default")
    storage_pool_path: Path = Field(default=Path("/var/lib/libvirt/images"))

    @field_validator("storage_pool_path")
    @classmethod
    def validate_storage_path(cls, v: Path) -> Path:
        """Validate storage path exists and is writable."""
        if not v.exists():
            raise ValueError(f"Storage pool path does not exist: {v}")
        if not os.access(v, os.W_OK):
            raise ValueError(f"Storage pool path is not writable: {v}")
        return v


class CloudInitConfiguration(BaseModel):
    """Cloud-init configuration."""

    seed_image_name: str = Field(default="seed.img")
    default_password: str = Field(default="ubuntu")
    ssh_pwauth: bool = Field(default=True)
    password_expire: bool = Field(default=False)
    ssh_authorized_keys: list[str] = Field(default_factory=list)

    @property
    def user_data_template(self) -> dict[str, Any]:
        """Generate user-data template."""
        return {
            "password": self.default_password,
            "chpasswd": {"expire": self.password_expire},
            "ssh_pwauth": self.ssh_pwauth,
            "ssh_authorized_keys": self.ssh_authorized_keys,
        }


class MakevmSettings(BaseSettings):
    """Main makevm configuration settings."""

    model_config = SettingsConfigDict(
        env_prefix="MAKEVM_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        env_nested_delimiter="__",
    )

    vm: VMConfiguration = Field(default_factory=VMConfiguration)
    ubuntu: UbuntuConfiguration = Field(default_factory=UbuntuConfiguration)
    libvirt: LibvirtConfiguration = Field(default_factory=LibvirtConfiguration)
    cloud_init: CloudInitConfiguration = Field(default_factory=CloudInitConfiguration)

    debug: bool = Field(default=False)
    dry_run: bool = Field(default=False)
    config_file: Path | None = Field(default=None)

    @property
    def base_image_path(self) -> Path:
        """Get full path to base image."""
        return self.libvirt.storage_pool_path / self.ubuntu.base_image_filename

    @property
    def seed_image_path(self) -> Path:
        """Get full path to seed image."""
        return self.libvirt.storage_pool_path / self.cloud_init.seed_image_name

    def vm_disk_path(self, vm_name: str) -> Path:
        """Get full path to VM disk."""
        return self.libvirt.storage_pool_path / f"{vm_name}.img"


def load_config(config_file: Path | None = None) -> MakevmSettings:
    """Load configuration from file and environment."""
    if config_file and config_file.exists():
        import os
        from dotenv import load_dotenv
        load_dotenv(config_file)
        return MakevmSettings()
    return MakevmSettings()
