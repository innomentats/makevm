#!/bin/bash -e

SEED_DISK_PATH=${1:-seed.img}

cloud-localds ${SEED_DISK_PATH} user-data.yaml
