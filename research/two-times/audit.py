"""Run after compare.py, with the same arguments."""
import collections
import json
from pathlib import Path
import subprocess
import sys

from compare import BIN, LAST, describe, frame, graphs, joined, matrix, normalize, reference, timed, unpack

counts = collections.Counter()
with subprocess.Popen(timed("audit", [BIN/"tokigraph"]), stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
    for i, q in enumerate(matrix()):
        if q["maxDepth"] != 2:
            continue
        norm = normalize(q, LAST)
        _, rs = reference(p, q, LAST, str(i))
        for r, paths in zip(rs, joined(norm)[0]):
            counts["depth2"] += 1
            # Best effort ORDER BY + LIMIT, including one extra row to detect result truncation.
            reason = norm[0][8] or (3 if len(paths) > q["limit"] else 0)
            line = [reason, *(idx for pair in paths[:q["limit"]] for idx in pair)]
            candidate = unpack(" ".join(map(str,line)),q,norm[2])
            counts["different"] += r["output"] != candidate
            counts["paths"] += r["output"]["bindings"] != candidate["bindings"]
            counts["false_complete"] += candidate["coverage"] == "complete" and r["output"]["coverage"] != "complete"
    p.stdin.close()
    assert p.wait(timeout=5) == 0

payload = b"".join(frame(q,t,name+str(i)) for name,q in graphs() for i,t in enumerate((q["knownAt"],LAST)))
r = subprocess.run(timed("stages",[BIN/"stages"]),input=payload,capture_output=True,timeout=45,check=True)
rows = iter(r.stdout.splitlines())
samples = {}
for name,_ in graphs():
    batch = [list(map(int,next(rows).split())) for _ in range(24)]
    assert all(len(row) == 4 for row in batch)
    samples[name] = batch
    print(name, *(describe(col) for col in zip(*batch)))
assert next(rows,None) is None
print(counts)
with (Path(sys.argv[2])/"audit.json").open("x") as f:
    json.dump(dict(sql=counts, stages_ns=samples), f, indent=1)
