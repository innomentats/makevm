#!/bin/bash -e

source env.sh

show_usage() {
cat << EOF

Usage:
    $0 <vm_name>
EOF
}

VM_NAME=$1
VM_DISK_PATH="${LIBVIRT_STORAGE_POOL_PATH}/${VM_NAME}.img"

# check argument
if [ -z "${VM_NAME}" ]; then
    echo >&2 "[ERROR] VM name is not specified"
    show_usage
    exit 1
fi

# check existency
if [ -f "${VM_DISK_PATH}" ]; then
    echo >&2 "[ERROR] VM already exists"
    show_usage
    exit 1
fi

# fork root disk and resize to given size
qemu-img create -f qcow2 -F qcow2 -o backing_file=${BASE_IMAGE_PATH} ${VM_DISK_PATH}
qemu-img resize ${VM_DISK_PATH} ${VM_CONF_DISK_SIZE}

# install vm
set -x
virt-install \
  --name ${VM_NAME} \
  --vcpus ${VM_CONF_VCPUS:-1} \
  --ram ${VM_CONF_MEMORY:-1024} \
  --disk path=${VM_DISK_PATH},format=qcow2 \
  --cdrom ${SEED_IMAGE_PATH} \
  --import \
  --network ${VM_CONF_NETWORK} \
  --os-variant ${UBUNTU_OS_VARIANT} \
  --graphics none \
  --autoconsole text
