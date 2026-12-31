"""Run from TokiGraph's root through verify-tmp. Only generated requests enter the probes."""
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "two-times"))
import compare as c

D = Path("research/shared")
J = c.BIN


def model(head, rows, k):
    # Materialize the ordered attempted visits independently of either runtime.
    _, _, v, _, _, depth, fuel, cap, _ = head

    def active(row, kind):
        s, d, relation, vf, vt, kf, kt = row
        return relation == kind and d not in (0, s) and vf <= v < vt and kf <= k < kt

    roots = [(i, r) for i, r in enumerate(rows) if r[0] == 0]
    events = ["depth" if depth == 1 and active(r, 0) else None for _, r in roots]
    if depth == 2:
        for a, r in reversed(roots):
            if active(r, 0):
                events.extend((a, b) if active(e, 1) else None
                              for b, e in enumerate(rows) if e[0] == r[1])
    ids = []
    for e in events:
        if fuel == 0:
            return [2, 0, *ids]
        fuel -= 1
        if e == "depth":
            return [1, fuel, *ids]
        if e:
            if len(ids) == 2 * cap:
                return [3, fuel, *ids]
            ids.extend(e)
    return [0, fuel, *ids]


def graphs():
    yield from c.graphs()
    wide = dict(c.graphs())["wide-max"]
    yield "early", dict(wide, maxEdges=4)
    yield "hidden", dict(wide, edges=[dict(e, visible=i % 2 == 0 or e["source"] == "R")
                                      for i, e in enumerate(wide["edges"])])
    # All root edges reach the same group, with different evidence.
    yield "parallel", dict(wide, edges=[dict(e, target="T0") if e["source"] == "R" else e
                                        for e in wide["edges"]])


def fixtures():
    for case in c.CASES:
        q = case["input"]
        yield q, q["knownAt"], None, case
    for q in c.matrix():
        yield q, c.LAST, None, {}
    a = c.edge("a", "R", "A", "thread")
    b = c.edge("b", "A", "B")
    bad = [c.query([a, b], maxEdges=0), c.query([a], limit=65), c.query([a], maxDepth=3),
           c.query([c.edge(str(i), "R", "D") for i in range(1025)])]
    for q in bad:
        yield q, c.LAST, None, {"error": "limit" if len(q["edges"]) > 1024 else "invalid"}
    for q in [c.query([]), c.query([a, b], maxEdges=2, limit=1),
              c.query([a, b, c.edge("c", "A", "A")], maxEdges=2, limit=1),
              c.query([a, b, c.edge("c", "A", "B")], maxEdges=3, limit=1),
              c.query([dict(a, knownTo=c.LAST), b]),
              c.query([dict(a, knownFrom=c.LAST), b], maxEdges=1),
              c.query([dict(a, visible=False), b], maxEdges=1),
              c.query([a, b] + [c.edge(str(i), "R", "A", "thread") for i in range(1022)]),
              c.query([c.edge(str(i), "R", "A", "thread") for i in range(1024)])]:
        yield q, c.LAST, None, {}
    rng = random.Random(1707)
    for i in range(192):
        edges = []
        for j in range(rng.randrange(1, 50)):
            src, dst = rng.choices("RABCD", k=2)
            period = rng.choice([{}, {"knownFrom":c.CUT}, {"knownTo":c.CUT}, {"validTo":c.FIRST}])
            edges.append(c.edge(str(j), src, dst, rng.choice(["thread", "document"]),
                                visible=rng.random() > 0.25, **period))
        rng.shuffle(edges)
        q = c.query(edges, maxEdges=rng.randrange(1, 32), limit=rng.randrange(1, 5),
                    maxDepth=rng.choice([1,2,2]), coverage=rng.choice(["complete","partial","unknown"]))
        if i % 2:
            q["knownAt"] = c.LAST
        yield q, c.FIRST if i % 2 else c.LAST, None, {}
    for name, q in graphs():
        yield q, c.LAST, name, {}


def prepare(p, results):
    jobs, numeric, wire = [], [], []
    for i, (q, end, name, case) in enumerate(fixtures()):
        frames, refs = c.reference(p, q, end, "q" + str(i))
        tag = case.get("error", "23" if name else "0")
        wire.append(tag + "\n" + b"".join(frames).decode())
        if "error" in case:
            assert all(r["error"]["code"] == tag for r in refs)
            results["invalid"].append(tag)
            continue
        outputs = [r["output"] for r in refs]
        if "output" in case:
            assert outputs == [case["output"]] * 2
        norm = c.normalize(q, end)
        head, rows, visible = norm
        expected = [model(head, rows, k) for k in head[3:5]]
        for (reason, fuel, *ids), out in zip(expected, outputs):
            assert 0 <= fuel <= head[6]
            assert c.unpack(" ".join(map(str, [head[-1] or reason, *ids])), q, visible) == out
            results["reasons"][reason] += 1
            results["masked"] += int(head[-1] != 0 and reason != 0)
        numeric.append(dict(head=head, rows=rows, expected=expected, name=name))
        jobs.append((q, norm, outputs, name))
        if name:
            samples = []
            c.sample(samples, 32, 5, lambda: c.normalize(q, end), norm)
            results["workloads"][name] = dict(convert=samples, bytes=sum(map(len, frames)),
                                               edges=head[0], bindings=[len(r["bindings"]) for r in outputs])
    results["pairs"] = len(jobs)
    return jobs, numeric, "".join(wire)


