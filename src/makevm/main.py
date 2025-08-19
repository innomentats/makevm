"""Main CLI interface for makevm."""

import asyncio
import sys
from pathlib import Path

import click
import structlog
from rich.console import Console
from rich.logging import RichHandler
from rich.table import Table

from .base_image import BaseImageManager
from .config import MakevmSettings, load_config
from .libvirt_client import LibvirtClient
from .seed_image import SeedImageManager
from .vm_manager import VMManager

console = Console()


def setup_logging(debug: bool = False) -> None:
    """Setup structured logging with rich output."""
    log_level = "DEBUG" if debug else "INFO"

    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer(),
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    import logging

    logging.basicConfig(
        level=log_level,
        format="%(message)s",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )


@click.group()
@click.option("--debug", is_flag=True, help="Enable debug logging")
@click.option(
    "--config-file",
    type=click.Path(exists=True, path_type=Path),
    help="Configuration file path",
)
@click.option(
    "--dry-run", is_flag=True, help="Show what would be done without executing"
)
@click.pass_context
def cli(
    ctx: click.Context, debug: bool, config_file: Path | None, dry_run: bool
) -> None:
    """makevm - KVM VM Provisioning System

    A modern Python tool for creating and managing KVM virtual machines
    using Ubuntu cloud images and cloud-init configuration.
    """
    setup_logging(debug)

    config = load_config(config_file)
    config.debug = debug
    config.dry_run = dry_run

    ctx.ensure_object(dict)
    ctx.obj["config"] = config
    ctx.obj["libvirt_client"] = LibvirtClient()


@cli.command("prepare-base")
@click.option("--verify", is_flag=True, help="Verify image integrity after download")
@click.pass_context
def prepare_base(ctx: click.Context, verify: bool) -> None:
    """Download and prepare Ubuntu cloud base image."""
    config: MakevmSettings = ctx.obj["config"]
    libvirt_client: LibvirtClient = ctx.obj["libvirt_client"]

    async def _prepare_base() -> None:
        base_manager = BaseImageManager(config, libvirt_client)

        if config.dry_run:
            console.print("[yellow]DRY RUN: Would prepare base image[/yellow]")
            info = base_manager.get_base_image_info()
            console.print(f"Base image path: {config.base_image_path}")
            console.print(f"Base image URL: {config.ubuntu.image_url}")
            console.print(f"Image exists: {info['exists']}")
            return

        try:
            base_image_path = await base_manager.prepare_base_image()

            if verify:
                console.print("Verifying base image...")
                is_valid = await base_manager.verify_base_image()
                if is_valid:
                    console.print("[green]✓ Base image verification passed[/green]")
                else:
                    console.print("[red]✗ Base image verification failed[/red]")
                    sys.exit(1)

            console.print(f"[green]✓ Base image prepared: {base_image_path}[/green]")

        except Exception as e:
            console.print(f"[red]✗ Failed to prepare base image: {e}[/red]")
            sys.exit(1)

    asyncio.run(_prepare_base())


@cli.command("prepare-seed")
@click.option(
    "--user-data",
    type=click.Path(exists=True, path_type=Path),
    help="Custom user-data.yaml file",
)
@click.option("--show-template", is_flag=True, help="Show the user-data template")
@click.pass_context
def prepare_seed(
    ctx: click.Context, user_data: Path | None, show_template: bool
) -> None:
    """Generate cloud-init seed image."""
    config: MakevmSettings = ctx.obj["config"]
    libvirt_client: LibvirtClient = ctx.obj["libvirt_client"]

    async def _prepare_seed() -> None:
        seed_manager = SeedImageManager(config, libvirt_client)

        if show_template:
            template_content = await seed_manager.show_user_data_template(user_data)
            console.print("[bold]Current user-data template:[/bold]")
            console.print(template_content)
            return

        if config.dry_run:
            console.print("[yellow]DRY RUN: Would prepare seed image[/yellow]")
            info = seed_manager.get_seed_image_info()
            console.print(f"Seed image path: {config.seed_image_path}")
            console.print(f"Image exists: {info['exists']}")
            return

        try:
            user_data_dict = None
            if user_data:
                user_data_dict = await seed_manager.load_user_data_template(user_data)

            seed_image_path = await seed_manager.prepare_seed_image(user_data_dict)
            console.print(f"[green]✓ Seed image prepared: {seed_image_path}[/green]")

        except Exception as e:
            console.print(f"[red]✗ Failed to prepare seed image: {e}[/red]")
            sys.exit(1)

    asyncio.run(_prepare_seed())


