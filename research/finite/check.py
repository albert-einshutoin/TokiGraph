"""Independent finite check. No graph input, FFI, deployment, or timing claims."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import sys


def expected(code, fuel, cap):
    # First discard hidden events. Find the first depth stop or excess hit
    # in the prefix that fits the visit budget.
    events = [(code >> (2*i)) & 3 for i in range(4)]
    visible = [e for e in events if e]
    prefix = visible[:fuel]
    for i, e in enumerate(prefix, 1):
        hits = prefix[:i].count(2)
        if e == 3 or hits > cap:
            return (1 if e == 3 else 3), fuel-i, min(hits, cap)
    return (2 if len(visible) > fuel else 0), fuel-len(prefix), prefix.count(2)


def main():
    reference = [expected(*x) for x in product(range(256), range(5), range(5))]
    logs = Path(os.environ["VERIFY_LOGS"])
    result = {"counts": Counter(r[0] for r in reference)}
    for name in ("blood", "zig"):
        data = (logs/(name+".out")).read_bytes()
        numbers = [int(x) for x in data.splitlines()]
        for i, (value, (reason, left, hits)) in enumerate(zip(numbers, reference, strict=True)):
            if value != (reason*5 + left)*5 + hits:
                raise ValueError(f"{name} mismatch at row {i}")
        result[name] = {"matched":len(numbers), "sha256":sha256(data).hexdigest()}
    print(result)
    with (Path(sys.argv[1])/"finite.json").open("x") as out:
        json.dump(result, out, indent=2)


if __name__ == "__main__":
    main()
