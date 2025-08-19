"""Tests for CLI interface."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from click.testing import CliRunner

from makevm.main import cli


def test_cli_help():
    """Test CLI help output."""
    runner = CliRunner()
    result = runner.invoke(cli, ['--help'])
    
    assert result.exit_code == 0
    assert "makevm - KVM VM Provisioning System" in result.output
    assert "prepare-base" in result.output
    assert "prepare-seed" in result.output
    assert "create-vm" in result.output


def test_prepare_base_help():
    """Test prepare-base command help."""
    runner = CliRunner()
    result = runner.invoke(cli, ['prepare-base', '--help'])
    
    assert result.exit_code == 0
    assert "Download and prepare Ubuntu cloud base image" in result.output


def test_prepare_seed_help():
    """Test prepare-seed command help."""
    runner = CliRunner()
    result = runner.invoke(cli, ['prepare-seed', '--help'])
    
    assert result.exit_code == 0
    assert "Generate cloud-init seed image" in result.output


def test_create_vm_help():
    """Test create-vm command help."""
    runner = CliRunner()
    result = runner.invoke(cli, ['create-vm', '--help'])
    
    assert result.exit_code == 0
    assert "Create a new virtual machine" in result.output


def test_dry_run_prepare_base(temp_dir):
    """Test dry run for prepare-base command."""
    runner = CliRunner()
    
    with patch('makevm.main.load_config') as mock_load_config:
        mock_config = MagicMock()
        mock_config.dry_run = True
        mock_config.base_image_path = temp_dir / "base.img"
        mock_config.ubuntu.image_url = "http://example.com/image.img"
        mock_load_config.return_value = mock_config
        
        result = runner.invoke(cli, ['--dry-run', 'prepare-base'])
        
        assert result.exit_code == 0
        assert "DRY RUN" in result.output


def test_dry_run_create_vm(temp_dir):
    """Test dry run for create-vm command."""
    runner = CliRunner()
    
    with patch('makevm.main.load_config') as mock_load_config:
        mock_config = MagicMock()
        mock_config.dry_run = True
        mock_config.vm.vcpus = 2
        mock_config.vm.memory = 2048
        mock_config.vm.disk_size = "20G"
        mock_config.vm.network = "network=default"
        mock_config.vm_disk_path.return_value = temp_dir / "test-vm.img"
        mock_load_config.return_value = mock_config
        
        result = runner.invoke(cli, ['--dry-run', 'create-vm', 'test-vm'])
        
        assert result.exit_code == 0
        assert "DRY RUN" in result.output
        assert "test-vm" in result.output


@patch('makevm.main.asyncio.run')
def test_config_show(mock_asyncio_run, temp_dir):
    """Test config show command."""
    runner = CliRunner()
    
    with patch('makevm.main.load_config') as mock_load_config:
        mock_config = MagicMock()
        mock_config.vm.vcpus = 2
        mock_config.vm.memory = 2048
        mock_config.vm.disk_size = "20G"
        mock_config.vm.network = "network=default"
        mock_config.ubuntu.version = "24.04"
        mock_config.ubuntu.codename = "noble"
        mock_config.ubuntu.image_url = "http://example.com/image.img"
        mock_config.libvirt.storage_pool_name = "default"
        mock_config.libvirt.storage_pool_path = temp_dir
        mock_config.base_image_path = temp_dir / "base.img"
        mock_config.seed_image_path = temp_dir / "seed.img"
        mock_load_config.return_value = mock_config
        
        result = runner.invoke(cli, ['config', '--show'])
        
        assert result.exit_code == 0
        assert "Current Configuration" in result.output
        assert "VM VCPUs" in result.output
        assert "2" in result.output
