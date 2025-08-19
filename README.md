# KVM Virtual Machine Management Tool

This project provides a modern, Python-based command-line tool for creating and managing KVM virtual machines. It is a complete refactor of the original shell-based toolset, offering a more robust, maintainable, and user-friendly experience.

## Features

- **Modern CLI**: A clean, modular interface powered by `click`.
- **Automated Image Preparation**: Downloads Ubuntu cloud images and prepares cloud-init seed images.
- **Direct Libvirt Integration**: Manages VMs, storage, and networks using the `libvirt-python` bindings, eliminating shell calls to `virsh` and `virt-install`.
- **Declarative Configuration**: Configure all parameters via a `.env` file.
- **Structured Logging**: Detailed logging with `structlog` for easy debugging and auditing.
- **Modern Python Stack**: Built with a `src/` layout, `pyproject.toml` for dependency management, and type annotations.

## Requirements

- A KVM/libvirt enabled host.
- Python 3.10+
- The `cloud-localds` command-line tool (from the `cloud-image-utils` package).
- Libvirt development headers for compiling Python bindings.

### System Dependency Installation (Ubuntu/Debian)

```bash
sudo apt-get update
sudo apt-get install -y qemu-kvm libvirt-daemon-system libvirt-clients libvirt-dev cloud-image-utils
```

## Installation

1.  **Clone the repository:**
    ```bash
    git clone <repository-url>
    cd <repository-directory>
    ```

2.  **Install the tool and its dependencies.** It is recommended to use a virtual environment.
    ```bash
    python -m venv .venv
    source .venv/bin/activate
    pip install -e .
    ```

## Configuration

Configuration is managed via a `.env` file in the root of the project. A default `.env` file is provided. You can copy it and modify it to your needs.

Key configuration options:
- `VM_CONF_VCPUS`, `VM_CONF_MEMORY`, `VM_CONF_DISK_SIZE`: Default VM hardware settings.
- `VM_CONF_NETWORK`: Libvirt network to use (e.g., `network=default` or `bridge=virbr0`).
- `UBUNTU_VERSION`, `UBUNTU_CODENAME`: The version of Ubuntu to use for base images.
- `LIBVIRT_STORAGE_POOL_NAME`, `LIBVIRT_STORAGE_POOL_PATH`: The libvirt storage pool to use for images.
- `UBUNTU_BASE_URL`: The mirror for downloading cloud images.

The SSH keys for accessing the VM can be configured in `src/vmtool/templates/user-data.yaml`.

## Usage Guide

The tool provides a single entrypoint, `vmtool`, with several subcommands.

### 1. Prepare Base Image

This command downloads the specified Ubuntu cloud image and registers it with libvirt.

```bash
vmtool prepare-base-image
```

### 2. Prepare Seed Image

This command creates a `seed.img` file using `cloud-init` from the `user-data.yaml` template. This image is used to configure the VM on its first boot (e.g., setting SSH keys).

```bash
vmtool prepare-seed-image
```

### 3. Create a Virtual Machine

This command creates, defines, and starts a new virtual machine.

```bash
vmtool create-vm <your-vm-name>
```

The tool will:
1. Create a new qcow2 disk for the VM, backed by the base image.
2. Resize the disk to the size specified in the configuration.
3. Define the VM in libvirt with the configured hardware.
4. Attach the seed image as a CD-ROM for cloud-init.
5. Start the VM.

### 4. Accessing the VM

After creation, you can access the VM's console using `virsh`:

```bash
virsh console <your-vm-name>
```

To find the VM's IP address, you can use standard `virsh` commands:
```bash
# For default networks
virsh net-dhcp-leases default

# For bridged networks
virsh domifaddr <your-vm-name>
```
