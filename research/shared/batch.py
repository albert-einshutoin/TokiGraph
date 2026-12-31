"""Batched numeric supplement. Input generation and reference are shared with run.py."""
import json
import hashlib
from pathlib import Path
import subprocess
import sys
from run import J, D, c, graphs


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    save = Path(sys.argv[2])
    data = json.loads((save/"measurements.json").read_text())
    jobs, payload = [], ""
    with subprocess.Popen([J/"tokigraph"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        for name, q in graphs():
            _, replies = c.reference(p, q, c.LAST, name)
            norm = c.normalize(q, c.LAST)
            batch = data["workloads"][name]["batch"]
            jobs.append((name, q, norm, batch, [r["output"] for r in replies]))
            payload += c.encode(norm, batch)
        p.stdin.close()
        assert p.wait(5) == 0
    files = [*D.glob("batch.*"), D.parent/"two-times"/"pair.rs", D.parent/"two-times"/"pair.cpp"]
    out = dict(files={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in files})
    for lang in ("batch-rust", "batch-cpp"):
        result = subprocess.run(c.timed(lang,[J/lang]), input=payload, text=True, check=True,
                                stdout=subprocess.PIPE, timeout=30)
        lines = iter(result.stdout.splitlines())
        out[lang] = {}
        for name, q, norm, batch, expected in jobs:
            assert [c.unpack(next(lines), q, norm[2]) for _ in range(2)] == expected
            samples = {"scan":[], "shared":[], "separate":[]}
            for _ in range(90):
                mode, ns = map(int, next(lines).split())
                samples[list(samples)[mode]].append(ns/batch)
            assert all(len(xs)==30 for xs in samples.values())
            out[lang][name] = dict(batch=batch, **samples)
            print(lang, name, *(c.describe(v) for v in samples.values()))
        assert next(lines, None) is None
    with (save/"batch.json").open("x") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
