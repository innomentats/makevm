import libvirt
import structlog
from typing import Optional
from pathlib import Path

log = structlog.get_logger()

def parse_disk_size_to_bytes(size_str: str) -> int:
    """Parses a disk size string (e.g., '40G') into bytes."""
    size_str = size_str.upper()
    if size_str.endswith("G"):
        return int(size_str[:-1]) * 1024**3
    elif size_str.endswith("M"):
        return int(size_str[:-1]) * 1024**2
    elif size_str.endswith("K"):
        return int(size_str[:-1]) * 1024
    return int(size_str)

class LibvirtHypervisor:
    def __init__(self, conn_uri: str = "qemu:///system"):
        self._conn_uri = conn_uri
        self._conn: Optional[libvirt.virConnect] = None

    def connect(self) -> None:
        """Connect to the hypervisor."""
        if self._conn is not None and self._conn.isAlive():
            log.debug("Already connected to hypervisor.")
            return

        log.info("Connecting to hypervisor...", uri=self._conn_uri)
        try:
            self._conn = libvirt.open(self._conn_uri)
            log.info("Successfully connected to hypervisor.")
        except libvirt.libvirtError as e:
            log.error("Failed to connect to hypervisor.", error=e)
            raise

    def disconnect(self) -> None:
        """Disconnect from the hypervisor."""
        if self._conn is not None:
            try:
                self._conn.close()
                log.info("Disconnected from hypervisor.")
            except libvirt.libvirtError as e:
                log.warning("Error while disconnecting from hypervisor.", error=e)
            finally:
                self._conn = None

    def __enter__(self) -> "LibvirtHypervisor":
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.disconnect()

    @property
    def conn(self) -> libvirt.virConnect:
        if self._conn is None:
            raise ConnectionError("Not connected to the hypervisor.")
        return self._conn

    def storage_pool_lookup(self, pool_name: str) -> libvirt.virStoragePool:
        """Look up a storage pool by name."""
        try:
            pool = self.conn.storagePoolLookupByName(pool_name)
            log.debug("Found storage pool.", pool=pool_name)
            return pool
        except libvirt.libvirtError as e:
            log.error("Storage pool not found.", pool=pool_name, error=e)
            raise

    def storage_vol_exists(self, pool_name: str, vol_name: str) -> bool:
        """Check if a storage volume exists in a pool."""
        try:
            pool = self.storage_pool_lookup(pool_name)
            pool.storageVolLookupByName(vol_name)
            return True
        except libvirt.libvirtError as e:
            if e.get_error_code() == libvirt.VIR_ERR_NO_STORAGE_VOL:
                return False
            log.error("Error looking up storage volume.", pool=pool_name, volume=vol_name, error=e)
            raise

    def refresh_storage_pool(self, pool_name: str) -> None:
        """Refresh a storage pool."""
        log.info("Refreshing storage pool...", pool=pool_name)
        try:
            pool = self.storage_pool_lookup(pool_name)
            pool.refresh(0)
            log.info("Storage pool refreshed.", pool=pool_name)
        except libvirt.libvirtError as e:
            log.error("Failed to refresh storage pool.", pool=pool_name, error=e)
            raise

    def create_volume(
        self,
        pool_name: str,
        vol_name: str,
        backing_store_path: Path,
    ) -> libvirt.virStorageVol:
        """Create a new storage volume with a backing store."""
        log.info("Creating new volume...", volume=vol_name, pool=pool_name, backing_store=str(backing_store_path))
        pool = self.storage_pool_lookup(pool_name)

        vol_xml = f"""
        <volume>
          <name>{vol_name}</name>
          <capacity unit="bytes">0</capacity>
          <target>
            <format type='qcow2'/>
          </target>
          <backingStore>
            <path>{backing_store_path}</path>
            <format type='qcow2'/>
          </backingStore>
        </volume>
        """
        try:
            volume = pool.createXML(vol_xml, 0)
            log.info("Volume created successfully.", volume=vol_name)
            return volume
        except libvirt.libvirtError as e:
            log.error("Failed to create volume.", volume=vol_name, error=e)
            raise

    def resize_volume(self, pool_name: str, vol_name: str, size_str: str) -> None:
        """Resize a storage volume."""
        new_size_bytes = parse_disk_size_to_bytes(size_str)
        log.info("Resizing volume...", volume=vol_name, pool=pool_name, new_size=f"{new_size_bytes} bytes")

        try:
            pool = self.storage_pool_lookup(pool_name)
            volume = pool.storageVolLookupByName(vol_name)
            volume.resize(new_size_bytes, 0)
            log.info("Volume resized successfully.", volume=vol_name)
        except libvirt.libvirtError as e:
            log.error("Failed to resize volume.", volume=vol_name, error=e)
            raise

    def domain_exists(self, domain_name: str) -> bool:
        """Check if a domain (VM) exists."""
        try:
            self.conn.lookupByName(domain_name)
            return True
        except libvirt.libvirtError as e:
            if e.get_error_code() == libvirt.VIR_ERR_NO_DOMAIN:
                return False
            raise

    def define_domain(self, xml: str) -> libvirt.virDomain:
        """Define a new domain (VM) from XML."""
        log.info("Defining new domain...")
        try:
            domain = self.conn.defineXML(xml)
            log.info("Domain defined successfully.", name=domain.name())
            return domain
        except libvirt.libvirtError as e:
            log.error("Failed to define domain.", error=e)
            raise
