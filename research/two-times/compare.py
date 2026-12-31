"""Offline comparison for TokiGraph. Run from the repo root via verify-tmp. Synthetic frames only."""
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

from fixtures import CASES, LAST, edge, frame, graphs, matrix, normalize, query, unpack
from fixtures import CUT as CUT, FIRST as FIRST  # Used by the shared pair benchmark.

BIN = Path(sys.argv[1])
LOGS = Path(os.environ["VERIFY_LOGS"])
WARM, SAMPLE = 12, 80
LANGS = ["swift", "rust", "cpp"]


def exchange(p, frames):
    replies = []
    for raw in frames:
        p.stdin.write(raw)
        p.stdin.flush()
        replies.append(json.loads(p.stdout.readline()))
    return replies


def encode(norm, reps):
    head, rows, _ = norm
    return " ".join(map(str, (*head, reps, *itertools.chain.from_iterable(rows)))) + "\n"


SQL = """WITH active AS (SELECT * FROM edges WHERE vf<=:v AND :v<vt AND kf<=:k AND :k<kt)
SELECT a.i,b.i FROM active a JOIN active b ON a.d=b.s
WHERE a.s=0 AND a.kind=0 AND b.kind=1 AND a.d<>0 AND b.d NOT IN (0,a.d)
ORDER BY a.i DESC,b.i ASC"""


def joined(norm):
    head, rows, _ = norm
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE edges(i INTEGER PRIMARY KEY,s,d,kind,vf,vt,kf,kt)")
        db.executemany("INSERT INTO edges VALUES(?,?,?,?,?,?,?,?)", ((i,*r) for i,r in enumerate(rows)))
        db.execute("CREATE INDEX sr ON edges(s,kind)")
        mid = time.perf_counter_ns()
        pair = [list(db.execute(SQL, {"v":head[2], "k":k})) for k in head[3:5]]
        end = time.perf_counter_ns()
        return pair, mid, end
    finally:
        db.close()


def timed(name, cmd):
    return ["/usr/bin/time", "-l", "-o", str(LOGS / (name+".time")), *cmd]


def reference(p, q, end, label):
    frames = [frame(q, k, label+str(i)) for i, k in enumerate((q["knownAt"],end))]
    replies = exchange(p, frames)
    for i, r in enumerate(replies):
        assert {k:r[k] for k in ("schema","requestId","scopeRef","workId","expectedRevision")} == dict(
            schema="graph/query/v1", requestId=label+str(i), scopeRef="s", workId="w", expectedRevision="r")
    return frames, replies


def sample(timer, count, warm, fn, expected):
    for i in range(warm+count):
        t = time.perf_counter_ns()
        actual = fn()
        dt = time.perf_counter_ns()-t
        assert actual == expected
        if i >= warm:
            timer.append(dt)


def prepare(p, metrics):
    jobs, previous = [], None
    for c in CASES + [dict(name="oversize", input=query([edge(str(i),"R","D") for i in range(1025)]), error="limit")]:
        q = c["input"]
        _, refs = reference(p, q, q["knownAt"], c["name"])
        if "error" in c:
            assert all(r["error"]["code"] == c["error"] for r in refs)
            try:
                normalize(q, q["knownAt"])
            except ValueError as err:
                assert str(err) == c["error"]
            else:
                raise AssertionError(c["name"])
        else:
            assert all(r["output"] == c["output"] for r in refs)
            jobs.append((q, normalize(q, q["knownAt"]), [c["output"]]*2, None))
    cuts = {"size_exceeds_budget_result":0, "missing_if_distinct_target":0, "order_if_ascending":0}
    for i, q in enumerate(matrix()):
        _, replies = reference(p, q, LAST, "matrix"+str(i))
        expected = [r["output"] for r in replies]
        if i%2:
            assert expected == previous
        previous = expected
        norm = normalize(q, LAST)
        full = joined(norm)[0]
        for out, paths in zip(expected, full):
            unbounded = unpack("0 "+" ".join(str(x) for path in paths for x in path), q, norm[2])
            assert out["bindings"] == unbounded["bindings"][:len(out["bindings"])]
            if out["coverage"] == "complete":
                assert out == unbounded
            cuts["size_exceeds_budget_result"] += len(paths) > len(out["bindings"])
            cuts["order_if_ascending"] += sorted(paths) != paths
            cuts["missing_if_distinct_target"] += len({b["targetId"] for b in out["bindings"]}) < len(out["bindings"])
        jobs.append((q,norm,expected,None))
    metrics["matrix"] = dict(pairs=i+1, **cuts)
    for name,q in graphs():
        frames, refs = reference(p,q,LAST,name)
        norm = normalize(q,LAST)
        expected = [r["output"] for r in refs]
        jobs.append((q,norm,expected,name))
        data = dict(bytes=sum(map(len,frames)), count=[len(o["bindings"]) for o in expected],
                    coverage=[o["coverage"] for o in expected], cli=[], convert=[], sql_build=[], sql_query=[])
        metrics["workloads"][name] = data
        sample(data["cli"], 24, 3, lambda: exchange(p, frames), refs)
        sample(data["convert"], SAMPLE, WARM, lambda: normalize(q,LAST), norm)
        for i in range(WARM+SAMPLE):
            start = time.perf_counter_ns()
            full, mid, end = joined(norm)
            for paths, out in zip(full,expected):
                assert len(paths)>=len(out["bindings"])
                assert (len(paths)>q["limit"]) == (out.get("reason")=="result_limit")
                ids = [str(x) for path in paths[:q["limit"]] for x in path]
                assert unpack(("3 " if len(paths)>q["limit"] else "0 ")+" ".join(ids),q,norm[2]) == out
            if i >= WARM:
                data["sql_build"].append(mid-start)
                data["sql_query"].append(end-mid)
    return jobs


