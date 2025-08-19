"""Tests for base image management."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import aiohttp

from makevm.base_image import BaseImageManager, BaseImageError


@pytest.mark.asyncio
async def test_prepare_base_image_exists(mock_config, mock_libvirt_client):
    """Test prepare_base_image when image already exists."""
    base_image_path = mock_config.base_image_path
    base_image_path.touch()
    
    manager = BaseImageManager(mock_config, mock_libvirt_client)
    result = await manager.prepare_base_image()
    
    assert result == base_image_path
    mock_libvirt_client.refresh_storage_pool.assert_not_called()


@pytest.mark.asyncio
async def test_prepare_base_image_download_success(mock_config, mock_libvirt_client):
    """Test successful base image download."""
    manager = BaseImageManager(mock_config, mock_libvirt_client)
    
    mock_response = MagicMock()
    mock_response.raise_for_status = AsyncMock()
    mock_response.headers = {'content-length': '1000'}
    
    call_count = 0
    async def mock_read(size):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return b'test' * 250
        else:
            return b''  # End of stream
    
    mock_response.content.read = mock_read
    
    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)
    mock_session.get = AsyncMock(return_value=mock_response)
    
    with patch('aiohttp.ClientSession', return_value=mock_session), \
         patch('aiofiles.open', create=True) as mock_open:
        
        mock_file = MagicMock()
        mock_file.write = AsyncMock()
        mock_open.return_value.__aenter__ = AsyncMock(return_value=mock_file)
        mock_open.return_value.__aexit__ = AsyncMock(return_value=None)
        
        result = await manager.prepare_base_image()
        
        assert result == mock_config.base_image_path
        mock_libvirt_client.refresh_storage_pool.assert_called_once()


@pytest.mark.asyncio
async def test_prepare_base_image_download_fallback(mock_config, mock_libvirt_client):
    """Test base image download with fallback URL."""
    manager = BaseImageManager(mock_config, mock_libvirt_client)
    
    call_count = 0
    
    def mock_download_side_effect(url, path):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise BaseImageError("Primary download failed")
        return asyncio.Future()
    
    with patch.object(manager, '_download_image', side_effect=mock_download_side_effect):
        manager._download_image.return_value.set_result(None)
        
        result = await manager.prepare_base_image()
        
        assert result == mock_config.base_image_path
        assert manager._download_image.call_count == 2


@pytest.mark.asyncio
async def test_verify_base_image_success(mock_config, mock_libvirt_client):
    """Test successful base image verification."""
    base_image_path = mock_config.base_image_path
    base_image_path.write_bytes(b'test' * 1024 * 1024)  # 4MB file
    
    manager = BaseImageManager(mock_config, mock_libvirt_client)
    
    result = await manager.verify_base_image()
    assert result is True


@pytest.mark.asyncio
async def test_verify_base_image_missing(mock_config, mock_libvirt_client):
    """Test base image verification when file is missing."""
    manager = BaseImageManager(mock_config, mock_libvirt_client)
    
    result = await manager.verify_base_image()
    assert result is False


@pytest.mark.asyncio
async def test_verify_base_image_too_small(mock_config, mock_libvirt_client):
    """Test base image verification when file is too small."""
    base_image_path = mock_config.base_image_path
    base_image_path.write_bytes(b'tiny')
    
    manager = BaseImageManager(mock_config, mock_libvirt_client)
    
    result = await manager.verify_base_image()
    assert result is False


def test_get_base_image_info_exists(mock_config, mock_libvirt_client):
    """Test get_base_image_info when image exists."""
    base_image_path = mock_config.base_image_path
    base_image_path.write_bytes(b'test' * 1000)
    
    manager = BaseImageManager(mock_config, mock_libvirt_client)
    info = manager.get_base_image_info()
    
    assert info["exists"] is True
    assert info["path"] == str(base_image_path)
    assert info["size"] == 4000
    assert "url" in info
    assert "filename" in info


def test_get_base_image_info_missing(mock_config, mock_libvirt_client):
    """Test get_base_image_info when image doesn't exist."""
    manager = BaseImageManager(mock_config, mock_libvirt_client)
    info = manager.get_base_image_info()
    
    assert info["exists"] is False
