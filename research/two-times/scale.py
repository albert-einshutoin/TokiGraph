"""E15. Synthetic SQLite index comparison, run separately per distribution in verify-tmp."""
import json
import os
from pathlib import Path
import resource
import sqlite3
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

ROOTS = 100_000
N = ROOTS * 10
CUT = 2
BASE = """CREATE TABLE e (
  id INTEGER PRIMARY KEY, src INTEGER, dst INTEGER, kind INTEGER, ref INTEGER,
  vf INTEGER, vt INTEGER, kf INTEGER, kt INTEGER, visible INTEGER)"""
FORWARD = "CREATE INDEX outgoing ON e(src,kind,id)"
BACKWARD = "CREATE INDEX incoming ON e(dst,kind,id)"
LIVE = "{0}.visible=1 AND {0}.vf<=1 AND 1<{0}.vt AND {0}.kf<=:at AND :at<{0}.kt"
# Each request has one parent. In this population, the 21st result or exhaustion
# always occurs before the 1024-visit budget in the forward direction.
QUERY = f"""SELECT a.id,b.id,b.dst,a.ref,b.ref FROM e a CROSS JOIN e b
 WHERE a.src=:root AND a.kind=0 AND b.src=a.dst AND b.kind=1
 AND {LIVE.format('a')} AND {LIVE.format('b')} ORDER BY a.id DESC,b.id LIMIT 21"""
REVERSE = f"""SELECT b.id,a.id,a.src,b.ref,a.ref FROM e b CROSS JOIN e a
 WHERE b.dst=:root AND b.kind=1 AND a.dst=b.src AND a.kind=0
 AND {LIVE.format('a')} AND {LIVE.format('b')} ORDER BY b.id,a.id LIMIT 21"""


def clock():
    return time.perf_counter_ns() / 1e6


def build(db, hub, rebuilt=False):
    start = clock()
    db.execute(BASE)
    db.execute("CREATE TABLE state(rev INTEGER, batch TEXT)")
    db.execute("INSERT INTO state VALUES(?,?)", (2, "change") if rebuilt else (1, "base"))
    # Original IDs 0..99,999 (requests), then 100,000..999,999 (documents).
    db.execute("""WITH RECURSIVE n(i) AS (VALUES(0) UNION ALL SELECT i+1 FROM n WHERE i+1<1000000)
      INSERT INTO e SELECT i,
      CASE WHEN i<100000 THEN i ELSE 100000+(CASE WHEN :hub AND ((i-100000)/9)%10=0
        THEN 0 ELSE (i-100000)/9 END) END,
      CASE WHEN i<100000 THEN 100000+(CASE WHEN :hub AND i%10=0 THEN 0 ELSE i END)
        ELSE 100000+i END,
      i>=100000,i,0,9,0,CASE WHEN :new AND i BETWEEN 100000 AND 100999 THEN 2 ELSE 9 END,
      NOT (:new AND i BETWEEN 110000 AND 119999) FROM n""", {"hub": hub, "new": rebuilt})
    if rebuilt:
        db.execute("""INSERT INTO e SELECT id+900000,src,dst,kind,id+900000,0,9,2,9,1
                    FROM e WHERE id BETWEEN 100000 AND 100999""")
        db.execute(FORWARD)
        db.execute(BACKWARD)
    db.commit()
    return clock() - start


def change(db, base, revision, batch, interrupt=False):
    with db:
        db.execute("BEGIN IMMEDIATE")
        last = db.execute("SELECT * FROM state").fetchone()
        # Two immutable fixture batches. In a host the batch identity must cover the content.
        if last == (revision, batch):
            return "duplicate"
        if last[0] != base or revision != base + 1 or batch != "change":
            return "stale"
        db.execute("UPDATE e SET kt=? WHERE id>=100000 AND id<101000", (CUT,))
        if interrupt:
            raise InterruptedError
        db.execute("""INSERT INTO e SELECT id+900000,src,dst,kind,ref+900000,vf,vt,2,9,visible
                    FROM e WHERE id>=100000 AND id<101000""")
        db.execute("UPDATE e SET visible=0 WHERE id>=110000 AND id<120000")
        db.execute("UPDATE state SET rev=?,batch=?", (revision, batch))
    return "applied"


def version(db):
    return db.execute("SELECT rev FROM state").fetchone()[0]


def answer(db, root, reverse=False, at=1):
    return db.execute(REVERSE if reverse else QUERY, {"root": root, "at": at}).fetchall()


def measure(db, roots, reverse):
    for root in roots[:3]:
        answer(db, root, reverse)
    rows, ms = [], []
    for root in roots:
        start = clock()
        rows.append(answer(db, root, reverse))
        ms.append(clock() - start)
    return rows, dict(median=statistics.median(ms), p95=sorted(ms)[-2],
                      partial=sum(len(row) > 20 for row in rows), samples=ms)


