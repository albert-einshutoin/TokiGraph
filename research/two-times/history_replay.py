"""End-to-end, serial E11 replay. Run with normal assertions and CPython 3.12."""
from collections import defaultdict, Counter
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

import networkx as nx
from as_compare import cli_session, decode_reply, summary
from history_data import AS, BPI, END, topologies, workflows

HERE = Path(__file__).parent
ENGINES = ["swift", "networkx", "sqlite"]
REPEATS = 3


def encode(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def reference(q, edges):
    # Independent of the three implementations. Unlimited inner join on active visible edges.
    outgoing = defaultdict(list)
    for e in sorted(edges, key=lambda r: r["id"]):
        if (e["visible"] and e["target"] not in (q["startId"], e["source"])
                and all(e[k+"From"] <= q[k+"At"] < e.get(k+"To", "~") for k in ("known", "valid"))):
            outgoing[e["source"]].append(e)
    return [dict(targetId=b["target"], edgeIds=[a["id"], b["id"]],
                 evidenceRefs=[a["evidenceRef"], b["evidenceRef"]])
            for a in reversed(outgoing[q["startId"]]) if a["relation"] == "thread"
            for b in outgoing[a["target"]] if b["relation"] == "document"]


def prepare(key, q, truth):
    edges = q["edges"]
    chunks = [encode(dict(q, edges=edges[i:i+1024])) for i in range(0, len(edges), 1024)]
    assert all(len(c) <= 1 << 20 for c in chunks)
    full = reference(q, edges)
    first = reference(q, edges[:1024])
    # These two datasets have distinct thread targets, so each edge is visited at most once.
    return key, chunks, truth, full, first[:64], len(edges) <= 1024 and len(first) <= 64


def exchange(gate, worker, mode, item, fault=None):
    key, chunks, truth, full, first, fits = item
    start = time.perf_counter_ns()
    reply = gate(f"{mode} {len(chunks)}".encode())
    for chunk in chunks:
        assert reply == b"next\n"
        reply = gate(chunk)
    values = Counter()
    outputs = []
    while not reply.startswith(b"error "):
        if b'"schema"' not in reply:
            break
        values["calls"] += 1
        assert values["calls"] <= 256
        request = reply[:-1]
        ns, seen, data = worker(request).split(b" ", 2)
        values.update(core=int(ns), visits=int(seen), wire_bytes=len(request)+len(data)-1)
        assert values["visits"] <= 32768
        if fault and values["calls"] == 2:
            bad = decode_reply(data)
            if fault == "stale":
                bad["expectedRevision"] = "old"
            if fault == "denied":
                bad["scopeRef"] = "other"
            if fault == "missing":
                bad["output"]["bindings"] = []
            data = b'{"output":\n' if fault == "broken" else encode(bad) + b"\n"
        reply = gate(data[:-1])
        outputs.append(data)
    elapsed = time.perf_counter_ns() - start
    assert elapsed <= 30_000_000_000, key
    if fault:
        code = {"broken": "invalid", "missing": "denied"}.get(fault, fault)
        assert len(outputs) == 2 and reply == f"error {code}\n".encode(), (key, fault, reply[:60])
        return elapsed
    result = decode_reply(reply)
    complete = mode == "pages" or fits
    assert result["complete"] == complete and result["pages"] == len(outputs)
    answers = [decode_reply(d)["output"] for d in outputs]
    found = [b for a in answers for b in a["bindings"]]
    assert found == (full if complete else first) and result["returned"] == len(found), key
    assert all((a["coverage"] == "complete") == complete for a in answers)
    assert values["visits"] <= 1024 * len(outputs)
    values.update(wall=elapsed, host_bytes=sum(map(len, chunks)), tasks=1, complete=int(complete),
                  possible=len(full), found=len(found), omitted=len(full)-len(found))
    for phase in ("decode", "input", "encode", "exchange", "verify", "port"):
        values[phase] = result[phase]
    values["plan_and_collect"] = result.get("collection", result["port"]) - result["port"]
    if truth is not None:
        # Compare against the source event, not the graph-derived oracle.
        observed = {b["edgeIds"][0].split("-")[0]: b["targetId"]
                    for b in found if b["targetId"] in END}
        assert all(truth[k] == name for k, name in observed.items())
        closed = sum(v is not None for v in truth.values())
        if complete:
            assert len(observed) == closed
        values.update(cases=len(truth), closed=closed, evidenced=len(observed),
                      confirmed=len(observed) if complete else 0,
                      unresolved=len(truth)-closed, held=closed if not complete else 0)
    return values


def launch(stack, folder, engine, mode, tag):
    log = Path(os.environ["VERIFY_LOGS"])
    files = []

    def start(name, cmd):
        path = log / f"{tag}-{name}.rss"
        files.append(path)
        return stack.enter_context(cli_session(["/usr/bin/time", "-l", "-o", path, *cmd]))

    gate = start("gate", [folder / "history"])
    binary = "before" if mode == "single" else "after"
    cmd = ([folder / binary, "worker"] if engine == "swift"
           else [sys.executable, "-B", HERE / "as_compare.py", engine])
    return gate, start("worker", cmd), files


def metrics(path):
    report = path.read_text()
    user, system = re.search(r"([\d.]+) user\s+([\d.]+) sys", report).groups()
    return dict(cpu_s=float(user)+float(system),
                rss_bytes=int(re.search(r"(\d+)\s+maximum resident set size", report)[1]))


def replay(folder, engine, mode, items, tag):
    with ExitStack() as stack:
        gate, worker, files = launch(stack, folder, engine, mode, tag)
        # One tiny identical warm-up. Process CPU/RSS includes startup and warm-up.
        exchange(gate, worker, mode, items[4])
        cpu = time.process_time()
        results = {item[0]: exchange(gate, worker, mode, item) for item in items}
        driver = time.process_time() - cpu
    return dict(engine=engine, mode=mode, driver_s=driver, gate=metrics(files[0]),
                worker=metrics(files[1]), results=results)


def recover(folder, engine, sample):
    results = {}
    with ExitStack() as stack:
        gate, worker, _ = launch(stack, folder, engine, "pages", "fault-"+engine)
        for fault in ("broken", "stale", "denied", "missing"):
            rejected = exchange(gate, worker, "pages", sample, fault)
            # New fully authorized fixture, no reuse of earlier replies.
            clean = exchange(gate, worker, "pages", sample)
            results[fault] = dict(failed_ns=rejected, fresh_ns=clean["wall"], calls=clean["calls"])
    return results


def main(folder, output):
    assert nx.__version__ == "3.7" and sqlite3.sqlite_version == "3.50.4"
    report = dict(as_sha256=AS, bpi_sha256=BPI, snapshots={}, history={}, trials=[], faults={},
                  nx=nx.__version__, sqlite=sqlite3.sqlite_version, python=sys.version, load=[])
    items = [prepare(*t) for t in topologies(folder / "as.tar.gz", report["snapshots"])]
    items.extend(prepare(*t) for t in workflows(folder / "bpi.xes.gz", report["history"]))
    assert len(items) == len({task[0] for task in items}) == 77
    sample = next(t for t in items if t[0].startswith("bpi-final") and len(t[3]) > 128)
    paths = [*Path("Sources/TokiGraph").glob("*.swift"), folder/"before", folder/"after",
             folder/"history", *[HERE/p for p in ("history_replay.py", "history_data.py",
                 "History.swift", "build_history.py", "as_compare.py", "compare_oss.py",
                 "fixtures.py", "visits.py", "Boundary.swift", "build_probe.py")]]
    report["sha256"] = {p.name: sha256(p.read_bytes()).hexdigest() for p in paths}
    for engine in ENGINES:
        report["faults"][engine] = recover(folder, engine, sample)
    print("recovery ok", len(items), flush=True)
    expected = {}
    for r in range(REPEATS):
        for pos, engine in enumerate(ENGINES[r:] + ENGINES[:r]):
            modes = ["single", "pages"]
            for mode in modes[::-1] if (r+pos) % 2 else modes:
                report["load"].append(os.getloadavg())
                trial = replay(folder, engine, mode, items, f"{r}-{mode}-{engine}")
                rows = trial["results"]
                for key, row in rows.items():
                    check = {k: v for k, v in row.items() if k not in
                             ("input", "decode", "encode", "verify", "wall", "exchange", "port",
                              "plan_and_collect", "core")}
                    assert expected.setdefault((mode, key), check) == check, (key, engine, mode)
                print(r, engine, mode, summary([v["wall"] for v in rows.values()]), flush=True)
                report["trials"].append(trial)
    with output.open("x") as out:
        json.dump(report, out, indent=2)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
