"""E11. Keep only relative times, activity classes and anonymous aggregates."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import gzip
from hashlib import file_digest
from math import ceil
import tarfile
import xml.etree.ElementTree as ET

from fixtures import CUT, FIRST, LAST, edge, query

AS = "2afc026fef6fe7c55a330660847744c07414ac5763cec26a2230586862123cde"
BPI = "0429a18ed3d9dec715ee2e76c36114edfdec059f5bb765aa29458a267e74feac"
END = {"A_DECLINED", "A_CANCELLED", "A_ACTIVATED"}
DAY = 86400


def check(path, digest):
    with path.open("rb") as raw:
        if file_digest(raw, "sha256").hexdigest() != digest:
            raise ValueError("unexpected public dataset")


def topologies(path, stats):
    check(path, AS)
    with tarfile.open(path, "r|gz") as archive:
        for idx, item in enumerate(archive):
            if idx not in (0, 180, 366, 550, 732):
                continue
            assert item.isfile() and item.size <= 270000
            adj = defaultdict(set)
            for row in archive.extractfile(item):
                if row.startswith(b"#"):
                    continue
                a, b = map(int, row.split())
                assert b not in adj[a]
                adj[a].add(b)
            # The archive includes both orientations, unlike the standalone E10 file.
            assert all(a in adj[b] for a, neighbors in adj.items() for b in neighbors)
            sizes = sorted((len(s) + sum(len(adj[b]) for b in s if b != a), len(s), a)
                           for a, s in adj.items())
            day = item.name[2:10]
            stats[day] = dict(nodes=len(adj), oversized=sum(v > 1024 for v, _, _ in sizes),
                              largest=sizes[-1][0])
            for rank in (50, 95, 100):
                size, _, root = sizes[rank * (len(adj) - 1) // 100]
                links = [(root, b) for b in sorted(adj[root])]
                links.extend((b, c) for b in sorted(adj[root]) if b != root for c in sorted(adj[b]))
                assert len(links) == size
                rows = []
                for i, (a, b) in enumerate(links):
                    if i % 19 == 7:  # host projection, before any request or partition
                        continue
                    flags = {}
                    if a != root:
                        if i % 11 == 0:
                            flags["knownFrom"] = CUT
                        elif i % 13 == 0:
                            flags["knownTo"] = CUT
                        elif i % 17 == 0:
                            flags["validTo"] = FIRST
                    rows.append(edge(f"e{i:05}", str(a), str(b),
                                     "thread" if a == root else "document", **flags))
                for at in (FIRST, LAST):
                    yield f"as-{day}-{rank}-{at[14:16]}", query(
                        rows[::-1], startId=str(root), knownAt=at, sourceRevision=day
                    ), None


def traces(path):
    check(path, BPI)
    with gzip.open(path, "rb") as stream:
        for _, trace in ET.iterparse(stream, events=["end"]):
            if trace.tag.split("}")[-1] != "trace":
                continue
            changes = []
            latest = None
            count = 0
            for event in trace:
                if event.tag.split("}")[-1] != "event":
                    continue
                attrs = {v.get("key"): v.get("value") for v in event
                         if v.get("key") in ("concept:name", "time:timestamp")}
                at = datetime.fromisoformat(attrs["time:timestamp"])
                assert at.tzinfo
                at = at.astimezone(timezone.utc)
                latest = max(at, latest or at)
                count += 1
                if attrs["concept:name"].startswith("A_"):
                    changes.append((at, attrs["concept:name"]))
            trace.clear()
            assert changes[0][1] == "A_SUBMITTED" and min(changes)[0] == changes[0][0]
            yield changes, latest, count


def workflows(path, stats):
    cases = []
    last = None
    events = 0
    for changes, finish, count in traces(path):
        start = changes[0][0]
        last = max(finish, last or finish)
        events += count
        rows = [(ceil((t - start).total_seconds()), name) for t, name in changes]
        ends = [(t, name) for t, name in rows if name in END]
        assert len(ends) <= 1
        cases.append((start, rows, ends[0] if ends else None))
    assert len(cases) == 13087 and events == 262200
    closed = sorted(end[0] for _, _, end in cases if end)
    stats.update(cases=len(cases), events=events, closed=len(closed), over30=sum(t > 30*DAY for t in closed),
                 duration_seconds=[closed[ceil(q*len(closed))-1] for q in (.5, .95, 1)],
                 span_days=(last - min(start for start, _, _ in cases)).total_seconds()/DAY)
    origin = datetime(2000, 1, 1)

    def stamp(seconds):
        return (origin + timedelta(seconds=seconds)).isoformat() + "Z"

    for days in (7, 30, 60, None):
        horizon = f"d{days}" if days else "final"
        seconds = (days or 365) * DAY
        sample = []
        counts = Counter()
        for i, (start, rows, end) in enumerate(cases):
            if days and (last - start).total_seconds() < seconds:
                continue  # identical follow-up window for each denominator
            outcome = end[1] if end and end[0] <= seconds else None
            counts[outcome or "unresolved"] += 1
            if i % 32 == 0:
                sample.append((rows, outcome))
        stats[horizon] = dict(population=counts, eligible=counts.total(), sampled=len(sample))
        for batch in range(0, len(sample), 32):
            edges, truth = [], {}
            for slot, (rows, outcome) in enumerate(sample[batch:batch + 32]):
                node = f"T{slot:02}"
                truth[node] = outcome
                for j, (elapsed, name) in enumerate(rows):
                    if elapsed > seconds:
                        continue
                    source, target, kind = (node, name, "document") if j else ("R", node, "thread")
                    edges.append(dict(edge(f"{node}-{j:02}", source, target, kind,
                                           knownFrom=stamp(elapsed)), validFrom=stamp(elapsed)))
            yield f"bpi-{horizon}-{batch//32}", query(
                edges, validAt=stamp(seconds), knownAt=stamp(seconds), sourceRevision=horizon
            ), truth
