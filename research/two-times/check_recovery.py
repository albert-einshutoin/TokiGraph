"""Compare restored synthetic decision projections across fresh processes and input orders."""
import itertools
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from compare_decisions import KEYS, oracle, rechecks


def main(executable):
    # Each graph includes four explicit links, in different dependency and replacement shapes.
    graphs = [
        [(0, 1, 1), (0, 2, 1), (1, 3, 2), (0, 3, 2)],  # fork and dependent
        [(0, 1, 2), (0, 2, 2), (2, 3, 2), (3, 2, 2)],  # expiry and cycle
        [(0, 1, 1), (0, 2, 1), (1, 3, 1), (2, 3, 1)],  # explicit join
    ]
    frames, expected = [], []
    for graph in graphs:
        outcome = (oracle(graph), list(rechecks(graph)))
        for edges in itertools.permutations(graph):
            for order in itertools.permutations(range(len(KEYS))):
                frames.append(json.dumps({"edges": edges, "order": order}))
                expected.extend(outcome)
    data = ("\n".join(frames) + "\n").encode()
    # verify-tmp supplies TMPDIR. Close the persisted fixture before either process starts.
    with tempfile.TemporaryDirectory(prefix="decision-recovery-") as folder:
        snapshot = Path(folder) / "projection.jsonl"
        snapshot.write_bytes(data)
        outputs = []
        for _ in range(2):
            with snapshot.open("rb") as saved:
                result = subprocess.run([executable], stdin=saved, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, check=True, timeout=60)
            outputs.append([json.loads(line) for line in result.stdout.splitlines()])
    if outputs[0] != expected or outputs[1] != expected:
        raise SystemExit("restored projection or input order changed the answer")
    print(json.dumps({"graphs": len(graphs), "orders_per_graph": 24 * 24,
                      "processes": 2, "projections": len(frames),
                      "recheck_sets_per_projection": 16, "mismatches": 0}))


if __name__ == "__main__":
    main(sys.argv[1])
