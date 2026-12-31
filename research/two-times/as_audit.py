"""Independent budget check over unbounded NetworkX paths and the actual release CLI."""

from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median
import sys

from as_graph import frames
from compare_oss import all_paths

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from script.cli_io import cli_session, decode_reply


def expected(q):
    # Every root in this topology has both intervals open at both observations.
    children = defaultdict(list)
    for edge in sorted(q["edges"], key=lambda e: e["id"]):
        if edge["visible"]:
            children[edge["source"]].append(edge)
    roots = children[q["startId"]]
    count = len(roots)
    ordinal = {}
    for parent in reversed(roots):
        assert parent["relation"] == "thread" and parent["knownFrom"] <= q["knownAt"]
        if parent["target"] == q["startId"]:
            continue
        for child in children[parent["target"]]:
            count += 1
            ordinal[parent["id"], child["id"]] = count
    paths = all_paths(q)
    positions = [ordinal[tuple(p["edgeIds"])] for p in paths]
    assert positions == sorted(set(positions))
    cap, budget = q["limit"], q["maxEdges"]
    stop = None
    if len(paths) > cap and positions[cap] <= budget:
        count, stop = positions[cap], "result_limit"
    elif count > budget:
        count, stop = budget, "edge_limit"
    kept = paths[: min(cap, sum(i <= budget for i in positions))]
    out = dict(bindings=kept, sourceRevision=q["sourceRevision"], coverage=q["coverage"])
    if q["coverage"] != "complete":
        out["reason"] = "source_incomplete"
    elif stop:
        out.update(coverage="partial", reason=stop)
    return out, count, len(paths) - len(kept), stop


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    cli, graph, measurements, output = sys.argv[1:]
    cases = json.loads(Path(measurements).read_text())["cases"]
    omitted = Counter()
    with cli_session(cli) as ask:
        for key, _, _, q, raw in frames(graph):
            out, visits, missing, stop = expected(q)
            actual = decode_reply(ask(raw))
            assert actual == dict(
                schema="graph/query/v1",
                requestId=key,
                workId="w",
                scopeRef="s",
                expectedRevision="r",
                output=out,
            ), key
            assert (visits, missing) == (
                cases[key]["visits"],
                cases[key]["available"] - cases[key]["returned"],
            )
            if missing:
                assert stop
                omitted[stop] += missing
    ratios = {}
    for label, column in [("kernel", 0), ("port", 1), ("local", None)]:
        pairs = []
        for c in cases.values():

            def cost(engine):
                if column is None:
                    return median(c["local"][engine])
                return median(x[column] for x in c["ns"][engine])

            pairs.append(cost("after") / cost("before"))
        ratios[label] = dict(faster=sum(r < 1 for r in pairs), median_ratio=median(pairs))
    result = dict(checked=len(cases), omitted=omitted, paired=ratios)
    print(result)
    with Path(output).open("x") as out:
        json.dump(result, out, indent=2)
