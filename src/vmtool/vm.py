import structlog
import jinja2
import importlib.resources
from pathlib import Path

from vmtool.config import settings
from vmtool.hypervisor import LibvirtHypervisor

log = structlog.get_logger()

def render_vm_template(vm_name: str) -> str:
    """Renders the Jinja2 template for the VM XML."""
    log.debug("Rendering VM XML template...", vm_name=vm_name)

    template_str = importlib.resources.read_text("vmtool.templates", "vm_template.xml")
    template = jinja2.Template(template_str)

    # Network configuration parsing
    network_str = settings.VM_CONF_NETWORK
    if "=" in network_str:
        network_type, network_source = network_str.split("=", 1)
    else:
        # Default to network type if no source is specified
        network_type = "network"
        network_source = network_str

    vm_disk_path = settings.LIBVIRT_STORAGE_POOL_PATH / f"{vm_name}.qcow2"

    context = {
        "vm_name": vm_name,
        "memory_mb": settings.VM_CONF_MEMORY,
        "vcpus": settings.VM_CONF_VCPUS,
        "os_variant": settings.ubuntu_os_variant,
        "disk_path": str(vm_disk_path),
        "cdrom_path": str(settings.seed_image_path),
        "network_type": network_type.strip(),
        "network_source": network_source.strip(),
    }

    rendered_xml = template.render(context)
    log.debug("Finished rendering VM XML.", xml=rendered_xml)
    return rendered_xml

def create_vm(vm_name: str) -> None:
    """
    Creates and launches a new virtual machine.
    """
    log.info("Starting VM creation process...", vm_name=vm_name)
    vm_disk_name = f"{vm_name}.qcow2"

    try:
        with LibvirtHypervisor() as hypervisor:
            # 1. Check if VM or disk already exists
            if hypervisor.domain_exists(vm_name):
                log.error("A VM with this name already exists.", vm_name=vm_name)
                return
            if hypervisor.storage_vol_exists(settings.LIBVIRT_STORAGE_POOL_NAME, vm_disk_name):
                log.error("A disk for this VM name already exists.", disk_name=vm_disk_name)
                return

            # 2. Create the VM disk (volume) with a backing file
            hypervisor.create_volume(
                pool_name=settings.LIBVIRT_STORAGE_POOL_NAME,
                vol_name=vm_disk_name,
                backing_store_path=settings.base_image_path,
            )

            # 3. Resize the disk
            hypervisor.resize_volume(
                pool_name=settings.LIBVIRT_STORAGE_POOL_NAME,
                vol_name=vm_disk_name,
                size_str=settings.VM_CONF_DISK_SIZE,
            )

            # 4. Render the VM's XML definition
            vm_xml = render_vm_template(vm_name)

            # 5. Define and start the VM
            domain = hypervisor.define_domain(vm_xml)
            domain.create() # This starts the VM

            log.info("VM created and started successfully.", vm_name=vm_name)

    except Exception as e:
        log.error("An error occurred during VM creation.", vm_name=vm_name, error=e, exc_info=True)
        # Add cleanup logic here if needed (e.g., delete created disk)
        log.info("Attempting to clean up created resources...")
        try:
            with LibvirtHypervisor() as hypervisor:
                if hypervisor.storage_vol_exists(settings.LIBVIRT_STORAGE_POOL_NAME, vm_disk_name):
                    pool = hypervisor.storage_pool_lookup(settings.LIBVIRT_STORAGE_POOL_NAME)
                    vol = pool.storageVolLookupByName(vm_disk_name)
                    vol.delete(0)
                    log.info("Cleaned up VM disk.", disk_name=vm_disk_name)
        except Exception as cleanup_e:
            log.error("Failed to clean up resources.", error=cleanup_e)
