"""KVM Virtual Machine Manager - A modern Python CLI for managing KVM VMs."""

__version__ = "1.0.0"
__author__ = "KVM VM Manager Team"
__email__ = "kvm-vm-manager@example.com"

from .cli import main
from .vm_manager import VMManager
from .image_manager import ImageManager
from .config import Config

__all__ = ["main", "VMManager", "ImageManager", "Config"]