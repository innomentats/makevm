"""Tests for VM management."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from makevm.vm_manager import VMManager, VMError


@pytest.mark.asyncio
async def test_create_vm_success(mock_config, mock_libvirt_client):
    """Test successful VM creation."""
    mock_config.base_image_path.touch()
    mock_config.seed_image_path.touch()
    
    manager = VMManager(mock_config, mock_libvirt_client)
    
    with patch.object(manager, '_create_vm_disk', new_callable=AsyncMock) as mock_create_disk, \
         patch.object(manager, '_resize_vm_disk', new_callable=AsyncMock) as mock_resize_disk:
        
        await manager.create_vm("test-vm")
        
        mock_create_disk.assert_called_once()
        mock_resize_disk.assert_called_once()
        mock_libvirt_client.create_vm.assert_called_once()


@pytest.mark.asyncio
async def test_create_vm_empty_name(mock_config, mock_libvirt_client):
    """Test VM creation with empty name."""
    manager = VMManager(mock_config, mock_libvirt_client)
    
    with pytest.raises(VMError, match="VM name cannot be empty"):
        await manager.create_vm("")


@pytest.mark.asyncio
async def test_create_vm_invalid_name(mock_config, mock_libvirt_client):
    """Test VM creation with invalid name."""
    manager = VMManager(mock_config, mock_libvirt_client)
    
    with pytest.raises(VMError, match="VM name must contain only"):
        await manager.create_vm("test vm!")


@pytest.mark.asyncio
async def test_create_vm_already_exists(mock_config, mock_libvirt_client):
    """Test VM creation when VM already exists."""
    mock_libvirt_client.vm_exists.return_value = True
    
    manager = VMManager(mock_config, mock_libvirt_client)
    
    with pytest.raises(VMError, match="already exists"):
        await manager.create_vm("test-vm")


@pytest.mark.asyncio
async def test_create_vm_disk_exists(mock_config, mock_libvirt_client):
    """Test VM creation when disk already exists."""
    vm_disk_path = mock_config.vm_disk_path("test-vm")
    vm_disk_path.touch()
    
    manager = VMManager(mock_config, mock_libvirt_client)
    
    with pytest.raises(VMError, match="VM disk already exists"):
        await manager.create_vm("test-vm")


@pytest.mark.asyncio
async def test_create_vm_missing_base_image(mock_config, mock_libvirt_client):
    """Test VM creation when base image is missing."""
    manager = VMManager(mock_config, mock_libvirt_client)
    
    with pytest.raises(VMError, match="Base image does not exist"):
        await manager.create_vm("test-vm")


@pytest.mark.asyncio
async def test_create_vm_missing_seed_image(mock_config, mock_libvirt_client):
    """Test VM creation when seed image is missing."""
    mock_config.base_image_path.touch()
    
    manager = VMManager(mock_config, mock_libvirt_client)
    
    with pytest.raises(VMError, match="Seed image does not exist"):
        await manager.create_vm("test-vm")


@pytest.mark.asyncio
async def test_create_vm_disk_success(mock_config, mock_libvirt_client):
    """Test successful VM disk creation."""
    manager = VMManager(mock_config, mock_libvirt_client)
    
    base_image_path = mock_config.base_image_path
    vm_disk_path = mock_config.vm_disk_path("test-vm")
    
    mock_process = MagicMock()
    mock_process.returncode = 0
    mock_process.communicate = AsyncMock(return_value=(b'', b''))
    
    with patch('asyncio.create_subprocess_exec', return_value=mock_process):
        await manager._create_vm_disk(base_image_path, vm_disk_path)
        
        assert mock_process.communicate.called


@pytest.mark.asyncio
async def test_create_vm_disk_failure(mock_config, mock_libvirt_client):
    """Test VM disk creation failure."""
    manager = VMManager(mock_config, mock_libvirt_client)
    
    base_image_path = mock_config.base_image_path
    vm_disk_path = mock_config.vm_disk_path("test-vm")
    
    mock_process = MagicMock()
    mock_process.returncode = 1
    mock_process.communicate = AsyncMock(return_value=(b'', b'Error creating disk'))
    
    with patch('asyncio.create_subprocess_exec', return_value=mock_process):
        with pytest.raises(VMError, match="qemu-img create failed"):
            await manager._create_vm_disk(base_image_path, vm_disk_path)


@pytest.mark.asyncio
async def test_resize_vm_disk_success(mock_config, mock_libvirt_client):
    """Test successful VM disk resize."""
    manager = VMManager(mock_config, mock_libvirt_client)
    
    vm_disk_path = mock_config.vm_disk_path("test-vm")
    
    mock_process = MagicMock()
    mock_process.returncode = 0
    mock_process.communicate = AsyncMock(return_value=(b'', b''))
    
    with patch('asyncio.create_subprocess_exec', return_value=mock_process):
        await manager._resize_vm_disk(vm_disk_path, "40G")
        
        assert mock_process.communicate.called


@pytest.mark.asyncio
async def test_get_vm_status_exists(mock_config, mock_libvirt_client):
    """Test getting VM status when VM exists."""
    mock_libvirt_client.vm_exists.return_value = True
    mock_libvirt_client.get_vm_info.return_value = {
        "state": 1,
        "memory": 2048,
        "vcpus": 2,
    }
    
    vm_disk_path = mock_config.vm_disk_path("test-vm")
    vm_disk_path.write_bytes(b'test')
    
    manager = VMManager(mock_config, mock_libvirt_client)
    status = await manager.get_vm_status("test-vm")
    
    assert status["exists"] is True
    assert status["name"] == "test-vm"
    assert status["state"] == 1
    assert status["memory"] == 2048
    assert status["vcpus"] == 2
    assert "disk" in status


@pytest.mark.asyncio
async def test_get_vm_status_not_exists(mock_config, mock_libvirt_client):
    """Test getting VM status when VM doesn't exist."""
    mock_libvirt_client.vm_exists.return_value = False
    
    manager = VMManager(mock_config, mock_libvirt_client)
    status = await manager.get_vm_status("test-vm")
    
    assert status["exists"] is False


def test_validate_dependencies_success(mock_config, mock_libvirt_client):
    """Test dependency validation when all tools are available."""
    manager = VMManager(mock_config, mock_libvirt_client)
    
    with patch('subprocess.run') as mock_run:
        mock_run.return_value.returncode = 0
        
        missing = manager.validate_dependencies()
        assert missing == []


def test_validate_dependencies_missing(mock_config, mock_libvirt_client):
    """Test dependency validation when tools are missing."""
    manager = VMManager(mock_config, mock_libvirt_client)
    
    with patch('subprocess.run', side_effect=FileNotFoundError):
        missing = manager.validate_dependencies()
        assert len(missing) > 0
        assert any("qemu-img" in dep for dep in missing)
