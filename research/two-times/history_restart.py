"""Terminate a real read-only worker between pages, then replay under a narrower projection."""
import json
from pathlib import Path
import sys
import time

from history_replay import ENGINES, HERE, cli_session, decode_reply, encode, exchange, prepare, workflows


def check(folder, engine, original, projected):
    cmd = ([folder/"after", "worker"] if engine == "swift"
           else [sys.executable, "-B", HERE/"as_compare.py", engine])
    _, chunks, _, full, _, _ = original
    assert len(chunks) == 1
    with cli_session([folder/"history"]) as gate:
        assert gate(b"pages 1") == b"next\n"
        first = gate(chunks[0])
        with cli_session(cmd) as worker:
            data = worker(first[:-1], final=True).split(b" ", 2)[2]
        # The worker has exited and been reaped. Model the adapter reporting unavailability.
        second = decode_reply(gate(data[:-1]))
        error = {k: second[k] for k in ("schema", "requestId", "workId", "scopeRef")}
        error.update(expectedRevision=second["revision"], error=dict(code="unavailable", reason="offline"))
        assert gate(encode(error)) == b"error unavailable\n"
        started = time.perf_counter_ns()
        with cli_session(cmd) as fresh:
            result = exchange(gate, fresh, "pages", projected)
        elapsed = time.perf_counter_ns() - started
    assert result["found"] < len(full) and result["complete"]
    return dict(prior_paths=len(full), recovered_paths=result["found"], pages=result["calls"],
                restart_and_close_ns=elapsed)


def main(folder, output):
    name, q, truth = next(t for t in workflows(folder/"bpi.xes.gz", {}) if t[0] == "bpi-final-0")
    original = prepare(name, q, truth)
    # Revoke the first returned thread and its evidence, even though page one was valid.
    removed = original[3][0]["edgeIds"][0].split("-")[0]
    rows = [e for e in q["edges"] if removed not in (e["source"], e["target"])]
    projected = prepare(name, dict(q, edges=rows, sourceRevision="narrow"),
                        {k: v for k, v in truth.items() if k != removed})
    stats = {e: check(folder, e, original, projected) for e in ENGINES}
    with output.open("x") as out:
        json.dump(stats, out, indent=2)
    print(stats)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
