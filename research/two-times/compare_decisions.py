"""Compare versioned, explicit links with NetworkX and a newest-record heuristic."""
import itertools
import json
from pathlib import Path
import subprocess
import sys

import networkx as nx

KEYS = ["A1", "A2", "B1", "C1"]


def graphs(pairs):
    for kinds in itertools.product(range(3), repeat=len(pairs)):
        yield [(a, b, k) for (a, b), k in zip(pairs, kinds) if k]


def oracle(edges):
    replacements, dependencies, both = nx.DiGraph(), nx.DiGraph(), nx.DiGraph()
    for graph in replacements, dependencies, both:
        graph.add_nodes_from(range(4))
    for a, b, k in edges:
        (replacements if k == 1 else dependencies).add_edge(a, b)
        both.add_edge(a, b)
    newer = nx.descendants(replacements, 0)
    affected = nx.descendants(dependencies, 0)
    ancestry = {0} | newer | affected
    for node in list(ancestry):
        ancestry.update(nx.ancestors(both, node))
    if not nx.is_directed_acyclic_graph(both.subgraph(ancestry)):
        return None
    heads = sorted(KEYS[n] for n in newer if not replacements.out_degree(n))
    impacted = sorted(KEYS[n] for n in affected)
    return [heads, impacted, heads if len(heads) == 1 and heads[0] not in impacted else []]


def rechecks(edges):
    both, uses = nx.DiGraph(), nx.DiGraph()
    for graph in both, uses:
        graph.add_nodes_from(range(len(KEYS)))
    both.add_edges_from((a, b) for a, b, _ in edges)
    uses.add_edges_from((a, b) for a, b, k in edges if k == 2)
    unresolved = set()
    for cycle in nx.simple_cycles(both):
        unresolved.update(cycle)
        unresolved.update(nx.descendants(both, cycle[0]))
    expired = [{n} | nx.descendants(uses, n) for n in uses]
    for mask in range(1 << len(KEYS)):
        held = unresolved.union(*(expired[n] for n in uses if mask & (1 << n)))
        yield sorted(KEYS[n] for n in held)


def main(executable, destination):
    dag = list(graphs(list(itertools.combinations(range(4), 2))))
    directed = list(graphs(list(itertools.permutations(range(3), 2))))
    batch = dag + directed
    data = "".join(json.dumps(edges) + "\n" for edges in batch)
    output = subprocess.run([executable], input=data, text=True, capture_output=True,
                            check=True, timeout=60).stdout.splitlines()
    results = [json.loads(row) for row in output[::2]]
    expected = [oracle(edges) for edges in batch]
    if results != expected:
        raise SystemExit("Swift and NetworkX disagree")
    for edges, row in zip(batch, output[1::2], strict=True):
        if json.loads(row) != list(rechecks(edges)):
            raise SystemExit(f"recheck sets disagree for {edges}")

    # Counterfactual only. Rank even the same records in opposite arrival orders.
    stats = {"networkx": nx.__version__, "acyclic_batch": len(dag), "directed_batch": len(directed),
             "uncertain": results.count(None), "recheck_cases": len(batch) * (1 << len(KEYS)),
             "mismatches": 0, "direct_only_misses": 0}
    acyclic = results[:len(dag)]
    for edges, (_, affected, _) in zip(dag, acyclic, strict=True):
        direct = sorted(KEYS[b] for a, b, k in edges if a == 0 and k == 2)
        stats["direct_only_misses"] += direct != affected
    for name in ("latest", "reverse", "single_head", "independent_head"):
        eligible = offered = correct = 0
        for edges, (heads, affected, candidate) in zip(dag, acyclic, strict=True):
            graph = nx.DiGraph()
            graph.add_nodes_from(range(4))
            graph.add_edges_from((a, b) for a, b, k in edges if k == 1)
            candidates = nx.descendants(graph, 0)
            if not candidates:
                continue
            eligible += 1
            if name == "latest":
                choice = KEYS[max(candidates)]
            elif name == "reverse":
                choice = KEYS[min(candidates)]
            else:
                if len(heads) != 1 or (name == "independent_head" and not candidate):
                    continue
                choice = heads[0]
            offered += 1
            correct += heads == [choice] and choice not in affected
        stats[name] = dict(eligible=eligible, offered=offered, wrong=offered - correct,
                           withheld=eligible - offered)
    with Path(destination).open("x") as f:
        json.dump(stats, f, indent=2)
    print(stats)


if __name__ == "__main__":
    main(*sys.argv[1:])
