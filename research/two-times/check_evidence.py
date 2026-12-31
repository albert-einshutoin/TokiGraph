"""E8: check the release CLI and separately enumerate a hypothetical event model."""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from itertools import permutations, product
from pathlib import Path

from fixtures import CUT, EARLY, FIRST, LAST, edge, frame, query

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from script.cli_io import cli_session, decode_reply


def check_cli(exchange):
    stats, checks = {}, 0

    def ask(edges, error=None, **opts):
        nonlocal checks
        q = query(edges[::-1], **opts)  # query() reverses the supplied list
        raw = frame(q, q["knownAt"], "same").removesuffix(b"\n")
        r = decode_reply(exchange(raw))
        checks += 1
        assert {k: r[k] for k in ("requestId", "schema", "workId", "scopeRef", "expectedRevision")} == {
            "requestId": "same",
            "schema": "graph/query/v1",
            "workId": "w",
            "scopeRef": "s",
            "expectedRevision": "r",
        }
        if error:
            assert r["error"] == {"code": error, "reason": error} and "output" not in r and len(r) == 6
            return
        assert set(r) == {"requestId", "schema", "workId", "scopeRef", "expectedRevision", "output"}
        return r["output"]

    def expected(pairs, stop=None, coverage="complete"):
        o = {
            "sourceRevision": "s1",
            "coverage": coverage,
            "bindings": [
                {"targetId": "D", "edgeIds": list(pair), "evidenceRefs": ["ref-" + i for i in pair]}
                for pair in pairs
            ],
        }
        if coverage != "complete":
            o["reason"] = "source_incomplete"
        elif stop:
            o.update(coverage="partial", reason=stop)
        return o

    a, b = edge("a", "R", "A", "thread"), edge("b", "R", "B", "thread")
    c, d = edge("c", "A", "D"), edge("d", "B", "D")
    late = dict(c, knownFrom=CUT)
    assert ask([a, late]) == ask([a]) == expected([])
    assert ask([a, late], knownAt=CUT) == ask([a, late], knownAt=LAST) == expected(["ac"])
    x, y = dict(c, id="x", evidenceRef="ref-x"), dict(c, id="y", evidenceRef="ref-y")
    assert ask([a, dict(x, knownFrom=CUT), y]) == expected(["ay"])
    assert ask([a, dict(x, knownFrom=CUT), y], knownAt=LAST) == expected(["ax", "ay"])
    assert ask([a, dict(x, knownTo=CUT), dict(y, knownFrom=CUT)], knownAt=CUT) == expected(["ay"])
    assert ask([a, dict(x, validTo=FIRST), dict(y, validFrom=FIRST)]) == expected(["ay"])

    # The same observation is compatible with three external dependency histories.
    scores = {k: Counter() for k in ("valid", "known", "lex")}
    for vx, vy, kx, ky in product([EARLY, FIRST, CUT], repeat=4):
        xy = [dict(x, validFrom=vx, knownFrom=kx), dict(y, validFrom=vy, knownFrom=ky)]
        for seq in (xy, xy[::-1]):
            assert ask([a] + seq, validAt=LAST, knownAt=LAST) == expected(["ax", "ay"])
        for key, u, v in [("valid", vx, vy), ("known", kx, ky), ("lex", (vx, kx), (vy, ky))]:
            for relation in (-1, 1, 0):  # x before y, y before x, incomparable
                guess = (u > v) - (u < v)
                label = (
                    ("independent_tie" if guess == 0 else "false_order")
                    if relation == 0
                    else ("tie" if guess == 0 else "correct" if guess == relation else "reversed")
                )
                scores[key][label] += 1
    stats["clocks"] = scores
    loss, survivors = 0, set()
    for seq in permutations([a, x, y]):
        assert ask(list(seq)) == expected(["ax", "ay"])
        assert ask(list(seq), limit=1) == expected(["ax"], "result_limit")
        kept = [e for e in seq if e["source"] == "A"][-1]
        mutant = ask([a, kept])
        assert mutant == expected(["a" + kept["id"]])
        survivors.add(kept["id"])
        loss += len(mutant["bindings"]) < 2
    stats["simultaneous"] = {"loss_after_last_arrival_only": loss, "survivors": sorted(survivors)}

    # Fault injection on this fixture only. An invisible edge spends a visit.
    def charged_late(extra, budget, cap, cov):
        stream = ([] if hidden[0] not in extra else [None]) + [None, None]
        for h, pair in ((hidden[1], "bd"), (hidden[2], "ac")):
            if h in extra:
                stream.append(None)
            stream.append(pair)
        kept = []
        for i, path in enumerate(stream):
            if i == budget:
                return expected(kept, "edge_limit", cov)
            if path:
                if len(kept) == cap:
                    return expected(kept, "result_limit", cov)
                kept.append(path)
        return expected(kept, None, cov)

    # The orphan is visible and unreachable. Adding an invisible parent must not activate it.
    orphan = edge("z", "H", "ORPHAN")
    hidden = [
        edge("0", "R", "H", "thread", visible=False),
        edge("1", "B", "SECRET", visible=False),
        edge("2", "A", "SECRET", visible=False),
    ]
    cases, matched, labels, faults = 0, 0, Counter(), Counter()
    for budget, cap, cov in product([1, 2, 3, 4], [1, 2], ["complete", "partial", "unknown"]):
        paths = [] if budget < 3 else ["bd"] if budget < 4 or cap == 1 else ["bd", "ac"]
        stop = "edge_limit" if budget < 4 else "result_limit" if cap == 1 else None
        goal = expected(paths, stop, cov)
        for seq in permutations([a, b, c, d]):
            base = list(seq) + [orphan]
            params = {"maxEdges": budget, "limit": cap, "coverage": cov}
            ref = ask(base, **params)
            assert ref == goal
            cases += 1
            for extra in (hidden[:1], hidden[1:], hidden):
                assert ask(extra + base, **params) == ref
                matched += 1
                wrong = charged_late(extra, budget, cap, cov)
                faults["different"] += wrong != ref
                faults["lost_path"] += wrong["bindings"] != ref["bindings"]
        # One label per setting, not per permutation. The claim concerns path bd only.
        labels[
            "P"
            if expected(["bd"])["bindings"][0] in ref["bindings"]
            else "F"
            if ref["coverage"] == "complete"
            else "U"
        ] += 1
    missing = ask([a, b, c, dict(d, visible=False)])
    assert missing == expected(["ac"])
    labels["F"] += 1
    stats.update(budget_settings=24, base=cases, hidden_pairs=matched, evidence=labels, late_filter=faults)
    assert ask([dict(a, visible=False), c]) == expected([])
    assert ask([dict(a, visible=False), dict(b, target="A"), c]) == expected(["bc"])
    assert ask([a, b, c, d], maxDepth=1) == ask(hidden + [a, b, c, d], maxDepth=1) == expected([], "depth")
    assert ask([a, b, c, d], maxEdges=2) != ask([a, b, c, d], maxEdges=3)
    assert ask(hidden + [a, c], coverage="unknown") != ask([a, c])
    assert ask(hidden + [a, c], sourceRevision="s2") != ask([a, c])
    # No metadata taint tracking. An authorized field can itself carry a hidden label.
    badref = ask([hidden[0], a, dict(c, evidenceRef="ref-0")])
    assert badref["bindings"][0]["evidenceRefs"] == ["ref-a", "ref-0"]
    ask([a, c, dict(a, visible=False)], "invalid")
    ask([a, c, dict(hidden[0], knownTo=FIRST)], "invalid")
    ask([a, c] + [dict(hidden[0], id=f"h{i}") for i in range(1023)], "limit")
    ask([a, dict(c, parentEventId="p")], "invalid")
    stats.update(cli_requests=checks, negative_inputs=4, visible_ref_echo=1)
    assert (checks, cases, matched) == (2508, 576, 1728)
    assert labels == {"P": 12, "F": 1, "U": 12}
    assert faults == {"different": 768, "lost_path": 720}
    assert loss == 6 and survivors == {"x", "y"}
    assert (
        scores["valid"]
        == scores["known"]
        == {"independent_tie": 27, "false_order": 54, "tie": 54, "correct": 54, "reversed": 54}
    )
    assert scores["lex"] == {
        "independent_tie": 9,
        "false_order": 72,
        "tie": 18,
        "correct": 72,
        "reversed": 72,
    }
    return stats


