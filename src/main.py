import asyncio
import click
import structlog

from vmtool.logging import setup_logging
from vmtool.image import prepare_base_image, prepare_seed_image
from vmtool.vm import create_vm

@click.group()
@click.option("-v", "--verbose", is_flag=True, help="Enable verbose logging.")
def cli(verbose: bool) -> None:
    """A tool for managing KVM virtual machines."""
    log_level = "DEBUG" if verbose else "INFO"
    setup_logging(log_level)

@cli.command("prepare-base-image")
def prepare_base_image_cli() -> None:
    """Downloads and prepares the base Ubuntu cloud image."""
    structlog.get_logger().info("Starting base image preparation...")
    try:
        asyncio.run(prepare_base_image())
        structlog.get_logger().info("Base image preparation finished successfully.")
    except Exception as e:
        structlog.get_logger().error("An error occurred during base image preparation.", error=e, exc_info=True)


@cli.command("prepare-seed-image")
def prepare_seed_image_cli() -> None:
    """Creates the cloud-init seed image."""
    structlog.get_logger().info("Starting seed image preparation...")
    try:
        prepare_seed_image()
        structlog.get_logger().info("Seed image preparation finished successfully.")
    except Exception as e:
        structlog.get_logger().error("An error occurred during seed image preparation.", error=e, exc_info=True)


@cli.command("create-vm")
@click.argument("vm_name")
def create_vm_cli(vm_name: str) -> None:
    """Creates and launches a new virtual machine."""
    try:
        create_vm(vm_name)
    except Exception as e:
        structlog.get_logger().error("A critical error occurred during VM creation.", error=e, exc_info=True)


if __name__ == "__main__":
    cli()
