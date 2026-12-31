"""E9. Run from the package root. Workers accept only this driver's synthetic frames."""

import json
import signal
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from contextlib import ExitStack, closing
from hashlib import sha256
from math import ceil
from pathlib import Path

import networkx as nx
import visits
from fixtures import (
    CASES,
    FIRST,
    LAST,
    edge,
    frame,
    graphs,
    matrix,
    normalize,
    query,
    unpack,
)


def networkx_rows(head, rows):
    graph = nx.MultiDiGraph()
    graph.add_node(0)
    for i, (s, d, *_) in enumerate(rows):
        graph.add_edge(s, d, key=i)

    def outgoing(node):
        # The graph groups parallel edges by destination, not by global edge ID.
        return sorted(i for _, _, i in graph.out_edges(node, keys=True))

    def matches(i, kind):
        s, d, rel, vf, vt, kf, kt = rows[i]
        return rel == kind and d not in (0, s) and vf <= head[2] < vt and kf <= head[3] < kt

    parents = []
    for i in outgoing(0):
        ok = matches(i, 0)
        yield -1, i, ok
        if ok:
            parents.append(i)
    for i in reversed(parents):
        for j in outgoing(rows[i][1]):
            yield i, j, matches(j, 1)


def all_paths(q):
    # Independent control using the public path generator without a visit budget.
    g = nx.MultiDiGraph()
    g.add_node(q["startId"])
    targets = set()
    for e in q["edges"]:
        if (
            e["visible"]
            and e["validFrom"] <= q["validAt"] < e.get("validTo", "~")
            and e["knownFrom"] <= q["knownAt"] < e.get("knownTo", "~")
        ):
            g.add_edge(e["source"], e["target"], key=e["id"], edge=e)
            if e["relation"] == "document":
                targets.add(e["target"])
    found = []
    for path in nx.all_simple_edge_paths(g, q["startId"], targets, cutoff=q["maxDepth"]):
        if len(path) == 2:
            a, b = (g.edges[k]["edge"] for k in path)
            if (a["relation"], b["relation"]) == ("thread", "document"):
                found.append(
                    {
                        "targetId": b["target"],
                        "edgeIds": [a["id"], b["id"]],
                        "evidenceRefs": [a["evidenceRef"], b["evidenceRef"]],
                    }
                )
    found.sort(key=lambda x: x["edgeIds"][1])
    found.sort(key=lambda x: x["edgeIds"][0], reverse=True)
    return found


def adapter(engine, request):
    q = request["input"]
    reply = {k: request[k] for k in ("requestId", "workId", "scopeRef", "schema")}
    reply["expectedRevision"] = request["revision"]
    try:
        head, rows, visible = normalize(q, q["knownAt"])
    except ValueError as err:
        if str(err) not in {"limit", "invalid"}:
            raise
        return dict(reply, error={"code": str(err), "reason": str(err)})
    if engine == "networkx":
        code, pairs = visits.consume(networkx_rows(head, rows), head)
    else:
        with closing(visits.build(rows)) as db:
            code, pairs = visits.walk(db, head, head[3])
    line = " ".join(map(str, [code, *(i for pair in pairs for i in pair)]))
    return dict(reply, output=unpack(line, q, visible))


def roundtrip(child, raw):
    child.stdin.write(raw)
    child.stdin.flush()
    return json.loads(child.stdout.readline())


def check(workers):
    counts = Counter()

    def compare(q):
        raw = frame(q, q["knownAt"], "check")
        ref = roundtrip(workers["swift"], raw)
        for name in ("networkx", "sqlite"):
            candidate = roundtrip(workers[name], raw)
            assert candidate == ref, (name, counts, candidate, ref)
        counts["frames"] += 1
        if "error" in ref:
            counts[ref["error"]["code"]] += 1
        else:
            out = ref["output"]
            paths = all_paths(q)
            bindings = out["bindings"]
            assert bindings == paths[: len(bindings)]
            if out["coverage"] == "complete":
                assert bindings == paths
            counts["paths"] += len(bindings)
            counts[out["coverage"]] += 1
            counts["post_limit_diff"] += bindings != paths[: q["limit"]]
        return ref

    for case in CASES:
        reply = compare(case["input"])
        if "error" in case:
            assert reply["error"]["code"] == case["error"]
        else:
            assert reply["output"] == case["output"]
    assert compare(query([edge(str(i), "R", "D") for i in range(1025)]))["error"]["code"] == "limit"
    for q in matrix():
        for instant in (FIRST, LAST):
            compare(dict(q, knownAt=instant))
    for _, q in graphs():
        for instant in (FIRST, LAST):
            compare(dict(q, knownAt=instant))
    assert counts["frames"] == 455 and counts["post_limit_diff"] > 0
    return counts


def measure(workers):
    samples = {}
    order = list(workers)
    for name, q in graphs():
        raw = [frame(q, at, name) for at in (FIRST, LAST)]
        ref = [roundtrip(workers["swift"], r) for r in raw]
        ns = {k: [] for k in workers}
        for shift in range(3):
            for engine in order[shift:] + order[:shift]:
                for i in range(9):
                    start = time.perf_counter_ns()
                    answers = [roundtrip(workers[engine], r) for r in raw]
                    elapsed = time.perf_counter_ns() - start
                    assert answers == ref, (name, engine)
                    if i >= 2:
                        ns[engine].append(elapsed)
        samples[name] = {
            "pair_ns": ns,
            "bytes": sum(map(len, raw)),
            "bindings": [len(r["output"]["bindings"]) for r in ref],
            "coverage": [r["output"]["coverage"] for r in ref],
        }
        print(name, {k: [sorted(v)[ceil(len(v) * p) - 1] for p in (0.5, 0.95)] for k, v in ns.items()})
    return samples


def timed_out(signum, frame):
    raise TimeoutError("comparison exceeded 120 seconds")


def main(cli, result):
    commands = {
        "swift": [cli],
        **{k: [sys.executable, "-B", __file__, "--worker", k] for k in ("networkx", "sqlite")},
    }
    signal.signal(signal.SIGALRM, timed_out)
    with ExitStack() as stack:
        workers = {
            k: stack.enter_context(subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE))
            for k, cmd in commands.items()
        }
        signal.alarm(120)
        try:
            counts = check(workers)
            print(counts)
            samples = measure(workers)
            for worker in workers.values():
                worker.stdin.close()
                assert worker.stdout.read(1) == b"" and worker.wait(timeout=5) == 0
        finally:
            signal.alarm(0)
            for worker in workers.values():
                if worker.poll() is None:
                    worker.kill()
    files = [
        Path(cli),
        Path(__file__),
        Path(__file__).with_name("fixtures.py"),
        Path(visits.__file__),
        Path(nx.__file__).parent / "algorithms/simple_paths.py",
        Path("Sources/TokiGraph/EvidenceQuery.swift"),
        Path("contracts/v1/cases.json"),
    ]
    with Path(result).open("x") as out:
        json.dump(
            {
                "python": sys.version,
                "networkx": nx.__version__,
                "sqlite": sqlite3.sqlite_version,
                "counts": counts,
                "samples": samples,
                "sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in files},
            },
            out,
            indent=2,
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    if sys.argv[1] == "--worker" and sys.argv[2] in ("networkx", "sqlite"):
        for line in sys.stdin.buffer:
            print(json.dumps(adapter(sys.argv[2], json.loads(line)), separators=(",", ":")), flush=True)
    else:
        main(*sys.argv[1:])