def swift(payload, results):
    lines = subprocess.run(c.timed("share", [J/"share"]), text=True, input=payload,
                           check=True, stdout=subprocess.PIPE, timeout=120).stdout.splitlines()
    valid, invalid = 0, []
    samples = {}
    names = iter(results["workloads"])
    for line in lines:
        tag, *values = line.split()
        if tag == "guard":
            results["guard"] = int(values[0])
        elif tag == "reject":
            invalid.append(values[0])
        elif tag == "ok":
            valid += 1
            if samples:
                data = results["workloads"][next(names)]
                assert set(samples) == {"one","two","bounded_one","bounded_two","api","exchange"}
                assert all(len(v)==20 for v in samples.values())
                data.update(swift=samples)
                samples = {}
        else:
            ns, = values
            samples.setdefault(tag, []).append(int(ns))
    assert next(names, None) is None and valid == results["pairs"]
    assert invalid == results["invalid"] and results["guard"] == 20


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    save = Path(sys.argv[2])
    if save.exists():
        raise FileExistsError(save)
    results = dict(workloads={}, invalid=[], reasons=[0]*4, masked=0)
    with subprocess.Popen(c.timed("reference", [J/"tokigraph"]), stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as p:
        jobs, numeric, wire = prepare(p, results)
        p.stdin.close()
        assert p.wait(timeout=5) == 0
    print("pairs", results["pairs"], "reasons", results["reasons"], "masked", results["masked"], flush=True)
    for language in ("swift-numeric", "rust", "cpp"):
        c.candidate(language, jobs, 0, results)
    for i in range(3):
        cmd = c.timed("node"+str(i), ["node", "--v8-pool-size=1", D/"measure.mjs", J])
        data = json.loads(subprocess.run(cmd, input=json.dumps(numeric), text=True,
                          stdout=subprocess.PIPE, timeout=90, check=True).stdout)
        results.setdefault("init_ns", []).append(data["init_ns"])
        results.setdefault("isolation", []).append(data["isolation"])
        assert list(results["workloads"]) == [job["name"] for job in data["jobs"]]
        for sample in data["jobs"]:
            work = results["workloads"][sample.pop("name")]
            work["batch"] = sample.pop("batch")
            for lang, details in sample.items():
                assert len(details["walk"]) == len(details["load"]) == 32
                work.setdefault(lang, []).append(details)
    swift(wire, results)
    print("guards", results["guard"], "rejections", results["invalid"])
    for name, data in results["workloads"].items():
        print(name, "median/p95 ns")
        for lang in ("moon", "bend", "swift-numeric", "rust", "cpp", "swift"):
            blocks = [data[lang]] if lang == "swift" else data[lang]
            print(lang, {k:c.describe([x for b in blocks for x in b[k]]) for k in blocks[0]})
    results["versions"] = (c.LOGS/"versions.log").read_text().splitlines()
    results["proof"] = (c.LOGS/"lean.log").read_text().splitlines()
    results["negative"] = (c.LOGS/"negative.log").read_text().splitlines()
    results["bend_verdict"] = (c.LOGS/"bend-verdict.log").read_text().strip()
    results["resources"] = {p.name:p.read_text().splitlines()[:2] for p in c.LOGS.glob("*.time")}
    files = [*D.glob("*"), *Path("Sources/TokiGraph").glob("*.swift"), Path("Sources/TokiGraphCLI/main.swift"),
             Path("contracts/v1/cases.json"), Path("contracts/v1/schema.json"),
             *(D.parent/"two-times"/f for f in ("compare.py", "fixtures.py", "pair.cpp", "pair.rs", "pair.swift"))]
    results["files"] = {str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in files if f.is_file()}
    results["sizes"] = {f:(J/f).stat().st_size for f in ("pair.wasm","pair.mjs","swift-numeric","rust","cpp","share","tokigraph")}
    save.mkdir(parents=True, exist_ok=False)
    with (save/"measurements.json").open("x") as handle:
        json.dump(results, handle, indent=1)


if __name__ == "__main__":
    main()
