"""E12. Local host model using one disposable, single-job SQLite store per trial."""
from collections import Counter
from contextlib import closing
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from time import perf_counter_ns as clock


def connect(path):
    db = sqlite3.connect(path, timeout=0, isolation_level=None)
    db.execute("PRAGMA synchronous=FULL")
    return db


def create(path):
    assert not path.exists()
    with closing(connect(path)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        db.executescript("""
            CREATE TABLE authority(revision INTEGER, source INTEGER, access INTEGER);
            INSERT INTO authority VALUES(0,0,0);
            CREATE TABLE publication(slot INTEGER, stamp TEXT, evidence TEXT);
        """)


def stamp(db):
    r, s, a = db.execute("SELECT * FROM authority").fetchone()
    return ["s", "w", f"r{r}", f"s{s}", f"a{a}", "R"]


def write(db, slot, pinned, bindings, guarded, crash=None):
    # Only the mock host owns this transaction. One slot = one job, query and observation.
    db.execute("BEGIN IMMEDIATE")
    if guarded:
        if stamp(db) != pinned:
            db.rollback()
            return False
        db.execute("DELETE FROM publication WHERE slot=?", (slot,))
    db.execute("INSERT INTO publication VALUES(?,?,?)",
               (slot, json.dumps(pinned), json.dumps(bindings)))
    if crash == "before":
        import os
        os._exit(71)
    db.commit()
    if crash == "after":
        import os
        os._exit(72)
    return True


def read(db, slot, guarded):
    db.execute("BEGIN")
    try:
        live = stamp(db)
        rows = [decode_reply(data.encode()) for saved, data in db.execute(
            "SELECT stamp,evidence FROM publication WHERE slot=?", (slot,))
                if not guarded or decode_reply(saved.encode()) == live]
        if guarded and rows:
            # The synthetic source is independent of the durable answer, even at equal revision.
            q = fixture(live, slot)
            if rows != [reference(q, q["edges"])]:
                raise ValueError("unverified durable evidence")
        return [item for row in rows for item in row]
    finally:
        db.rollback()


def change(db, action):
    steps = ("access", "access") if action == "aba" else (action,)
    for step in steps:
        db.execute("BEGIN IMMEDIATE")
        db.execute({"revision": "UPDATE authority SET revision=revision+1",
                    "source": "UPDATE authority SET source=source+1",
                    "access": "UPDATE authority SET access=access+1"}[step])
        db.commit()


def child(path):
    with closing(connect(path)) as db:
        for line in sys.stdin:
            args = json.loads(line)
            if isinstance(args, str):
                change(db, args)
                print("ok", flush=True)
            else:
                write(db, **args)
                raise AssertionError("fault did not stop the writer")


if __name__ == "__main__" and sys.argv[1] == "child":
    child(Path(sys.argv[2]))
    sys.exit()

from history_replay import ENGINES, HERE, cli_session, decode_reply, encode, reference, summary
from fixtures import edge, query


def fixture(snapshot, day):
    # Distinct paths may share a document. Source-only corrections keep both edge IDs.
    rows = [edge("a", "R", "T", "thread")]
    if int(snapshot[4][1:]) % 2 == 0:
        rows.append(edge("b", "R", "T", "thread"))
    for key, doc in [("c", "D"), ("d", "D"), ("e", "E")]:
        rows.append(dict(edge(key, "T", doc), evidenceRef=key+"-"+snapshot[3]))
    at = (date(2027, 1, 1) + timedelta(days=day)).isoformat() + "T00:00:00Z"
    return query(rows, sourceRevision=snapshot[3], validAt=at, knownAt=at, limit=2)


def errors(actual, expected):
    def key(path):
        return path["targetId"], tuple(path["edgeIds"]), tuple(path["evidenceRefs"])
    got, want = Counter(map(key, actual)), Counter(map(key, expected))
    # Count duplicate copies separately from distinct old paths.
    return Counter(duplicate=sum(got.values())-len(got), stale=len(got.keys()-want.keys()),
                   missing=len(want.keys()-got.keys()))


def collect(gate, worker, guarded, pinned, day, current, hook, counts):
    q = fixture(pinned, day)
    command = ("watch 1 " + " ".join(pinned)).encode() if guarded else b"pages 1"
    assert gate(command) == b"next\n"
    reply = gate(encode(q))
    partial = []
    calls = 0
    while True:
        if reply == b"current\n":
            live = current()
            reply = gate(encode(live) if live else b"offline")
        elif reply.startswith(b"error "):
            return reply.decode().strip().split()[1], []
        elif b'"schema"' in reply:
            calls += 1
            assert calls <= 4
            req = decode_reply(reply)
            assert (req["input"]["sourceRevision"], req["input"]["startId"]) == (pinned[3], pinned[5])
            _, visits, payload = worker(reply[:-1]).split(b" ", 2)
            counts.update(calls=1, visits=int(visits), wire=len(reply)+len(payload)-2)
            partial.extend(decode_reply(payload)["output"]["bindings"])
            hook(calls)
            reply = gate(payload[:-1])
        else:
            result = decode_reply(reply)
            if guarded:
                assert result == partial
            else:
                assert result["complete"] == 1 and result["returned"] == len(partial)
            assert partial == reference(q, q["edges"])
            return "ok", partial


def authority_command(path):
    return [sys.executable, "-B", __file__, "child", path]


def history(path, gate, worker, guarded, final_only=False):
    protected = guarded or final_only
    create(path)
    totals, times = Counter(), []
    with (closing(connect(path)) as db, closing(connect(path)) as frozen,
          cli_session(authority_command(path)) as other):
        for day in range(180):
            # Each event type occurs before send, after page one and on the last page.
            action = ("source", "revision", "access", "aba", "offline", "stable")[day % 6]
            start = clock()
            frozen.execute("BEGIN")
            pinned = stamp(frozen)
            end = 4 if int(pinned[4][1:]) % 2 == 0 else 2
            when = (0, 1, end)[day // 6 % 3]
            offline = False

            def update(n):
                nonlocal offline
                if n == when and action != "stable":
                    if action == "offline":
                        offline = True
                    else:
                        assert other(encode(action)) == b"ok\n"

            update(0)
            initial = totals['calls']
            status, found = collect(gate, worker, guarded, pinned, day,
                                    lambda: None if offline else stamp(db), update, totals)
            assert stamp(frozen) == pinned
            frozen.rollback()
            latest = stamp(db)
            q = fixture(latest, day)
            wanted = reference(q, q["edges"])
            if action != "stable":
                totals["sent_after_change"] += max(0, totals["calls"]-initial-when)
            if protected and action != "stable":
                code = {"access": "denied", "aba": "denied", "offline": "unavailable"}.get(action, "stale")
                if final_only:
                    assert status == "ok"
                    if not offline:
                        assert not write(db, day, pinned, found, True)
                    totals["held_at_publish"] += 1
                else:
                    assert status == code and not found, (day, status)
                    totals["rejected_"+code] += 1
                # One new authorized attempt, never a continuation from the last page.
                status, found = collect(gate, worker, guarded, latest, day,
                                        lambda: stamp(db), lambda n: None, totals)
                pinned = latest
                totals["fresh"] += 1
            assert status == "ok" and write(db, day, pinned, found, protected)
            entries = read(db, day, protected)
            totals.update(errors(entries, wanted))
            totals.update(old_snapshot=int(latest != pinned), unverified=int(offline and not protected),
                          exact=int(entries == wanted and pinned == latest and (protected or not offline)))
            elapsed = clock()-start
            assert elapsed < 5_000_000_000
            times.append(elapsed)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    assert totals["exact"] == (180 if protected else 30)
    assert totals["stale"] == totals["missing"] == (0 if protected else 180)
    assert totals["duplicate"] == 0
    if guarded:
        assert totals["sent_after_change"] == 0
    return dict(counts=totals, ns_p50_p95=summary(times), store_bytes=path.stat().st_size)

def crash(path, gate, worker, guarded, point, update):
    create(path)
    counts = Counter()
    with closing(connect(path)) as db:
        pinned = stamp(db)
        status, before = collect(gate, worker, guarded, pinned, 0, lambda: stamp(db), lambda n: None, counts)
        assert status == "ok" and len(before) == 6
    # No other handle is open. The next connection has to recover this on-disk WAL.
    args = dict(slot=0, pinned=pinned, bindings=before, guarded=guarded, crash=point)
    proc = subprocess.run(authority_command(path), input=encode(args)+b"\n", timeout=5)
    assert proc.returncode == (71 if point == "before" else 72)
    wal = Path(str(path)+"-wal")
    assert wal.exists()
    wal_bytes = wal.stat().st_size
    start = clock()
    with closing(connect(path)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert read(db, 0, guarded) == ([] if point == "before" else before)
        if update != "stable":
            change(db, update)
        latest = stamp(db)
        prior = read(db, 0, guarded)
        if guarded and latest != pinned:
            assert prior == []
        status, fresh = collect(gate, worker, guarded, latest, 0, lambda: stamp(db), lambda n: None, counts)
        assert status == "ok" and write(db, 0, latest, fresh, guarded)
    with closing(connect(path)) as db:
        found = read(db, 0, guarded)
        counts.update(errors(found, fresh))
        counts.update(exact=int(found == fresh), old_read=int(bool(prior) and latest != pinned))
        if guarded:
            assert found == fresh
        elif point == "after":
            assert counts["duplicate"] == {"stable": 6, "access": 3, "source": 0}[update]
            assert counts["stale"] == {"stable": 0, "access": 3, "source": 6}[update]
    return dict(counts=counts, wal_bytes=wal_bytes, recovery_ns=clock()-start)


def late_change(path, gate, worker):
    create(path)
    with closing(connect(path)) as db, closing(connect(path)) as other:
        pinned = stamp(db)
        status, rows = collect(gate, worker, True, pinned, 0, lambda: stamp(db), lambda n: None, Counter())
        assert status == "ok"
        other.execute("BEGIN IMMEDIATE")
        try:
            write(db, 0, pinned, rows, True)
        except sqlite3.OperationalError as exc:
            assert exc.sqlite_errorcode == sqlite3.SQLITE_BUSY
        else:
            raise AssertionError("writer lock ignored")
        other.rollback()
        change(other, "access")
        assert not write(db, 0, pinned, rows, True)
        assert db.execute("SELECT COUNT(*) FROM publication").fetchone() == (0,)
        # Negative control: even the new kernel cannot see a change through a frozen reader.
        db.execute("BEGIN")
        pinned = stamp(db)
        def update(n):
            if n == 1:
                change(other, "source")
        status, rows = collect(gate, worker, True, pinned, 0, lambda: stamp(db), update, Counter())
        assert status == "ok" and pinned != stamp(other)
        db.rollback()
        assert not write(db, 0, pinned, rows, True)
        # An intact database may contain a logically wrong result under the right label.
        live = stamp(db)
        assert write(db, 0, live, rows, True)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        try:
            read(db, 0, True)
        except ValueError as exc:
            assert str(exc) == "unverified durable evidence"
        else:
            raise AssertionError("mislabeled result accepted")
        status, fresh = collect(gate, worker, True, live, 0, lambda: stamp(db), lambda n: None, Counter())
        assert status == "ok" and write(db, 0, live, fresh, True)
        assert read(db, 0, True) == fresh
        return dict(locked=1, late_rejected=1, frozen_reader_missed=1, frozen_publish_rejected=1,
                    mislabeled_rejected=1, repaired=1)


def main(folder, tmp, result, *, current_only):
    import networkx
    assert networkx.__version__ == "3.7" and sqlite3.sqlite_version == "3.50.4"
    out = {"sqlite": sqlite3.sqlite_version, "networkx": networkx.__version__}
    for engine in ENGINES:
        cmd = ([folder/"worker", "worker"] if engine == "swift"
               else [sys.executable, "-B", HERE/"as_compare.py", engine])
        with cli_session(cmd) as worker:
            for mode in (("after",) if current_only else ("before", "final", "after")):
                guarded = mode == "after"
                tag = engine+"-"+mode
                with cli_session([folder/("after" if guarded else "before")]) as gate:
                    trial = history(tmp/(tag+".sqlite"), gate, worker, guarded, mode == "final")
                    if mode == "final":
                        out[tag] = trial
                        print(tag, trial["counts"], trial["ns_p50_p95"], flush=True)
                        continue
                    trial["crashes"] = {}
                    for point in ("before", "after"):
                        for action in ("stable", "access", "source"):
                            key = point+"-"+action
                            trial["crashes"][key] = crash(
                                tmp/(tag+"-"+key+".sqlite"), gate, worker, guarded, point, action)
                    if guarded:
                        trial["race"] = late_change(tmp/(tag+"-race.sqlite"), gate, worker)
                totals = sum((Counter(v["counts"]) for v in trial["crashes"].values()), Counter())
                out[tag] = trial
                print(tag, trial["counts"], trial["ns_p50_p95"], totals, flush=True)
    with result.open("x") as dest:
        json.dump(out, dest, indent=2)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("tmp", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--current-only", action="store_true")
    main(**vars(parser.parse_args()))
