"""Two local SQLite files, one delayed replica. No network or real permission store."""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys

from resume import (ENGINES, HERE, authority_command, change, cli_session, collect, connect,
                    create, decode_reply, encode, errors, read, stamp, write)


def test(folder, tmp, engine):
    origin, local = [tmp/(engine+"-"+name+".sqlite") for name in ("origin", "local")]
    create(origin)
    create(local)
    cmd = ([folder/"worker", "worker"] if engine == "swift"
           else [sys.executable, "-B", HERE/"as_compare.py", engine])
    saved = []
    with closing(connect(local)) as replica:
        pinned = stamp(replica)
    with cli_session([folder/"after"]) as gate, cli_session(cmd) as worker:
        def intercept(request):
            reply = worker(request)
            saved.extend(decode_reply(reply.split(b" ", 2)[2])["output"]["bindings"])
            return reply

        status, found = collect(gate, intercept, True, pinned, 0, lambda: None if saved else pinned,
                                lambda n: None, Counter())
        assert status == "unavailable" and found == [] and len(saved) == 2
    # Negative fixture: a faulty adapter persisted an incomplete first page as a final answer.
    args = dict(slot=0, pinned=pinned, bindings=saved, guarded=False, crash="after")
    proc = subprocess.run(authority_command(local), input=encode(args)+b"\n", timeout=5)
    assert proc.returncode == 72
    with cli_session(authority_command(origin)) as writer:
        for event in ["source", "access"]:
            assert writer(encode(event)) == b"ok\n"
    with (closing(connect(local)) as replica, closing(connect(origin)) as live,
          cli_session([folder/"after"]) as gate, cli_session(cmd) as worker):
        assert read(replica, 0, False) == saved
        try:
            read(replica, 0, True)
        except ValueError as exc:
            assert str(exc) == "unverified durable evidence"
        else:
            raise AssertionError("partial result accepted")

        # The authority committed source then access. Deliver access first to the replica.
        counts = Counter()
        def attempt(current):
            return collect(gate, worker, True, stamp(replica), 0, current, lambda n: None, counts)
        assert attempt(lambda: None) == ("unavailable", [])
        assert attempt(lambda: stamp(live)) == ("denied", [])
        change(replica, "access")
        assert attempt(lambda: stamp(live)) == ("stale", [])
        assert counts["calls"] == 0
        change(replica, "source")
        assert stamp(replica) == stamp(live)
        status, fresh = attempt(lambda: stamp(live))
        assert status == "ok" and len(fresh) == 3
        assert write(live, 0, stamp(replica), fresh, True)
        assert write(replica, 0, stamp(replica), fresh, True)
        assert read(live, 0, True) == read(replica, 0, True) == fresh
        calls = counts["calls"]
        # Simulate a late pre-revocation snapshot arriving after convergence.
        assert collect(gate, worker, True, pinned, 0, lambda: stamp(live),
                       lambda n: None, counts) == ("denied", [])
        assert counts["calls"] == calls
        assert not write(live, 0, pinned, saved, True)
        assert read(live, 0, True) == fresh
        return dict(interrupted_page=len(saved), naive_append=errors(saved+fresh, fresh),
                    recovered=len(fresh), recovered_calls=calls, blocked_before_send=4,
                    late_write_rejected=1, recovered_errors=errors(read(replica, 0, True), fresh))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    folder, tmp, output = map(Path, sys.argv[1:])
    stats = {engine: test(folder, tmp, engine) for engine in ENGINES}
    print(stats)
    with output.open("x") as dest:
        json.dump(stats, dest, indent=2)
