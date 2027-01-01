"""Check the two E15 studies before comparing timings. Takes a results directory."""
import json
from pathlib import Path
from statistics import median
import sys

folder = Path(sys.argv[1])


def read(name):
    return json.loads((folder / (name + ".json")).read_text())


if not __debug__:
    raise RuntimeError("run without -O")

routes = read("checked-routes")
assert (routes["queries"], routes["permutations"], routes["paths"], routes["absent_within_depth"]) == (
    256, 3, 1310, 482)
delta = read("checked-delta")
for size in ("2", "128", "1024"):
    pair = delta[size]
    assert len(pair) == 2 and all(len(series) == 30 for series in pair)
    print(size, [(median(series), sorted(series)[28]) for series in pair])

for mode in ("normal", "hub"):
    db = read("final-db-" + mode)
    hub = mode == "hub"
    root = 0 if hub else 1
    assert db["hub"] == hub and db["remaining"] == 991000 and db["equal_rows"] == 1001000
    assert db["reverse_witness"] == [100000 + root * 9, root, root, 100000 + root * 9, root]
    for index in ("scan", "forward", "both"):
        for order in ("direct", "inverse"):
            row = db[index][order]
            assert len(row["samples"]) == 30 and row["partial"] == (30 if hub else 0)
    for phase in ("initial", "reverse", "rebuild"):
        swift = read(f"checked-{phase}-{mode}")
        assert swift["distribution"] == mode and swift["phase"] == phase
        assert len(swift["samples"]) == 30 and sorted(swift["samples"])[28] == swift["p95"]
        if phase != "reverse":
            assert swift["prefix"] == db["prefix" if phase == "initial" else "changed_prefix"]
            assert len(swift["prefix"]) == (20 if hub else 9)
            assert swift["partial"] == hub
        print(mode, phase, swift["build_ms"], swift["p95"], swift["max_rss_bytes"])
    print("update/rebuild", db["apply_ms"] / db["rebuild_ms"],
          "readers", [median(t) for t in db["read_ms"].values()])
