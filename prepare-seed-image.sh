#!/bin/bash -e

source env.sh

################################################################
# seed iso
################################################################

if [ ! -f "${SEED_IMAGE_PATH}" ]; then
    cd cloud-init
    # show user-data.yaml
    cat user-data.yaml
    # make seed image
    ./make-seed.sh ${SEED_IMAGE_PATH}
    # refresh pool
    virsh pool-refresh ${LIBVIRT_STORAGE_POOL_NAME}
else
    echo "${SEED_IMAGE_PATH} exist, skip"
fi
