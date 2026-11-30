"""Build dist/gitea_marketplace.zip, the release download, then check it.

The zip holds one folder, gitea_marketplace/, with exactly the integration's
files: what goes into /config/custom_components/ for a manual install.
Files are added in a fixed order with a fixed date and permissions, and
Python caches are left out, so the same code always gives the same bytes.

Standard library only; used by every workflow.
"""

import sys
import zipfile

import check_package
from project import DIST, DOMAIN, INTEGRATION, PACKAGE

# Zip files can't hold dates before 1980; any fixed date works.
FIXED_DATE = (1980, 1, 1, 0, 0, 0)
FILE_MODE = 0o644


def integration_files() -> list[str]:
    """Return the integration's files, relative to its folder, in a fixed order."""
    return sorted(
        path.relative_to(INTEGRATION).as_posix()
        for path in INTEGRATION.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    )


def build() -> None:
    """Write the zip."""
    DIST.mkdir(exist_ok=True)
    with zipfile.ZipFile(PACKAGE, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in integration_files():
            info = zipfile.ZipInfo(f"{DOMAIN}/{name}", date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100000 | FILE_MODE) << 16
            archive.writestr(info, (INTEGRATION / name).read_bytes())


def main() -> int:
    """Build the zip and check it."""
    build()
    print(f"Built {PACKAGE.relative_to(DIST.parent)}")
    return check_package.main()


if __name__ == "__main__":
    sys.exit(main())
