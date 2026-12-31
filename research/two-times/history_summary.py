"""Summarize E11 only after all three engines and all trials have agreed."""
from collections import Counter
import json
from pathlib import Path
import sys

from as_compare import summary

PHASES = "wall decode input encode exchange core verify plan_and_collect".split()


def summarize(report):
    trials = report["trials"]
    assert len(trials) == 18
    cost = {}
    quality = {}
    for mode in ("single", "pages"):
        subset = [trial for trial in trials if trial["mode"] == mode]
        counts = subset[0]["results"]
        for prefix in ("as-", "bpi-", "bpi-d7-", "bpi-d30-", "bpi-d60-", "bpi-final-", ""):
            totals = Counter()
            for key, row in counts.items():
                if key.startswith(prefix):
                    totals.update(row)
            quality[mode + "/" + (prefix.rstrip("-") or "all")] = {
                k: v for k, v in totals.items() if k not in PHASES + ["port"]
            }
        for engine in ("swift", "networkx", "sqlite"):
            group = [trial for trial in subset if trial["engine"] == engine]
            assert len(group) == 3
            rows = [r for trial in group for r in trial["results"].values()]
            done = sum(r["complete"] for r in rows)
            cpu = sum(t["driver_s"] + t["gate"]["cpu_s"] + t["worker"]["cpu_s"] for t in group)
            total_ns = sum(r["wall"] for r in rows)
            measured = {p: [round(x/1e6, 4) for x in summary([r[p] for r in rows])] for p in PHASES}
            bpi = [v for t in group for k, v in t["results"].items() if k.startswith("bpi-")]
            confirmed = sum(r["confirmed"] for r in bpi)
            cost[f"{mode}/{engine}"] = dict(
                ms_p50_p95=measured, max_ms=max(r["wall"] for r in rows)/1e6,
                wall_ms_per_complete=total_ns/done/1e6, cpu_ms_per_complete=cpu*1000/done,
                gate_worker_mib=[max(t[proc]["rss_bytes"] for t in group)/2**20
                                 for proc in ("gate", "worker")],
                bytes_per_complete=sum(r["wire_bytes"] for r in rows)/done,
                bpi_ms_per_confirmed=sum(r["wall"] for r in bpi)/confirmed/1e6 if confirmed else None,
                bpi_confirmed=confirmed//3,
            )
    return dict(quality=quality, cost=cost, history=report["history"], snapshots=report["snapshots"],
                faults=report["faults"], load_1m=[f(x[0] for x in report["load"]) for f in (min, max)])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    directory = Path(sys.argv[1])
    results = summarize(json.loads((directory/"replay.json").read_text()))
    with (directory/"summary.json").open("x") as dest:
        json.dump(results, dest, indent=2)
    for key, totals in results["quality"].items():
        print(key, totals)
    for key, row in results["cost"].items():
        print(key, row)
    print("1m load", results["load_1m"])
