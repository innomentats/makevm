# Virtual Machine Creation Toolset

This project provides automated tools for creating and managing KVM virtual machine images, including base image download, seed image generation, and VM image creation.

## Features

- Automated Ubuntu cloud image download
- Cloud-init seed image creation
- Virtual machine base image generation
- Automatic VM provisioning with libvirt
- Configuration through env.sh

## Script Descriptions

- `prepare-base-image.sh`: Downloads and prepares base Ubuntu cloud image
- `prepare-seed-image.sh`: Generates cloud-init seed image
- `make-vm.sh`: Creates and provisions virtual machines
- `cloud-init/make-seed.sh`: Generates seed image from user-data
- `cloud-init/user-data.yaml`: Cloud-init configuration template
- `env.sh`: Main configuration file

## Requirements

- KVM/libvirt environment
- qemu-img tool
- cloud-init tool
- virt-install tool
- Ubuntu server cloud image (automatically downloaded)

Install dependencies:

```bash
sudo apt-get update
sudo apt-get install -y wget qemu-kvm libvirt-daemon-system libvirt-clients qemu-utils cloud-image-utils virtinst
```

## Configuration

Edit `env.sh` to configure:
- Base image URL and path
- Storage pool settings
- Default VM parameters (CPU, memory, disk size, etc.)
- Network configuration

## Usage Guide

### 1. Prepare Base Image

```bash
./prepare-base-image.sh
```

This will:
1. Download Ubuntu cloud image if not present
2. Store it in libvirt storage pool
3. Refresh the storage pool

### 2. Prepare Seed Image

```bash
./prepare-seed-image.sh
```

This will:
1. Generate cloud-init seed image using `cloud-init/make-seed.sh`
2. Move seed image to libvirt storage pool
3. Use configuration from `cloud-init/user-data.yaml`

You can add you own SSH public keys to `cloud-init/user-data.yaml` to allow SSH access to the VM before making the seed image.

### 3. Create Virtual Machine

```bash
./make-vm.sh <vm_name>
```

This will:
1. Create a new VM disk based on the base image
2. Resize the disk to configured size
3. Provision the VM using virt-install
4. Use the seed image for initial configuration

### 4. After First Boot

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

## Notes

1. All scripts require execution with proper permissions
2. Configuration should be done in `env.sh` before running scripts
3. Recommended to review `user-data.yaml` before generating seed image
4. VM names must be unique - existing VMs will not be overwritten
