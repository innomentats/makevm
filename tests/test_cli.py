import pytest
from click.testing import CliRunner
from unittest.mock import MagicMock, AsyncMock, patch

# Mock the libvirt module before it's imported by our application code
# This is a common pattern for mocking modules that are not available in the test environment
mock_libvirt = MagicMock()
mock_libvirt.open.return_value.__enter__.return_value.isAlive.return_value = True
mock_libvirt.VIR_ERR_NO_STORAGE_VOL = 1
mock_libvirt.VIR_ERR_NO_DOMAIN = 1

# We need to patch the modules in sys.modules before our application code imports them
import sys
sys.modules['libvirt'] = mock_libvirt

# Now we can import our application code
from vmtool.main import cli

@pytest.fixture
def runner():
    """Fixture for invoking command-line interfaces."""
    return CliRunner()

@pytest.fixture(autouse=True)
def mock_dependencies(monkeypatch):
    """Mocks all external dependencies for CLI tests."""

    # Reset libvirt mocks for each test
    mock_libvirt.reset_mock()

    # Mock hypervisor methods
    mock_hypervisor_instance = MagicMock()
    mock_hypervisor_instance.storage_vol_exists.return_value = False
    mock_hypervisor_instance.domain_exists.return_value = False

    mock_hypervisor = MagicMock(return_value=mock_hypervisor_instance)

    # We use a context manager, so the __enter__ return value is what we interact with
    mock_hypervisor.return_value.__enter__.return_value = mock_hypervisor_instance

    monkeypatch.setattr("vmtool.image.LibvirtHypervisor", mock_hypervisor)
    monkeypatch.setattr("vmtool.vm.LibvirtHypervisor", mock_hypervisor)

    # Mock httpx for downloading files
    mock_async_client = AsyncMock()
    # Simulate a successful download stream
    mock_async_client.stream.return_value.__aenter__.return_value.raise_for_status = MagicMock()
    mock_async_client.stream.return_value.__aenter__.return_value.aiter_bytes.return_value = [b'chunk1', b'chunk2']
    mock_async_client.stream.return_value.__aenter__.return_value.headers = {'content-length': '1024'}

    mock_httpx = MagicMock()
    mock_httpx.AsyncClient.return_value = mock_async_client
    monkeypatch.setattr("vmtool.image.httpx", mock_httpx)

    # Mock subprocess for cloud-localds
    mock_subprocess = MagicMock()
    mock_subprocess.run.return_value = MagicMock(returncode=0, stdout="Success", stderr="")
    monkeypatch.setattr("vmtool.image.subprocess", mock_subprocess)

    # Mock Path.exists and other Path methods
    monkeypatch.setattr("pathlib.Path.exists", lambda self: False)

    # Mock importlib.resources to provide a path for the template
    mock_resources = MagicMock()
    mock_resources.path.return_value.__enter__.return_value = "/fake/path/to/user-data.yaml"
    mock_resources.read_text.return_value = "<fake-template-content>"
    monkeypatch.setattr("vmtool.image.importlib.resources", mock_resources)
    monkeypatch.setattr("vmtool.vm.importlib.resources", mock_resources)

    # Return a dictionary of mocks to be used in tests
    return {
        "hypervisor": mock_hypervisor,
        "hypervisor_instance": mock_hypervisor_instance,
        "httpx": mock_httpx,
        "subprocess": mock_subprocess,
        "resources": mock_resources,
    }


def test_prepare_base_image_downloads_when_not_exists(runner, mock_dependencies):
    """
    Tests that `prepare-base-image` downloads the image if it doesn't exist.
    """
    # Arrange
    mock_dependencies["hypervisor_instance"].storage_vol_exists.return_value = False

    # Act
    result = runner.invoke(cli, ["prepare-base-image"])

    # Assert
    assert result.exit_code == 0
    assert "Downloading file..." in result.output
    assert "File downloaded successfully" in result.output
    # Check that the pool was refreshed
    mock_dependencies["hypervisor_instance"].refresh_storage_pool.assert_called_once()


def test_prepare_base_image_skips_when_exists(runner, mock_dependencies):
    """
    Tests that `prepare-base-image` skips download if the image already exists.
    """
    # Arrange
    mock_dependencies["hypervisor_instance"].storage_vol_exists.return_value = True

    # Act
    result = runner.invoke(cli, ["prepare-base-image"])

    # Assert
    assert result.exit_code == 0
    assert "Base image already exists" in result.output
    assert "Downloading file..." not in result.output
    mock_dependencies["hypervisor_instance"].refresh_storage_pool.assert_not_called()


def test_prepare_seed_image_creates_when_not_exists(runner, mock_dependencies):
    """
    Tests that `prepare-seed-image` creates the image if it doesn't exist.
    """
    # Arrange
    mock_dependencies["hypervisor_instance"].storage_vol_exists.return_value = False

    # Act
    result = runner.invoke(cli, ["prepare-seed-image"])

    # Assert
    assert result.exit_code == 0
    assert "Running cloud-localds" in result.output
    # Check that cloud-localds was called
    mock_dependencies["subprocess"].run.assert_called_once()
    # Check that the pool was refreshed
    mock_dependencies["hypervisor_instance"].refresh_storage_pool.assert_called_once()


def test_create_vm_success(runner, mock_dependencies):
    """
    Tests the successful creation of a VM.
    """
    # Act
    result = runner.invoke(cli, ["create-vm", "test-vm"])

    # Assert
    assert result.exit_code == 0
    assert "VM created and started successfully" in result.output

    # Verify the sequence of calls
    hi = mock_dependencies["hypervisor_instance"]
    hi.domain_exists.assert_called_with("test-vm")
    hi.storage_vol_exists.assert_called_with("default", "test-vm.qcow2")
    hi.create_volume.assert_called_once()
    hi.resize_volume.assert_called_once()
    hi.define_domain.assert_called_once()

    # Check that the defined domain was started
    mock_domain = hi.define_domain.return_value
    mock_domain.create.assert_called_once()


def test_create_vm_aborts_if_vm_exists(runner, mock_dependencies):
    """
    Tests that `create-vm` aborts if the VM already exists.
    """
    # Arrange
    mock_dependencies["hypervisor_instance"].domain_exists.return_value = True

    # Act
    result = runner.invoke(cli, ["create-vm", "existing-vm"])

    # Assert
    assert result.exit_code == 0
    assert "A VM with this name already exists" in result.output
    # Check that no creation methods were called
    mock_dependencies["hypervisor_instance"].create_volume.assert_not_called()
    mock_dependencies["hypervisor_instance"].define_domain.assert_not_called()

def test_create_vm_cleans_up_on_failure(runner, mock_dependencies):
    """
    Tests that `create-vm` cleans up the created disk if a failure occurs.
    """
    # Arrange
    hi = mock_dependencies["hypervisor_instance"]
    # Simulate a failure during domain definition
    hi.define_domain.side_effect = Exception("XML is malformed")

    # We need to simulate that the volume *was* created before the failure
    # To test cleanup, we need to make storage_vol_exists return True *after* creation
    vol_exists_states = [False, True]
    hi.storage_vol_exists.side_effect = lambda pool, name: vol_exists_states.pop(0)

    # Act
    result = runner.invoke(cli, ["create-vm", "test-vm"])

    # Assert
    assert "An error occurred during VM creation" in result.output
    assert "Attempting to clean up created resources" in result.output

    # Check that cleanup was attempted
    mock_volume = hi.storage_pool_lookup.return_value.storageVolLookupByName.return_value
    mock_volume.delete.assert_called_once()
