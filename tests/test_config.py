from pathlib import Path
import os

def test_settings_load_from_env(tmp_path: Path):
    """
    Tests that the settings module correctly loads configuration from an .env file.
    """
    # Create a dummy .env file
    env_content = """
VM_CONF_VCPUS=2
VM_CONF_MEMORY=2048
UBUNTU_VERSION="22.04"
LIBVIRT_STORAGE_POOL_PATH="/tmp/libvirt/images"
"""
    env_file = tmp_path / ".env"
    env_file.write_text(env_content)

    # Change directory to where the .env file is so pydantic can find it
    original_cwd = Path.cwd()
    os.chdir(tmp_path)

    # Late import to allow .env to be in the right place
    from vmtool.config import Settings

    # Instantiate settings to trigger loading from .env
    settings = Settings()

    # Assertions
    assert settings.VM_CONF_VCPUS == 2
    assert settings.VM_CONF_MEMORY == 2048
    assert settings.UBUNTU_VERSION == "22.04"
    assert settings.LIBVIRT_STORAGE_POOL_PATH == Path("/tmp/libvirt/images")

    # Test derived properties
    assert settings.ubuntu_os_variant == "ubuntu22.04"
    assert settings.base_image_filename == "ubuntu-22.04-server-cloudimg-amd64-base.img"
    assert settings.base_image_path == Path("/tmp/libvirt/images/ubuntu-22.04-server-cloudimg-amd64-base.img")

    # Restore CWD
    os.chdir(original_cwd)


def test_default_settings():
    """
    Tests that settings fall back to defaults when no .env is present.
    """
    # Assuming no .env file in the default test running directory
    from vmtool.config import settings
    assert settings.VM_CONF_VCPUS == 1
    assert settings.VM_CONF_MEMORY == 4096
    assert settings.UBUNTU_VERSION == "24.04"
    assert settings.base_image_url == "https://cloud-images.ubuntu.com/noble/current/noble-server-cloudimg-amd64.img"
