"""Check the visit rules with Lean 4 alone, including audited axioms and negative controls."""
import os
from pathlib import Path
import re
import subprocess

rules = Path(__file__).with_name("Budget.lean")
logs = Path(os.environ["VERIFY_LOGS"])
theorems = {"bounded", "done_iff", "exact_order", "ordered_prefix", "complete_iff",
            "stable_groups", "projected", "shared_pair"}
allowed = {"propext", "Classical.choice", "Quot.sound"}
source = rules.read_text()
if re.search(r"\b(sorry|admit|axiom|native_decide|unsafe)\b", source):
    raise SystemExit("unexpected proof shortcut")
check = subprocess.run(["lean", "-j1", rules], text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=60)
(logs/"lean.log").write_text(check.stdout)
print(check.stdout, end="")
check.check_returncode()
found = set()
for name, deps in re.findall(r"'(\w+)' depends on axioms: \[([^\]]*)\]", check.stdout):
    if set(deps.split(", ")) - allowed:
        raise SystemExit(f"unexpected axiom in {name}")
    found.add(name)
if found != theorems:
    raise SystemExit(f"missing or unexpected audit: {found ^ theorems}")

mutations = [("⟨0, .edge, []⟩", "⟨0, .done, []⟩", "is false"),
             ("then e :: rest src", "then rest src ++ [e]", "unsolved goals")]
with (logs/"negative.log").open("w") as log:
    for good, bad, diagnostic in mutations:
        if source.count(good) != 1:
            raise SystemExit(f"mutation site changed: {good}")
        failure = subprocess.run(["lean", "-j1", "--stdin"], input=source.replace(good, bad),
                                 text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        log.write(failure.stdout)
        if failure.returncode != 1 or diagnostic not in failure.stdout:
            raise SystemExit(f"negative control did not fail as expected: {bad}")
        print(f"rejected: {bad}")
