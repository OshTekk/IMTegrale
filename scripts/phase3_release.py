"""Switch a prevalidated release tuple with one same-filesystem rename."""

import argparse
import re
from pathlib import Path
from tempfile import TemporaryDirectory


def select_release(root: Path, name: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        raise ValueError("invalid release name")
    relative = Path("releases") / name
    release = root / relative
    components = (release / name for name in ("source", "runtime", "frontend"))
    if release.is_symlink() or any(path.is_symlink() or not path.is_dir() for path in components):
        raise ValueError("incomplete release tuple")
    with TemporaryDirectory(prefix=".selection-", dir=root) as directory:
        pending = Path(directory) / "current"
        pending.symlink_to(relative, target_is_directory=True)
        pending.replace(root / "current")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("release")
    options = parser.parse_args()
    select_release(options.root, options.release)