@cli.command("create-vm")
@click.argument("vm_name")
@click.option("--vcpus", type=int, help="Number of virtual CPUs")
@click.option("--memory", type=int, help="Memory in MB")
@click.option("--disk-size", help="Disk size (e.g., 40G)")
@click.option("--network", help="Network configuration")
@click.pass_context
def create_vm(
    ctx: click.Context,
    vm_name: str,
    vcpus: int | None,
    memory: int | None,
    disk_size: str | None,
    network: str | None,
) -> None:
    """Create a new virtual machine."""
    config: MakevmSettings = ctx.obj["config"]
    libvirt_client: LibvirtClient = ctx.obj["libvirt_client"]

    if vcpus is not None:
        config.vm.vcpus = vcpus
    if memory is not None:
        config.vm.memory = memory
    if disk_size is not None:
        config.vm.disk_size = disk_size
    if network is not None:
        config.vm.network = network

    async def _create_vm() -> None:
        vm_manager = VMManager(config, libvirt_client)

        if config.dry_run:
            console.print(f"[yellow]DRY RUN: Would create VM '{vm_name}'[/yellow]")
            console.print(f"VCPUs: {config.vm.vcpus}")
            console.print(f"Memory: {config.vm.memory} MB")
            console.print(f"Disk size: {config.vm.disk_size}")
            console.print(f"Network: {config.vm.network}")
            console.print(f"VM disk path: {config.vm_disk_path(vm_name)}")
            return

        try:
            missing_deps = vm_manager.validate_dependencies()
            if missing_deps:
                console.print("[red]Missing dependencies:[/red]")
                for dep in missing_deps:
                    console.print(f"  - {dep}")
                sys.exit(1)

            await vm_manager.create_vm(vm_name)
            console.print(f"[green]✓ VM '{vm_name}' created successfully[/green]")

            console.print("\n[bold]Connection information:[/bold]")
            console.print(f"Console: virsh console {vm_name}")
            console.print(f"IP address: virsh domifaddr {vm_name}")
            console.print("DHCP leases: virsh net-dhcp-leases default")

        except Exception as e:
            console.print(f"[red]✗ Failed to create VM '{vm_name}': {e}[/red]")
            sys.exit(1)

    asyncio.run(_create_vm())


@cli.command("status")
@click.argument("vm_name", required=False)
@click.pass_context
def status(ctx: click.Context, vm_name: str | None) -> None:
    """Show VM status information."""
    config: MakevmSettings = ctx.obj["config"]
    libvirt_client: LibvirtClient = ctx.obj["libvirt_client"]

    async def _show_status() -> None:
        vm_manager = VMManager(config, libvirt_client)
        base_manager = BaseImageManager(config, libvirt_client)
        seed_manager = SeedImageManager(config, libvirt_client)

        if vm_name:
            vm_status = await vm_manager.get_vm_status(vm_name)
            if not vm_status["exists"]:
                console.print(f"[red]VM '{vm_name}' does not exist[/red]")
                sys.exit(1)

            table = Table(title=f"VM Status: {vm_name}")
            table.add_column("Property", style="cyan")
            table.add_column("Value", style="green")

            for key, value in vm_status.items():
                if key != "exists":
                    table.add_row(str(key), str(value))

            console.print(table)
        else:
            console.print("[bold]makevm System Status[/bold]\n")

            base_info = base_manager.get_base_image_info()
            console.print(
                f"Base image: {'✓' if base_info['exists'] else '✗'} {config.base_image_path}"
            )

            seed_info = seed_manager.get_seed_image_info()
            console.print(
                f"Seed image: {'✓' if seed_info['exists'] else '✗'} {config.seed_image_path}"
            )

            vms = await vm_manager.list_vms()
            if vms:
                console.print(f"\n[bold]VMs ({len(vms)}):[/bold]")
                vm_table = Table()
                vm_table.add_column("Name", style="cyan")
                vm_table.add_column("State", style="green")
                vm_table.add_column("Memory", style="yellow")
                vm_table.add_column("VCPUs", style="yellow")

                for vm in vms:
                    if "error" not in vm:
                        vm_table.add_row(
                            vm.get("name", "unknown"),
                            str(vm.get("state", "unknown")),
                            f"{vm.get('memory', 0)} MB",
                            str(vm.get("vcpus", 0)),
                        )

                console.print(vm_table)
            else:
                console.print("\n[dim]No VMs found[/dim]")

    asyncio.run(_show_status())


@cli.command("config")
@click.option("--show", is_flag=True, help="Show current configuration")
@click.pass_context
def config_cmd(ctx: click.Context, show: bool) -> None:
    """Manage configuration."""
    config: MakevmSettings = ctx.obj["config"]

    if show:
        console.print("[bold]Current Configuration:[/bold]\n")

        table = Table()
        table.add_column("Setting", style="cyan")
        table.add_column("Value", style="green")

        table.add_row("VM VCPUs", str(config.vm.vcpus))
        table.add_row("VM Memory", f"{config.vm.memory} MB")
        table.add_row("VM Disk Size", config.vm.disk_size)
        table.add_row("VM Network", config.vm.network)

        table.add_row("Ubuntu Version", config.ubuntu.version)
        table.add_row("Ubuntu Codename", config.ubuntu.codename)
        table.add_row("Base Image URL", config.ubuntu.image_url)

        table.add_row("Storage Pool", config.libvirt.storage_pool_name)
        table.add_row("Storage Path", str(config.libvirt.storage_pool_path))

        table.add_row("Base Image Path", str(config.base_image_path))
        table.add_row("Seed Image Path", str(config.seed_image_path))

        console.print(table)
    else:
        console.print("Use --show to display current configuration")


if __name__ == "__main__":
    cli()
