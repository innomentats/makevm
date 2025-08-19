import pytest
from vmtool.hypervisor import parse_disk_size_to_bytes

@pytest.mark.parametrize(
    "size_str, expected_bytes",
    [
        ("10G", 10 * 1024**3),
        ("2048M", 2048 * 1024**2),
        ("512K", 512 * 1024),
        ("1024", 1024),
        ("0", 0),
        ("1g", 1 * 1024**3), # test lowercase
    ],
)
def test_parse_disk_size_to_bytes(size_str, expected_bytes):
    """
    Tests the disk size string parser with various formats.
    """
    assert parse_disk_size_to_bytes(size_str) == expected_bytes

def test_parse_disk_size_invalid_format():
    """
    Tests that the parser raises an error for invalid formats.
    """
    with pytest.raises(ValueError):
        parse_disk_size_to_bytes("10X")

    with pytest.raises(ValueError):
        parse_disk_size_to_bytes("abc")
