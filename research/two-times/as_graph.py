"""Replay a public AS topology. Only the connectivity comes from the BGP snapshot."""

from collections import defaultdict
import gzip
from hashlib import sha256
from pathlib import Path
from random import Random

from fixtures import CUT, FIRST, LAST, edge, frame, query

DIGEST = "b5bbd9318d2e3d7fa64be29068f53d5553f0af4729cda4e53203a125f1e414f0"
# Nearest lower rank on the sorted two-hop edge count, then degree and node ID.
RANKS = [1, 10, 20, 30, 40, 50, 60, 65, 70, 80, 95, 100]


def snapshots(path):
    if sha256(Path(path).read_bytes()).hexdigest() != DIGEST:
        raise ValueError("unexpected AS-733 snapshot")
    adj = defaultdict(set)
    rows = loops = 0
    with gzip.open(path, "rt") as stream:
        for row in stream:
            if row.startswith("#"):
                continue
            a, b = map(int, row.split())
            assert b not in adj[a]
            adj[a].add(b)
            adj[b].add(a)
            rows += 1
            loops += a == b
    assert (len(adj), rows, loops) == (6474, 13895, 1323)
    sizes = sorted((len(s) + sum(len(adj[n]) for n in s if n != a), len(s), a) for a, s in adj.items())
    assert sum(n > 1024 for n, _, _ in sizes) == 1704
    for rank in RANKS:
        size, degree, root = sizes[rank * (len(sizes) - 1) // 100]
        links = [(root, b) for b in sorted(adj[root])]
        links.extend((b, c) for b in sorted(adj[root]) if b != root for c in sorted(adj[b]))
        assert len(links) == size
        # Keep all root edges before sampling children. Never claim coverage for a truncated host input.
        rng = Random(20261231 + rank)
        if size > 1024:
            first = min(degree, 1024)
            links = links[:first] + rng.sample(links[degree:], 1024 - first)
        edges = []
        for i, (a, b) in enumerate(links):
            root_edge = a == root
            kind = "thread" if root_edge else "document"
            opts = {}
            if not root_edge:
                if i % 11 == 0:
                    opts["knownFrom"] = CUT
                elif i % 13 == 0:
                    opts["knownTo"] = CUT
                elif i % 17 == 0:
                    opts["validTo"] = FIRST
            edges.append(edge(f"e{i:04}", str(a), str(b), kind, visible=(i % 19 != 7), **opts))
        rng.shuffle(edges)
        yield (
            rank,
            size,
            degree,
            query(edges, startId=str(root), coverage="partial" if size > 1024 else "complete"),
        )


def frames(path):
    for rank, size, degree, q in snapshots(path):
        for known in (FIRST, LAST):
            for budget in (8, 1024):
                key = f"p{rank}-{known[14:16]}-{budget}"
                request = dict(q, knownAt=known, maxEdges=budget)
                yield key, size, degree, request, frame(request, known, key).removesuffix(b"\n")
