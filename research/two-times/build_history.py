"""Add timers only to the research build, without changing the shared port."""
from pathlib import Path
import subprocess
import sys

core = Path("Sources/TokiGraph")
wire = (core / "ProductWire.swift").read_text()
for name, step in (
    ("input", "try P.validateInput(input)"),
    ("encode", "try ProductWire.encode(request)"),
    ("verify", "try P.verify(output, for: input)"),
):
    if wire.count(step) != 1:
        raise ValueError("ProductPort timing point changed")
    wire = wire.replace(step, f'try History.timed("{name}") {{ {step} }}')
subprocess.run(
    ["swiftc", "-swift-version", "6", "-O", "-whole-module-optimization", "-j", "1",
     "-parse-as-library", core / "EvidenceQuery.swift", core / "EvidenceQueryContract.swift",
     Path(__file__).with_name("History.swift"), "-", "-o", sys.argv[1]],
    input=wire, text=True, check=True, timeout=150,
)
