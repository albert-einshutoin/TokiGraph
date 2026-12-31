"""Compile one kernel with a visit counter. No edits or copies of product sources."""

from pathlib import Path
import subprocess
import sys

core = Path("Sources/TokiGraph")
source = (core / "EvidenceQuery.swift").read_text()
marker = "var visits = 0"
if source.count(marker) != 1:
    raise ValueError("visit counter changed")
recorded = source.replace(marker, marker + "\n        defer { Boundary.visits = visits }")
subprocess.run(
    [
        "swiftc",
        "-swift-version",
        "6",
        "-O",
        "-whole-module-optimization",
        "-j",
        "1",
        "-module-name",
        "ASProbe",
        "-parse-as-library",
        core / "ProductWire.swift",
        core / "Product.swift",
        core / "EvidenceQueryContract.swift",
        Path(__file__).with_name("Boundary.swift"),
        "-",
        "-o",
        sys.argv[1],
    ],
    input=recorded,
    text=True,
    check=True,
    timeout=90,
)
