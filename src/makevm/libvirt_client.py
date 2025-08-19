"""Libvirt client wrapper with async support."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import libvirt
import structlog

logger = structlog.get_logger(__name__)


class LibvirtError(Exception):
    """Custom exception for libvirt operations."""

    pass


class LibvirtClient:
    """Async wrapper for libvirt operations."""

    def __init__(self, uri: str = "qemu:///system") -> None:
        self.uri = uri
        self._conn: libvirt.virConnect | None = None

    @asynccontextmanager
    async def connection(self) -> AsyncGenerator[libvirt.virConnect, None]:
        """Async context manager for libvirt connection."""
        try:
            self._conn = await asyncio.get_event_loop().run_in_executor(
                None, libvirt.open, self.uri
            )
            if self._conn is None:
                raise LibvirtError(f"Failed to connect to libvirt at {self.uri}")

            logger.info("Connected to libvirt", uri=self.uri)
            yield self._conn

        except libvirt.libvirtError as e:
            logger.error("Libvirt connection error", error=str(e), uri=self.uri)
            raise LibvirtError(f"Libvirt error: {e}") from e
        finally:
            if self._conn:
                await asyncio.get_event_loop().run_in_executor(None, self._conn.close)
                self._conn = None
                logger.info("Disconnected from libvirt")

    async def refresh_storage_pool(self, pool_name: str) -> None:
        """Refresh a storage pool to detect new files."""
        async with self.connection() as conn:
            try:
                pool = await asyncio.get_event_loop().run_in_executor(
                    None, conn.storagePoolLookupByName, pool_name
                )
                await asyncio.get_event_loop().run_in_executor(None, pool.refresh)
                logger.info("Storage pool refreshed", pool_name=pool_name)

            except libvirt.libvirtError as e:
                logger.error(
                    "Failed to refresh storage pool", pool_name=pool_name, error=str(e)
                )
                raise LibvirtError(
                    f"Failed to refresh storage pool '{pool_name}': {e}"
                ) from e

    async def get_storage_pool_path(self, pool_name: str) -> Path:
        """Get the filesystem path of a storage pool."""
        async with self.connection() as conn:
            try:
                pool = await asyncio.get_event_loop().run_in_executor(
                    None, conn.storagePoolLookupByName, pool_name
                )
                xml_desc = await asyncio.get_event_loop().run_in_executor(
                    None, pool.XMLDesc
                )

                import xml.etree.ElementTree as ET

                root = ET.fromstring(xml_desc)
                path_elem = root.find(".//path")
                if path_elem is None or path_elem.text is None:
                    raise LibvirtError(
                        f"Could not find path for storage pool '{pool_name}'"
                    )

                return Path(path_elem.text)

            except libvirt.libvirtError as e:
                logger.error(
                    "Failed to get storage pool path", pool_name=pool_name, error=str(e)
                )
                raise LibvirtError(
                    f"Failed to get storage pool path '{pool_name}': {e}"
                ) from e

    async def create_vm(
        self,
        name: str,
        vcpus: int,
        memory: int,
        disk_path: Path,
        cdrom_path: Path | None,
        network: str,
        os_variant: str,
    ) -> None:
        """Create a new VM using libvirt."""
        async with self.connection() as conn:
            try:
                try:
                    await asyncio.get_event_loop().run_in_executor(
                        None, conn.lookupByName, name
                    )
                    raise LibvirtError(f"VM '{name}' already exists")
                except libvirt.libvirtError:
                    pass

                xml_config = self._generate_vm_xml(
                    name=name,
                    vcpus=vcpus,
                    memory=memory,
                    disk_path=disk_path,
                    cdrom_path=cdrom_path,
                    network=network,
                )

                domain = await asyncio.get_event_loop().run_in_executor(
                    None, conn.defineXML, xml_config
                )
                await asyncio.get_event_loop().run_in_executor(None, domain.create)

                logger.info(
                    "VM created and started", vm_name=name, vcpus=vcpus, memory=memory
                )

            except libvirt.libvirtError as e:
                logger.error("Failed to create VM", vm_name=name, error=str(e))
                raise LibvirtError(f"Failed to create VM '{name}': {e}") from e

    def _generate_vm_xml(
        self,
        name: str,
        vcpus: int,
        memory: int,
        disk_path: Path,
        cdrom_path: Path | None,
        network: str,
    ) -> str:
        """Generate XML configuration for VM."""
        memory_kb = memory * 1024  # Convert MB to KB

        if network.startswith("network="):
            network_name = network.split("=", 1)[1]
            network_xml = f'<interface type="network"><source network="{network_name}"/></interface>'
        elif network.startswith("bridge="):
            bridge_name = network.split("=", 1)[1]
            network_xml = (
                f'<interface type="bridge"><source bridge="{bridge_name}"/></interface>'
            )
        else:
            network_xml = (
                '<interface type="network"><source network="default"/></interface>'
            )

        cdrom_xml = ""
        if cdrom_path:
            cdrom_xml = f'''
            <disk type="file" device="cdrom">
                <driver name="qemu" type="raw"/>
                <source file="{cdrom_path}"/>
                <target dev="hdc" bus="ide"/>
                <readonly/>
            </disk>'''

        xml_config = f'''
        <domain type="kvm">
            <name>{name}</name>
            <memory unit="KiB">{memory_kb}</memory>
            <currentMemory unit="KiB">{memory_kb}</currentMemory>
            <vcpu placement="static">{vcpus}</vcpu>
            <os>
                <type arch="x86_64" machine="pc">hvm</type>
                <boot dev="hd"/>
            </os>
            <features>
                <acpi/>
                <apic/>
            </features>
            <cpu mode="host-model"/>
            <clock offset="utc"/>
            <on_poweroff>destroy</on_poweroff>
            <on_reboot>restart</on_reboot>
            <on_crash>restart</on_crash>
            <devices>
                <emulator>/usr/bin/qemu-system-x86_64</emulator>
                <disk type="file" device="disk">
                    <driver name="qemu" type="qcow2"/>
                    <source file="{disk_path}"/>
                    <target dev="vda" bus="virtio"/>
                </disk>
                {cdrom_xml}
                {network_xml}
                <console type="pty">
                    <target type="serial" port="0"/>
                </console>
                <channel type="unix">
                    <target type="virtio" name="org.qemu.guest_agent.0"/>
                </channel>
            </devices>
        </domain>
        '''

        return xml_config.strip()

    async def vm_exists(self, name: str) -> bool:
        """Check if a VM exists."""
        async with self.connection() as conn:
            try:
                await asyncio.get_event_loop().run_in_executor(
                    None, conn.lookupByName, name
                )
                return True
            except libvirt.libvirtError:
                return False

    async def get_vm_info(self, name: str) -> dict[str, Any]:
        """Get VM information."""
        async with self.connection() as conn:
            try:
                domain = await asyncio.get_event_loop().run_in_executor(
                    None, conn.lookupByName, name
                )
                info = await asyncio.get_event_loop().run_in_executor(None, domain.info)

                return {
                    "state": info[0],
                    "max_memory": info[1],
                    "memory": info[2],
                    "vcpus": info[3],
                    "cpu_time": info[4],
                }

            except libvirt.libvirtError as e:
                logger.error("Failed to get VM info", vm_name=name, error=str(e))
                raise LibvirtError(f"Failed to get VM info '{name}': {e}") from e
