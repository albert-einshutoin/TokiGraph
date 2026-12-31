"""Check a join that preserves visits, including rows that fail the predicate."""

import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from fixtures import LAST, normalize, unpack

# A rejected child still costs a visit. Only active, eligible parents generate child rows.
VISITS = """
SELECT -1 AS parent,i, (kind=0 AND d<>0 AND vf<=:v AND :v<vt AND kf<=:k AND :k<kt) AS ok
FROM edges WHERE s=0
UNION ALL
SELECT a.i,b.i, (b.kind=1 AND b.d NOT IN (0,a.d) AND b.vf<=:v AND :v<b.vt AND b.kf<=:k AND :k<b.kt)
FROM edges a JOIN edges b ON b.s=a.d
WHERE :depth=2 AND a.s=0 AND a.kind=0 AND a.d<>0 AND a.vf<=:v AND :v<a.vt AND a.kf<=:k AND :k<a.kt
"""


def walk(db, head, known):
    _, _, valid, _, _, depth, visits, _, _ = head
    rows = db.execute(
        "SELECT * FROM ("
        + VISITS
        + """)
        ORDER BY parent=-1 DESC, parent DESC, i LIMIT :bound""",
        {"v": valid, "k": known, "depth": depth, "bound": visits + 1},
    )
    return consume(rows, head)


def consume(rows, head):
    depth, visits, limit, code = head[5:]
    pairs = []
    for pos, (parent, i, ok) in enumerate(rows):
        if pos == visits:
            return code or 2, pairs
        if not ok:
            continue
        if parent == -1:
            if depth == 1:
                return code or 1, pairs
        elif len(pairs) == limit:
            return code or 3, pairs
        else:
            pairs.append((parent, i))
    return code, pairs


def build(edges):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE edges(i INTEGER PRIMARY KEY,s,d,kind,vf,vt,kf,kt)")
    db.executemany("INSERT INTO edges VALUES(?,?,?,?,?,?,?,?)", ((i, *e) for i, e in enumerate(edges)))
    db.execute("CREATE INDEX sr ON edges(s,kind)")
    return db


def check(q, expected, repeats, warm=0):
    head, edges, visible = normalize(q, LAST)
    samples = []
    for j in range(repeats):
        start = time.perf_counter_ns()
        db = build(edges)
        mid = time.perf_counter_ns()
        pair = [walk(db, head, k) for k in head[3:5]]
        end = time.perf_counter_ns()
        db.close()
        for (code, paths), out in zip(pair, expected):
            line = [code, *(i for path in paths for i in path)]
            assert unpack(" ".join(map(str, line)), q, visible) == out
        if j >= warm:
            samples.append((mid - start, end - mid))
    return samples


if __name__ == "__main__":
    from compare import BIN, SAMPLE, WARM, describe, graphs, matrix, reference, timed

    if not __debug__:
        raise RuntimeError("assertions required")
    results = {}
    with subprocess.Popen(
        timed("visits", [BIN / "tokigraph"]), stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as p:
        for i, q in enumerate(matrix()):
            _, replies = reference(p, q, LAST, str(i))
            check(q, [r["output"] for r in replies], 1)
        results["matched_pairs"] = i + 1
        for name, q in graphs():
            _, replies = reference(p, q, LAST, name)
            samples = check(q, [r["output"] for r in replies], WARM + SAMPLE, WARM)
            results[name] = samples
            print(name, *(describe(col) for col in zip(*samples)))
        p.stdin.close()
        assert p.wait(timeout=5) == 0
    print("matrix pairs", results["matched_pairs"])
    with (Path(sys.argv[2]) / "visits.json").open("x") as f:
        json.dump(results, f, indent=1)