def readers(path, roots, workers):
    # Same 2 x 500 read-only statements in either schedule.
    def run():
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
            return sum(len(answer(conn, root)) for root in roots)

    start = clock()
    if workers == 1:
        counts = [run(), run()]
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run) for _ in range(2)]
            counts = [job.result() for job in futures]
    return counts, clock() - start


def main(folder, hub):
    path = folder / "graph.db"
    report = dict(sqlite=sqlite3.sqlite_version, hub=hub)
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA automatic_index=OFF")
        db.execute("PRAGMA wal_autocheckpoint=0")
        roots = [i * 10 + (0 if hub else 1) for i in range(30)]
        targets = [2 * ROOTS + i * 9 for i in roots]
        truth = {}
        for mode, ddl in [("scan", BASE), ("forward", FORWARD), ("both", BACKWARD)]:
            entry = report[mode] = {}
            if mode == "scan":
                entry["build_ms"] = build(db, hub)
            else:
                start = clock()
                db.execute(ddl)
                db.commit()
                entry["build_ms"] = clock() - start
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            entry["bytes"] = path.stat().st_size
            for reverse, ids in [(False, roots), (True, targets)]:
                key = "inverse" if reverse else "direct"
                rows, entry[key] = measure(db, ids, reverse)
                assert rows == truth.setdefault(key, rows)
                entry[key]["plan"] = [r[3] for r in db.execute(
                    "EXPLAIN QUERY PLAN " + (REVERSE if reverse else QUERY), {"root": ids[0], "at": 1})]
        repeated, report["same_root"] = measure(db, [roots[0]] * 30, False)
        assert all(row == truth["direct"][0] for row in repeated)
        report["prefix"] = repeated[0][:20]
        report["read_ms"] = {"1": [], "2": []}
        for workers in (1, 2, 2, 1, 1, 2):
            counts, elapsed = readers(path, (roots * 17)[:500], workers)
            assert counts == [500 * (21 if hub else 9)] * 2
            report["read_ms"][str(workers)].append(elapsed)

        try:
            change(db, 1, 2, "change", interrupt=True)
        except InterruptedError:
            pass
        assert version(db) == 1 and answer(db, 1, at=2)[0][0:2] == (1, 100009)
        assert change(db, 1, 3, "change") == "stale"
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        with closing(sqlite3.connect(path)) as reader:
            reader.execute("BEGIN")
            assert version(reader) == 1
            cached = answer(reader, 1112)
            start = clock()
            assert change(db, 1, 2, "change") == "applied"
            report["apply_ms"] = clock() - start
            report["write_bytes"] = path.with_suffix(".db-wal").stat().st_size
            assert cached and answer(reader, 1112) == cached and not answer(db, 1112)
            assert version(reader) != version(db)
            reader.rollback()
        assert change(db, 1, 2, "change") == "duplicate"
        assert change(db, 1, 2, "different") == "stale"
        assert change(db, 1, 1, "base") == "stale"
        assert answer(db, 1, at=2)[0][1] == 1000009 and answer(db, 1, at=1)[0][1] == 100009
        assert db.execute("SELECT count(*) FROM e WHERE visible=0").fetchone()[0] == N // 100
        report["changed_prefix"] = answer(db, roots[0], at=2)[:20]
        report["reverse_witness"] = truth["inverse"][0][0]
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        rebuilt = folder / "rebuild.db"
        with closing(sqlite3.connect(rebuilt)) as other:
            other.execute("PRAGMA journal_mode=WAL")
            other.execute("PRAGMA synchronous=FULL")
            other.execute("PRAGMA wal_autocheckpoint=0")
            report["rebuild_ms"] = build(other, hub, True)
        db.execute("ATTACH DATABASE ? AS rebuilt", (str(rebuilt),))
        # Equal size plus every unique key with every field identical checks the entire population.
        assert db.execute("SELECT count(*) FROM e").fetchone() == (N + 1000,)
        assert db.execute("SELECT count(*) FROM rebuilt.e").fetchone() == (N + 1000,)
        report["equal_rows"] = db.execute("""SELECT count(*) FROM e JOIN rebuilt.e b
            USING(id,src,dst,kind,ref,vf,vt,kf,kt,visible)""").fetchone()[0]
        assert report["equal_rows"] == N + 1000
        db.execute("DETACH DATABASE rebuilt")
        # Logical erase on a disposable DB. No physical erasure guarantee.
        with db:
            db.execute("DELETE FROM e WHERE visible=0")
            db.execute("UPDATE state SET rev=3, batch='erase'")
        with closing(sqlite3.connect(path)) as reopened:
            assert version(reopened) == 3 and not answer(reopened, 1112)
            assert change(reopened, 1, 2, "change") == "stale"
            report["remaining"] = reopened.execute("SELECT count(*) FROM e").fetchone()[0]
            assert report["remaining"] == N + 1000 - N // 100
        report["max_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    assert sys.platform == "darwin" and sys.argv[1] in ("normal", "hub") and __debug__
    with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
        main(Path(folder), sys.argv[1] == "hub")
