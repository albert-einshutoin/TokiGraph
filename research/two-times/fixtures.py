"""Deterministic graph/query/v1 frames shared by local checks and offline comparisons."""

import itertools
import json
from pathlib import Path

FIRST, LAST = "2026-12-23T06:00:00Z", "2026-12-23T06:05:00Z"
EARLY, CUT = "2026-12-23T05:58:00Z", "2026-12-23T06:04:00Z"
CASES = json.loads(Path("contracts/v1/cases.json").read_text())


def edge(i, s, d, kind="document", **opts):
    return dict(
        id=i,
        source=s,
        target=d,
        relation=kind,
        evidenceRef="ref-" + i,
        validFrom=EARLY,
        visible=opts.pop("visible", True),
        knownFrom=opts.pop("knownFrom", FIRST),
        **opts,
    )


def query(edges, **opts):
    return dict(
        CASES[0]["input"],
        **dict(
            {"startId": "R", "knownAt": FIRST, "maxEdges": 1024, "limit": 64, "edges": edges[::-1]}, **opts
        ),
    )


def matrix():
    # LIFO threads, parallel proofs, wrong type, half-open intervals, cycles and late arrivals.
    base = [
        edge("a", "R", "A", "thread"),
        edge("b", "R", "B", "thread"),
        edge("c", "R", "A", "thread"),
        edge("d", "R", "W"),
        edge("e", "R", "V", "thread", validTo=FIRST),
        edge("f", "A", "R"),
        edge("g", "A", "A"),
        edge("h", "A", "D", knownTo=CUT),
        edge("i", "A", "D", knownFrom=CUT),
        edge("j", "B", "D"),
        edge("k", "B", "K"),
    ]
    hidden = [edge("0", "R", "H", "thread", visible=False), edge("1", "A", "H", visible=False)]
    for depth, visits, limit, cov in itertools.product(
        [1, 2], [1, 5, 6, 9, 12, 32], [1, 2, 8], ["complete", "partial", "unknown"]
    ):
        for extra in ([], hidden):
            yield query(base + extra, maxDepth=depth, maxEdges=visits, limit=limit, coverage=cov)


def graphs():
    for name, n, width, degree in [
        ("tiny", 8, 1, 2),
        ("sparse", 256, 1, 8),
        ("hub", 256, 1, 255),
        ("wide", 256, 32, 7),
        ("sparse-max", 1024, 1, 8),
        ("wide-max", 1024, 64, 15),
    ]:
        edges = []
        for i in range(width):
            node = "T" + str(i)
            edges.append(edge(f"t{i:03}", "R", node, "thread"))
            for j in range(degree):
                # All are visible. Only two per thread can match, one of them after the cut.
                opts = {"knownFrom": CUT} if j == 1 else ({"validTo": FIRST} if j else {})
                edges.append(edge(f"d{i:03}.{j:03}", node, "D" + str(j), **opts))
        edges.extend(edge(f"x{k}", f"U{k}", "D") for k in range(n - len(edges)))
        assert len(edges) == n
        yield name, query(edges)


def frame(q, at, name):
    req = {
        "schema": "graph/query/v1",
        "requestId": name,
        "workId": "w",
        "scopeRef": "s",
        "revision": "r",
        "input": dict(q, knownAt=at),
    }
    return (json.dumps(req, separators=(",", ":")) + "\n").encode()


def normalize(q, end):
    # Fixtures already have valid wire types and UTC strings. Check all intervals before visibility.
    ordered = sorted(q["edges"], key=lambda e: e["id"])
    if len(ordered) > 1024:
        raise ValueError("limit")
    if len({e["id"] for e in ordered}) != len(ordered):
        raise ValueError("invalid")
    for e in ordered:
        if any(e[k + "From"] >= e.get(k + "To", "~") for k in ("valid", "known")):
            raise ValueError("invalid")
    visible = [e for e in ordered if e["visible"]]
    times = {q["validAt"], q["knownAt"], end, "~"}
    for e in visible:
        times.update(e[k] for k in ("validFrom", "validTo", "knownFrom", "knownTo") if k in e)
    rank = {t: i for i, t in enumerate(sorted(times))}
    nodes = {q["startId"]: 0}
    rows = []
    for e in visible:
        rows.append(
            (
                nodes.setdefault(e["source"], len(nodes)),
                nodes.setdefault(e["target"], len(nodes)),
                int(e["relation"] == "document"),
                rank[e["validFrom"]],
                rank[e.get("validTo", "~")],
                rank[e["knownFrom"]],
                rank[e.get("knownTo", "~")],
            )
        )
    head = (
        len(rows),
        len(nodes),
        rank[q["validAt"]],
        rank[q["knownAt"]],
        rank[end],
        q["maxDepth"],
        q["maxEdges"],
        q["limit"],
        {"complete": 0, "partial": 4, "unknown": 5}[q["coverage"]],
    )
    return head, rows, visible


def unpack(line, q, edges):
    code, *ids = map(int, line.split())
    coverage, reason = [
        ("complete", ""),
        ("partial", "depth"),
        ("partial", "edge_limit"),
        ("partial", "result_limit"),
        ("partial", "source_incomplete"),
        ("unknown", "source_incomplete"),
    ][code]
    assert len(ids) % 2 == 0 and all(0 <= i < len(edges) for i in ids)
    out = {"coverage": coverage, "sourceRevision": q["sourceRevision"], "bindings": []}
    if reason:
        out["reason"] = reason
    for i in range(0, len(ids), 2):
        a, b = edges[ids[i]], edges[ids[i + 1]]
        out["bindings"].append(
            {
                "targetId": b["target"],
                "edgeIds": [a["id"], b["id"]],
                "evidenceRefs": [a["evidenceRef"], b["evidenceRef"]],
            }
        )
    return out
