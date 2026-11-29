"""Build dist/gitea_marketplace.zip, the release attachment.

The zip holds the contents of custom_components/gitea_marketplace/ at its
root, which is what hacs.json's zip_release expects (and what Gitea
Marketplace itself installs from). Python caches are left out.

Standard library only; used by the Gitea workflow.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "custom_components" / "gitea_marketplace"
DIST = ROOT / "dist"
FILENAME = "gitea_marketplace.zip"


def main() -> int:
    DIST.mkdir(exist_ok=True)
    target = DIST / FILENAME
    files = sorted(
        path
        for path in SOURCE.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    )
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.relative_to(SOURCE).as_posix())
    print(f"{target} ({len(files)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
