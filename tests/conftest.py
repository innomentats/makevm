"""Pytest configuration and fixtures."""

import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from makevm.config import MakevmSettings, VMConfiguration, UbuntuConfiguration, LibvirtConfiguration, CloudInitConfiguration
from makevm.libvirt_client import LibvirtClient


@pytest.fixture
def temp_dir():
    """Create a temporary directory for tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def mock_config(temp_dir):
    """Create a mock configuration for testing."""
    storage_path = temp_dir / "storage"
    storage_path.mkdir()
    
    config = MakevmSettings(
        vm=VMConfiguration(
            vcpus=2,
            memory=2048,
            disk_size="20G",
            network="network=default"
        ),
        ubuntu=UbuntuConfiguration(
            version="24.04",
            codename="noble"
        ),
        libvirt=LibvirtConfiguration(
            storage_pool_name="test-pool",
            storage_pool_path=storage_path
        ),
        cloud_init=CloudInitConfiguration(
            seed_image_name="test-seed.img",
            ssh_authorized_keys=["ssh-rsa AAAAB3NzaC1yc2E test@example.com"]
        )
    )
    return config


@pytest.fixture
def mock_libvirt_client():
    """Create a mock libvirt client."""
    client = MagicMock(spec=LibvirtClient)
    client.refresh_storage_pool = AsyncMock()
    client.get_storage_pool_path = AsyncMock()
    client.create_vm = AsyncMock()
    client.vm_exists = AsyncMock(return_value=False)
    client.get_vm_info = AsyncMock()
    return client


@pytest.fixture
def mock_libvirt_connection():
    """Create a mock libvirt connection."""
    conn = MagicMock()
    conn.close = MagicMock()
    conn.storagePoolLookupByName = MagicMock()
    conn.lookupByName = MagicMock()
    conn.defineXML = MagicMock()
    return conn
