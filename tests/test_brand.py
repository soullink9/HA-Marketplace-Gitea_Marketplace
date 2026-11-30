"""The brand icon ships with the integration, so Home Assistant shows it."""

from pathlib import Path
import struct

import pytest

BRAND = Path(__file__).parent.parent / "custom_components" / "gitea_marketplace" / "brand"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == PNG_SIGNATURE, f"{path.name} is not a PNG"
    # The IHDR chunk comes first: width and height are its first 8 bytes.
    width, height = struct.unpack(">II", data[16:24])
    return width, height


@pytest.mark.parametrize(("name", "size"), [("icon.png", 256), ("icon@2x.png", 512)])
def test_brand_icon(name: str, size: int) -> None:
    assert png_size(BRAND / name) == (size, size)


@pytest.mark.parametrize("name", ["blueprint.png", "integration.png"])
def test_update_pictures(name: str) -> None:
    """The pictures of the update entities (see icons.py)."""
    assert png_size(BRAND.parent / "images" / name) == (256, 256)
