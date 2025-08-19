#!/bin/bash -e

source env.sh

################################################################
# ubuntu server cloud image
################################################################

if [ ! -f "${BASE_IMAGE_PATH}" ]; then
    # get ubuntu server cloud image
    wget ${BASE_IMAGE_URL} -O ${BASE_IMAGE_PATH}

    # refresh pool
    virsh pool-refresh ${LIBVIRT_STORAGE_POOL_NAME}
else
    echo "${BASE_IMAGE_PATH} exist, skip"
fi
