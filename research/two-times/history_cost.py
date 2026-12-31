"""Compare equal-quality policies on the same BPI population, including every v1 call."""
from collections import Counter
import json
import os
from pathlib import Path
import sys

from history_replay import ENGINES, REPEATS, prepare, replay, workflows, summary


def main(folder, output):
    groups, separate = [], []
    for key, q, truth in workflows(folder/"bpi.xes.gz", {}):
        group = prepare(key, q, truth)
        groups.append(group)
        stitched = []
        for thread in sorted(truth, reverse=True):
            edges = [e for e in q["edges"] if thread in (e["source"], e["target"])]
            part = prepare(key+"-"+thread, dict(q, edges=edges), {thread: truth[thread]})
            assert part[-1]
            stitched.extend(part[3])
            separate.append(part)
        assert stitched == group[3]
    assert len(separate) == 1445 and len(groups) == 47
    results = {}
    for r in range(REPEATS):
        for i, engine in enumerate(ENGINES[r:] + ENGINES[:r]):
            policies = [("single", separate), ("pages", groups)]
            for mode, items in policies[::-1] if (r+i) % 2 else policies:
                load = os.getloadavg()[0]
                trial = replay(folder, engine, mode, items, f"cost-{r}-{engine}-{mode}")
                batches = {}
                for key, row in trial.pop("results").items():
                    batch = key.split("-T")[0]
                    assert row["complete"] and not row["omitted"]
                    batches.setdefault(batch, Counter()).update(row)
                assert len(batches) == 47 and all(
                    b["calls"] <= 256 and b["visits"] <= 32768 and b["wall"] <= 30_000_000_000
                    for b in batches.values())
                totals = sum(batches.values(), Counter())
                assert totals["confirmed"] == 1232 and totals["cases"] == 1445
                cpu = trial["driver_s"] + trial["gate"]["cpu_s"] + trial["worker"]["cpu_s"]
                record = dict(load=load, calls=totals["calls"], visits=totals["visits"],
                              wire_bytes=totals["wire_bytes"], cases=totals["cases"],
                              confirmed=totals["confirmed"], wall_ns=totals["wall"], cpu_s=cpu,
                              batch_ns=[v["wall"] for v in batches.values()],
                              gate=trial["gate"], worker=trial["worker"])
                results.setdefault(engine+"/"+mode, []).append(record)
                print(r, engine, mode, totals["calls"], totals["wall"], flush=True)
    for key, runs in results.items():
        n = sum(row["confirmed"] for row in runs)
        wall = sum(row["wall_ns"] for row in runs)/n/1e6
        cpu = sum(row["cpu_s"] for row in runs)*1000/n
        print(key, "ms/record", round(wall, 4), round(cpu, 4), "batch p50/p95 ns",
              summary([t for row in runs for t in row["batch_ns"]]),
              runs[0]["wire_bytes"], runs[0]["visits"])
    with output.open("x") as dest:
        json.dump(results, dest, indent=2)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
