"""Check a local CLI archive in memory. Write it only for an explicit destination."""

import hashlib
import re
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

binary = Path(sys.argv[1])
version = Path("VERSION").read_text().strip()
if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}(?:-dev\.[1-9][0-9]*)?", version):
    raise ValueError("expected a release version or X.Y.Z-dev.N")
arch = subprocess.check_output(["lipo", "-archs", binary], text=True).strip()
if arch not in ("arm64", "x86_64"):
    raise ValueError(f"expected a single macOS architecture, got {arch!r}")

name = f"tokigraph-{version}-macos-{arch}.zip"
files = {
    item: Path(item)
    for item in [
        "VERSION",
        "LICENSE",
        "README.md",
        "docs/contract.md",
        "examples/request.jsonl",
        "contracts/v1/schema.json",
        "contracts/v1/cases.json",
    ]
}
files["tokigraph"] = binary
buffer = BytesIO()
with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
    for member, path in files.items():
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"expected a regular file: {path}")
        archive.write(path, member)
with ZipFile(buffer) as archive:
    if archive.namelist() != list(files) or not (archive.getinfo("tokigraph").external_attr >> 16) & 0o111:
        raise ValueError("bad package contents or executable mode")
    for member, path in files.items():
        if archive.read(member) != path.read_bytes():
            raise ValueError(f"package mismatch: {member}")
print(f"checked {name} ({len(files)} entries)")

if len(sys.argv) == 3:
    dest = Path(sys.argv[2])
    dest.mkdir(parents=True, exist_ok=True)
    checksum = dest / (name + ".sha256")
    if checksum.exists():
        raise FileExistsError(checksum)
    data = buffer.getvalue()
    with (dest / name).open("xb") as out:
        out.write(data)
    with checksum.open("x") as out:
        print(hashlib.sha256(data).hexdigest(), " " + name, file=out)
    print(dest / name)
