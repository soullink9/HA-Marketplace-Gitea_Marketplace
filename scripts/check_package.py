"""Check dist/gitea_marketplace.zip the way it is installed.

It must hold one folder, gitea_marketplace/, with exactly the integration's
files (nothing missing, nothing extra), a manifest.json for that domain at
the repository's version, the licence, and the brand icons at 256x256 and
512x512 pixels.

Standard library only; build_package.py runs it after every build.
"""

import json
import struct
import sys
import zipfile

from project import DOMAIN, INTEGRATION, PACKAGE, manifest_version

ICON_SIZES = {"brand/icon.png": 256, "brand/icon@2x.png": 512}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_size(data: bytes) -> tuple[int, int] | None:
    """Return (width, height) of a PNG, or None if it isn't one."""
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def expected_files() -> set[str]:
    """Return the integration's files as they should appear in the zip."""
    return {
        f"{DOMAIN}/{path.relative_to(INTEGRATION).as_posix()}"
        for path in INTEGRATION.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }


def problems() -> list[str]:
    """Return every problem with the zip; empty when it is fine."""
    if not PACKAGE.is_file():
        return [f"{PACKAGE.name} doesn't exist; run build_package.py"]
    found: list[str] = []
    with zipfile.ZipFile(PACKAGE) as archive:
        names = set(archive.namelist())
        outside = sorted(name for name in names if not name.startswith(f"{DOMAIN}/"))
        if outside:
            found.append(f"Outside the {DOMAIN}/ folder: {', '.join(outside)}")
        expected = expected_files()
        if missing := sorted(expected - names):
            found.append(f"Missing: {', '.join(missing)}")
        if extra := sorted(names - expected - set(outside)):
            found.append(f"Not part of the integration: {', '.join(extra)}")
        if f"{DOMAIN}/LICENSE" not in names:
            found.append("The licence (LICENSE) is missing")

        manifest_name = f"{DOMAIN}/manifest.json"
        if manifest_name in names:
            manifest = json.loads(archive.read(manifest_name))
            if manifest.get("domain") != DOMAIN:
                found.append(f"manifest.json is for {manifest.get('domain')!r}, not {DOMAIN!r}")
            if manifest.get("version") != manifest_version():
                found.append(f"manifest.json has version {manifest.get('version')!r}, not {manifest_version()!r}")
        else:
            found.append("manifest.json is missing")

        for icon, size in ICON_SIZES.items():
            name = f"{DOMAIN}/{icon}"
            if name not in names:
                found.append(f"{icon} is missing")
            elif png_size(archive.read(name)) != (size, size):
                found.append(f"{icon} must be a {size}x{size} PNG")
    return found


def main() -> int:
    """Print the problems, if any; exit 1 when there are some."""
    found = problems()
    for problem in found:
        print(f"::error::{problem}", file=sys.stderr)
    if not found:
        print(f"{PACKAGE.name} is fine")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
