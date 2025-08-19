# Virtual Machine Creation Toolset

This project provides automated tools for creating and managing KVM virtual machine images, including base image download, seed image generation, and VM image creation.

## Features

- Automated Ubuntu cloud image download
- Cloud-init seed image creation
- Virtual machine base image generation
- Automatic VM provisioning with libvirt
- Modern Python implementation with async I/O
- Type-safe configuration management
- Comprehensive CLI interface
- Structured logging and error handling

## Installation

### Requirements

- Python 3.10 or higher
- KVM/libvirt environment
- qemu-img tool
- ISO creation tools (genisoimage, mkisofs, or xorriso)
- Ubuntu server cloud image (automatically downloaded)

Install system dependencies:

```bash
sudo apt-get update
sudo apt-get install -y wget qemu-kvm libvirt-daemon-system libvirt-clients qemu-utils cloud-image-utils genisoimage
```

### Python Installation

Install using uv (recommended):

```bash
# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Clone the repository
git clone https://github.com/innomentats/makevm.git
cd makevm

# Install dependencies
uv sync

# Install in development mode
uv pip install -e .
```

Or using pip:

```bash
pip install -e .
```

## Configuration

Configuration can be managed through:
1. Environment variables (prefixed with `MAKEVM_`)
2. `.env` file in the project directory
3. Command-line options

### Environment Variables

```bash
# VM Configuration
MAKEVM_VM__VCPUS=2
MAKEVM_VM__MEMORY=4096
MAKEVM_VM__DISK_SIZE=40G
MAKEVM_VM__NETWORK=network=default

# Ubuntu Configuration
MAKEVM_UBUNTU__VERSION=24.04
MAKEVM_UBUNTU__CODENAME=noble

# Libvirt Configuration
MAKEVM_LIBVIRT__STORAGE_POOL_NAME=default
MAKEVM_LIBVIRT__STORAGE_POOL_PATH=/var/lib/libvirt/images

# Cloud-init Configuration
MAKEVM_CLOUD_INIT__DEFAULT_PASSWORD=ubuntu
MAKEVM_CLOUD_INIT__SSH_AUTHORIZED_KEYS='["ssh-rsa AAAAB3NzaC1yc2E... user@host"]'
```

### Configuration File

Create a `.env` file in the project directory:

```env
MAKEVM_VM__VCPUS=4
MAKEVM_VM__MEMORY=8192
MAKEVM_VM__DISK_SIZE=100G
MAKEVM_UBUNTU__VERSION=24.04
MAKEVM_UBUNTU__CODENAME=noble
```

## Usage Guide

### View Current Configuration

```bash
makevm config --show
```

### 1. Prepare Base Image

```bash
makevm prepare-base
```

This will:
1. Download Ubuntu cloud image if not present
2. Store it in libvirt storage pool
3. Refresh the storage pool

Options:
- `--verify`: Verify image integrity after download

### 2. Prepare Seed Image

```bash
makevm prepare-seed
```

This will:
1. Generate cloud-init seed image
2. Move seed image to libvirt storage pool
3. Use configuration from cloud-init settings

Options:
- `--user-data PATH`: Use custom user-data.yaml file
- `--show-template`: Display the current user-data template

You can customize SSH keys and other cloud-init settings through environment variables or by providing a custom user-data file.

### 3. Create Virtual Machine

```bash
makevm create-vm <vm_name>
```

This will:
1. Create a new VM disk based on the base image
2. Resize the disk to configured size
3. Provision the VM using libvirt Python bindings
4. Use the seed image for initial configuration

Options:
- `--vcpus N`: Override number of virtual CPUs
- `--memory N`: Override memory in MB
- `--disk-size SIZE`: Override disk size (e.g., 100G)
- `--network CONFIG`: Override network configuration

### 4. Check Status

```bash
# Show overall system status
makevm status

# Show specific VM status
makevm status <vm_name>
```

### Global Options

- `--debug`: Enable debug logging
- `--dry-run`: Show what would be done without executing
- `--config-file PATH`: Use custom configuration file

## After First Boot

cloud-init will automatically:
1. Configure SSH access
2. Set up user accounts
3. Expand filesystem to use full disk space

The VM is automatically configured with textual console access. You can connect to the VM using `virsh console <vm_name>`.

If VM is configured with bridge network, the IP address can be found by running:

```bash
virsh domifaddr <vm_name>
```

or (if using default network or default bridge like `virbr0`)

```bash
virsh net-dhcp-leases default
```

## Development

### Setup Development Environment

```bash
# Install development dependencies
uv sync --dev

# Install pre-commit hooks
pre-commit install
```

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=makevm

# Run specific test file
pytest tests/test_config.py
```

### Code Quality

```bash
# Format code
ruff format

# Lint code
ruff check

# Type checking
mypy src/
```

## Migration from Shell Scripts

If you're migrating from the original shell-based version:

1. **Configuration**: Convert your `env.sh` settings to environment variables or `.env` file
2. **Commands**: Replace shell scripts with CLI commands:
   - `./prepare-base-image.sh` → `makevm prepare-base`
   - `./prepare-seed-image.sh` → `makevm prepare-seed`
   - `./make-vm.sh <name>` → `makevm create-vm <name>`
3. **Cloud-init**: Your existing `cloud-init/user-data.yaml` can be used with `--user-data` option

## Notes

1. All commands require execution with proper permissions for libvirt operations
2. Configuration should be done through environment variables or `.env` file
3. Recommended to review cloud-init configuration before generating seed image
4. VM names must be unique - existing VMs will not be overwritten
5. The system uses async I/O for improved performance on network operations
6. Comprehensive logging is available with `--debug` flag for troubleshooting

## Troubleshooting

### Common Issues

1. **Permission denied**: Ensure your user is in the `libvirt` group
2. **Missing dependencies**: Run dependency validation with `makevm create-vm --help`
3. **Network issues**: Check libvirt network configuration with `virsh net-list`
4. **Storage issues**: Verify storage pool with `virsh pool-list`

### Debug Mode

Enable debug logging for detailed operation information:

```bash
makevm --debug prepare-base
```

This will show detailed logs including HTTP requests, file operations, and libvirt interactions.