def check_model():
    # Synthetic causal graph outside v1. Require a fully visible witness path.
    arcs = ["PH", "PK", "HK", "HC", "KC"]

    def reaches(edges):
        seen = {"P"}
        for u, v in arcs:  # topological order of these five arcs
            if u in seen and u + v in edges:
                seen.add(v)
        return "C" in seen

    groups = defaultdict(set)
    bad, worlds, direct, proven = 0, 0, 0, 0
    for state in product([0, 1, 2], repeat=5):  # absent, hidden, visible edge
        full = {e for e, s in zip(arcs, state) if s}
        for nodes in ("PC", "PHC", "PKC", "PHKC"):
            shown = frozenset(e for e, s in zip(arcs, state) if s == 2 and all(t in nodes for t in e))
            witness = any(path <= shown for path in ({"PH", "HC"}, {"PK", "KC"}, {"PH", "HK", "KC"}))
            assert reaches(shown) == witness
            proven += witness
            assert not reaches(shown) or reaches(full)
            bad += reaches(full) and not reaches(shown)
            direct += any(v == "C" and u + v not in shown for u, v in full)
            groups[nodes, shown].add(reaches(full))
            worlds += 1
    counts = {
        "worlds": worlds,
        "visible_paths": proven,
        "unsupported_reach": bad,
        "raw_parent_disclosure": direct,
        "projections": len(groups),
        "distinguishable": sum(len(v) > 1 for v in groups.values()),
    }
    assert counts == {
        "worlds": 972,
        "visible_paths": 109,
        "unsupported_reach": 595,
        "raw_parent_disclosure": 729,
        "projections": 41,
        "distinguishable": 24,
    }
    return counts


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with cli_session(sys.argv[1], total_timeout=60) as exchange:
        stats = check_cli(exchange)
    stats["model"] = check_model()
    print(json.dumps(stats))
    if len(sys.argv) == 3:
        files = [
            *Path("Sources/TokiGraph").glob("*.swift"),
            Path("Sources/TokiGraphCLI/main.swift"),
            Path("contracts/v1/schema.json"),
            Path("contracts/v1/cases.json"),
            Path(__file__),
            Path(__file__).with_name("fixtures.py"),
        ]
        stats["files"] = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
        with Path(sys.argv[2]).open("x") as out:
            json.dump(stats, out, indent=2)
