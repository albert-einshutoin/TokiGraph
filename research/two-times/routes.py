"""Compare bounded Swift witnesses against NetworkX with the same directed edge order."""
import itertools
import json
import subprocess
import sys

import networkx as nx
from fixtures import FIRST, CUT, edge, query


def active(e, valid, known):
    return (e["visible"] and e["validFrom"] <= valid < e.get("validTo", "Z")
            and e["knownFrom"] <= known < e.get("knownTo", "Z"))


rows = []
for i in range(32):
    e = edge(f"{i:02}", str(i % 8), str((2 * i + i // 8 + 1) % 8),
             visible=i % 7 != 0, knownFrom=CUT if i % 3 == 1 else FIRST)
    if i % 5 == 2:
        e["knownTo"] = CUT
        e["knownFrom"] = FIRST
    if i % 6 == 2:
        e["validTo"] = CUT
    if i % 6 == 3:
        e["validFrom"] = CUT
    rows.append(e)
rows += [edge("p", "0", "1"), edge("q", "0", "1"), edge("loop", "3", "3")]
expected, paths, unreachable = [], 0, 0
for root, reverse, valid, known, depth in itertools.product(
        map(str, range(8)), (False, True), (FIRST, CUT), (FIRST, CUT), range(1, 5)):
    graph = nx.MultiDiGraph()
    graph.add_nodes_from(map(str, range(8)))
    for e in sorted(rows, key=lambda item: item["id"]):
        if active(e, valid, known):
            a, b = e["source"], e["target"]
            if reverse:
                a, b = b, a
            graph.add_edge(a, b, key=e["id"], ref=e["evidenceRef"])
    witnesses = []
    shortest = nx.single_source_shortest_path(graph, root, cutoff=depth)
    for node, path in shortest.items():
        if node == root:
            continue
        steps = [graph[u][v] for u, v in itertools.pairwise(path)]
        witnesses.append([path, [min(pair) for pair in steps],
                          [pair[min(pair)]["ref"] for pair in steps]])
    expected.append(witnesses)
    paths += len(witnesses)
    unreachable += 7 - len(witnesses)

for edges in (rows, rows[::-1], [e for e in rows if e["visible"]]):
    data = json.dumps(query(edges, startId="0", validAt=FIRST, knownAt=CUT)).encode()
    actual = json.loads(subprocess.check_output([sys.argv[1]], input=data, timeout=30))
    if actual != expected:
        raise ValueError("bounded path mismatch")
print(json.dumps(dict(networkx=nx.__version__, queries=len(expected), permutations=3,
                      paths=paths, absent_within_depth=unreachable)))
