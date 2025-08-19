"""Tests for configuration management."""

import os
import tempfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from makevm.config import MakevmSettings, VMConfiguration, UbuntuConfiguration, load_config


def test_vm_configuration_defaults():
    """Test VM configuration defaults."""
    config = VMConfiguration()
    assert config.vcpus == 1
    assert config.memory == 4096
    assert config.disk_size == "40G"
    assert config.network == "network=default"


def test_vm_configuration_validation():
    """Test VM configuration validation."""
    config = VMConfiguration(vcpus=4, memory=8192, disk_size="100G")
    assert config.vcpus == 4
    assert config.memory == 8192
    
    with pytest.raises(ValidationError):
        VMConfiguration(vcpus=0)
    
    with pytest.raises(ValidationError):
        VMConfiguration(vcpus=100)
    
    with pytest.raises(ValidationError):
        VMConfiguration(memory=100)  # Too low
    
    with pytest.raises(ValidationError):
        VMConfiguration(disk_size="invalid")


def test_ubuntu_configuration():
    """Test Ubuntu configuration."""
    config = UbuntuConfiguration()
    assert config.version == "24.04"
    assert config.codename == "noble"
    assert config.base_image_filename == "ubuntu-24.04-server-cloudimg-amd64-base.img"
    assert config.os_variant == "ubuntu24.04"
    assert "noble" in config.image_url


def test_ubuntu_codename_validation():
    """Test Ubuntu codename validation."""
    config = UbuntuConfiguration(version="22.04", codename="jammy")
    assert config.version == "22.04"
    assert config.codename == "jammy"
    
    with pytest.raises(ValidationError):
        UbuntuConfiguration(version="24.04", codename="jammy")


def test_makevm_settings_paths(temp_dir):
    """Test MakevmSettings path generation."""
    storage_path = temp_dir / "storage"
    storage_path.mkdir()
    
    config = MakevmSettings()
    config.libvirt.storage_pool_path = storage_path
    
    base_path = config.base_image_path
    seed_path = config.seed_image_path
    vm_path = config.vm_disk_path("test-vm")
    
    assert base_path.parent == storage_path
    assert seed_path.parent == storage_path
    assert vm_path.parent == storage_path
    assert vm_path.name == "test-vm.img"


def test_load_config_from_env():
    """Test loading configuration from environment variables."""
    env_vars = {
        "MAKEVM_VM__VCPUS": "8",
        "MAKEVM_VM__MEMORY": "16384",
        "MAKEVM_UBUNTU__VERSION": "22.04",
        "MAKEVM_UBUNTU__CODENAME": "jammy",
        "MAKEVM_DEBUG": "true"
    }
    
    original_env = {}
    for key, value in env_vars.items():
        original_env[key] = os.environ.get(key)
        os.environ[key] = value
    
    try:
        config = load_config()
        assert config.vm.vcpus == 8
        assert config.vm.memory == 16384
        assert config.ubuntu.version == "22.04"
        assert config.ubuntu.codename == "jammy"
        assert config.debug is True
    finally:
        for key, original_value in original_env.items():
            if original_value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = original_value


def test_load_config_from_file():
    """Test loading configuration from .env file."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.env', delete=False) as f:
        f.write("MAKEVM_VM__VCPUS=4\n")
        f.write("MAKEVM_VM__MEMORY=8192\n")
        f.write("MAKEVM_UBUNTU__VERSION=22.04\n")
        f.write("MAKEVM_UBUNTU__CODENAME=jammy\n")
        env_file = Path(f.name)
    
    try:
        config = load_config(env_file)
        assert config.vm.vcpus == 4
        assert config.vm.memory == 8192
        assert config.ubuntu.version == "22.04"
        assert config.ubuntu.codename == "jammy"
    finally:
        env_file.unlink()
