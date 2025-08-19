#!/bin/bash -e

################################################################
# vm configurations
################################################################

VM_CONF_VCPUS=1
VM_CONF_MEMORY=4096 # in MB
VM_CONF_DISK_SIZE=40G # NOTE: must no less than 4G
VM_CONF_NETWORK="network=default"
#VM_CONF_NETWORK="bridge=virbr0"

################################################################
# os configurations
################################################################

UBUNTU_VERSION=24.04
UBUNTU_CODENAME=noble # NOTE: codename must match the version

################################################################
# image configurations, normally no change needed
################################################################

UBUNTU_BASE_URL=https://mirrors.tuna.tsinghua.edu.cn/ubuntu-cloud-images
UBUNTU_BASE_IMAGE=ubuntu-${UBUNTU_VERSION}-server-cloudimg-amd64-base.img
UBUNTU_OS_VARIANT=ubuntu${UBUNTU_VERSION}

# base image
BASE_IMAGE_URL="${UBUNTU_BASE_URL:-https://cloud-images.ubuntu.com}/${UBUNTU_CODENAME}/current/${UBUNTU_CODENAME}-server-cloudimg-amd64.img"
BASE_IMAGE_PATH="${LIBVIRT_STORAGE_POOL_PATH}/${UBUNTU_BASE_IMAGE}"

# seed image
SEED_IMAGE=seed.img
SEED_IMAGE_PATH=${LIBVIRT_STORAGE_POOL_PATH}/${SEED_IMAGE}

################################################################
# libvirt configurations
################################################################

# use default libvirt storage pool to store images
LIBVIRT_STORAGE_POOL_NAME=default
LIBVIRT_STORAGE_POOL_PATH=/var/lib/libvirt/images

################################################################
# check dependencies
################################################################

ensure_command () {
    command -v $1 >/dev/null 2>&1 || { echo >&2 "Command not found: $1"; exit 1; }
}

ensure_command wget
ensure_command virsh
ensure_command qemu-img
ensure_command cloud-localds
ensure_command virt-install
