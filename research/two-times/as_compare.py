"""E10: a single Swift exchange boundary for topology-derived, prevalidated fixtures."""

import json
import os
import re
import sqlite3
import sys
from collections import Counter
from contextlib import ExitStack, closing
from hashlib import sha256
from math import ceil
from pathlib import Path
from time import perf_counter_ns as clock

import visits
from as_graph import DIGEST, frames
from fixtures import normalize, unpack

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from script.cli_io import cli_session, decode_reply

REPEATS = 5


def worker(engine):
    if engine == "networkx":
        from compare_oss import networkx_rows
    # Count rows consumed, not the extra probe row or the DB's internal work.
    consume = visits.consume

    def counted(stream, head):
        def trace():
            nonlocal count
            for row in stream:
                count += 1
                yield row

        return consume(trace(), head)

    for line in sys.stdin.buffer:
        r = decode_reply(line)
        q = r["input"]
        # Instrument only the first (untimed) pass. The actual query is unchanged.
        count = 0
        visits.consume = counted if r["requestId"].startswith("count-") else consume
        start = clock()
        head, rows, visible = normalize(q, q["knownAt"])
        if engine == "networkx":
            code, pairs = visits.consume(networkx_rows(head, rows), head)
        else:
            with closing(visits.build(rows)) as db:
                code, pairs = visits.walk(db, head, head[3])
        output = unpack(" ".join(map(str, [code, *(i for pair in pairs for i in pair)])), q, visible)
        elapsed = clock() - start
        reply = {k: r[k] for k in ("requestId", "scopeRef", "workId", "schema")}
        reply.update(expectedRevision=r["revision"], output=output)
        print(elapsed, min(count, q["maxEdges"]), json.dumps(reply, separators=(",", ":")), flush=True)


def summary(values):
    ordered = sorted(values)
    return [ordered[ceil(len(ordered) * p) - 1] for p in (0.5, 0.95)]


def run(folder, output):
    import networkx as nx
    from compare_oss import all_paths

    logdir = Path(os.environ["VERIFY_LOGS"])
    commands = {name: [folder / name, "worker"] for name in ("before", "after")}
    commands.update({name: [sys.executable, "-B", __file__, name] for name in ("networkx", "sqlite")})
    engines = list(commands)
    workloads = list(frames(folder / "as.txt.gz"))
    samples, references = {}, {}
    totals = Counter()
    files = [
        Path(__file__),
        Path(__file__).with_name("Boundary.swift"),
        Path(__file__).with_name("build_probe.py"),
        Path(__file__).with_name("as_graph.py"),
        Path(__file__).with_name("compare_oss.py"),
        Path(visits.__file__),
        Path(__file__).with_name("fixtures.py"),
        folder / "before",
        folder / "after",
        *Path("Sources/TokiGraph").glob("*.swift"),
    ]
    with ExitStack() as stack:

        def start(name, cmd):
            return stack.enter_context(
                cli_session(["/usr/bin/time", "-l", "-o", logdir / (name + ".rss"), *cmd])
            )

        gate = start("gate", [folder / "after", "gate"])
        workers = {name: start(name, cmd) for name, cmd in commands.items()}
        local = {name: start(name + "-cli", [folder / name, "cli"]) for name in ("before", "after")}
        for epoch in range(REPEATS + 1):
            for index, (key, size, degree, q, raw) in enumerate(workloads):
                if not epoch:
                    samples[key] = dict(
                        size=size,
                        degree=degree,
                        edges=len(q["edges"]),
                        bytes=len(raw),
                        ns={k: [] for k in engines},
                        local={k: [] for k in local},
                    )
                case = samples[key]
                req = raw if epoch else raw.replace(b'"requestId":"', b'"requestId":"count-', 1)
                shift = (index + epoch) % len(engines)
                for name in engines[shift:] + engines[:shift]:
                    t0 = clock()
                    assert gate(req) == b"go\n"
                    elapsed, seen, reply = workers[name](req).split(b" ", 2)
                    assert gate(reply[:-1]) == b"ok\n"
                    wall = clock() - t0
                    decoded = decode_reply(reply)
                    if key not in references:
                        references[key] = decoded
                        out = decoded["output"]
                        paths = all_paths(q)
                        bindings = out["bindings"]
                        assert bindings == paths[: len(bindings)]
                        if out["coverage"] == "complete":
                            assert paths == bindings
                        case.update(
                            visits=int(seen),
                            available=len(paths),
                            returned=len(bindings),
                            coverage=out["coverage"],
                            reason=out.get("reason"),
                        )
                        totals.update(
                            requests=1,
                            visits=int(seen),
                            available=len(paths),
                            returned=len(bindings),
                            omitted=len(paths) - len(bindings),
                        )
                        totals[out.get("reason", "complete")] += 1
                    if not epoch or name in local:
                        assert int(seen) == case["visits"], (key, name, seen, case)
                    if epoch:
                        case["ns"][name].append([int(elapsed), wall])
                    assert decoded == references[key], (key, name, decoded)
                if not epoch:
                    references[key]["requestId"] = key
                for name in list(local) if (index + epoch) % 2 else list(reversed(local)):
                    t0 = clock()
                    reply = local[name](raw)
                    wall = clock() - t0
                    assert decode_reply(reply) == references[key]
                    if epoch:
                        case["local"][name].append(wall)
    assert len(samples) == totals["requests"] == 48
    rss = {}
    for name in [*engines, "gate", "before-cli", "after-cli"]:
        text = (logdir / (name + ".rss")).read_text()
        rss[name] = int(re.search(r"(\d+)\s+maximum resident set size", text)[1])
    results = dict(
        snapshot=DIGEST,
        networkx=nx.__version__,
        sqlite=sqlite3.sqlite_version,
        python=sys.version,
        repeats=REPEATS,
        totals=totals,
        rss_bytes=rss,
        cases=samples,
        sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in files},
    )
    with output.open("x") as dest:
        json.dump(results, dest, indent=2)
    print(totals, rss)
    for name in engines:
        times = [pair for case in samples.values() for pair in case["ns"][name]]
        print(name, "core,port", *(summary(t) for t in zip(*times)))
        if name in local:
            print(name, "local", summary([v for case in samples.values() for v in case["local"][name]]))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    if sys.argv[1] in {"networkx", "sqlite"}:
        worker(sys.argv[1])
    else:
        run(Path(sys.argv[1]), Path(sys.argv[2]))