def candidate(lang, jobs, batch, metrics):
    label = lang+str(batch)
    payload = "".join(encode(norm, WARM+SAMPLE if name else 0) for _,norm,_,name in jobs)
    run = subprocess.run(timed(label,[BIN/lang]),input=payload,text=True,capture_output=True,timeout=30,check=True)
    lines = iter(run.stdout.splitlines())
    for q,norm,expected,name in jobs:
        assert [unpack(next(lines),q,norm[2]) for _ in range(2)] == expected, (lang,name)
        if not name:
            continue
        data = dict(scan=[], build=[], lookup=[], total=[])
        for i in range(WARM+SAMPLE):
            times = {}
            for _ in range(2):
                k,*ns = next(lines).split()
                times[k] = list(map(int,ns))
            if i >= WARM:
                data["scan"].append(times["s"][0])
                build, lookup = times["i"]
                data["build"].append(build)
                data["lookup"].append(lookup)
                data["total"].append(build+lookup)
        metrics["workloads"][name].setdefault(lang,[]).append(data)
    assert next(lines,None) is None


def describe(ns):
    return [sorted(ns)[math.ceil(len(ns)*p)-1] for p in (.5,.95)]


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    save = Path(sys.argv[2])
    if save.exists():
        raise FileExistsError(save)
    metrics = {"workloads":{}, "sqlite":sqlite3.sqlite_version}
    with subprocess.Popen(timed("cli",[BIN/"tokigraph"]),stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        jobs = prepare(p, metrics)
        p.stdin.close()
        assert p.wait(timeout=5)==0
    metrics["numeric_pairs"] = len(jobs)
    for batch in range(3):
        for lang in LANGS[batch:]+LANGS[:batch]:
            candidate(lang, jobs, batch, metrics)
    print("pairs",len(jobs),metrics["matrix"])
    for name,work in metrics["workloads"].items():
        print(name,work["count"], work["coverage"], "cli/convert/sql_build/sql_query",
              *(describe(work[k]) for k in ["cli","convert","sql_build","sql_query"]))
        for lang in LANGS:
            print(lang, *(describe([t for sample in work[lang] for t in sample[k]])
                          for k in ("scan","build","lookup","total")))
    metrics["files"] = {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in
                        [*Path(__file__).parent.glob("pair.*"),Path(__file__),Path(__file__).with_name("fixtures.py"),
                         Path("contracts/v1/cases.json"),
                         *Path("Sources/TokiGraph").glob("*.swift"),Path("Sources/TokiGraphCLI/main.swift")]}
    metrics["versions"] = (LOGS/"versions.log").read_text().splitlines()
    metrics["binary_bytes"] = {k:(BIN/k).stat().st_size for k in [*LANGS,"tokigraph"]}
    metrics["resources"] = {f.name:f.read_text().splitlines()[:2] for f in LOGS.glob("*.time")}
    save.mkdir(parents=True,exist_ok=False)
    with (save/"measurements.json").open("x") as f:
        json.dump(metrics,f,indent=1)


if __name__ == "__main__":
    main()
