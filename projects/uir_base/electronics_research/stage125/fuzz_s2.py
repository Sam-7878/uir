"""T154: differential fuzzing of the Python and Rust S2 consumers, plus admission invariants.

Random registries, queries, authorities and mutations (valid and invalid) are generated with a fixed
seed; both consumers decide every packet. Disagreements are classified and kept, never filtered.
Invariants checked on every case: admitted ids ⊆ F_prop ∩ N, DENY admits nothing, admitted lines are exact L(f).
"""
import argparse
from collections import Counter
from copy import deepcopy
import json
import random
import subprocess

from uir_common import contract_s2 as s2

from .common import ROOT, TASK, utc, write_json

BINARY = ROOT / "target/release/uir_s2_eval"
ENTITIES = ["ALPHA", "ALPHA_S", "BETA", "GAMMA_CORE", "DELTA2"]
KEYS = ["serde", "log", "rand", "std", "1.65", "1.70", "x"]


def rand_value(rng, value_type):
    if value_type == "INT":
        return rng.choice(["0", "1", "2", "2021", "-3", "17", str(rng.randrange(10**6))])
    if value_type == "SEMVER":
        return rng.choice(["1.60", "1.65", "1.70.1", "3.8", "3.10", "2"])
    if value_type == "BOOL":
        return rng.choice(["true", "false"])
    return rng.choice(["MIT", "Apache-2.0", "MIT OR Apache-2.0", "^1.0", ">=2,<3", "*", "0.4"])


def registry(rng):
    facts = []
    for entity in rng.sample(ENTITIES, rng.randint(1, len(ENTITIES))):
        for metric, (keyed, unit, value_type, derivation) in s2.METRICS.items():
            if derivation or rng.random() < 0.3:
                continue
            for key in (rng.sample(KEYS[:4], rng.randint(1, 3)) if keyed else [None]):
                fid = f"{entity}:{metric}" + (f"[{key}]" if key else "")
                facts.append({"id": fid, "entity": entity, "metric": metric, "key": key, "period": s2.PERIOD, "unit": unit,
                              "value_type": value_type, "value": rand_value(rng, value_type),
                              "status": "current" if rng.random() > 0.1 else "superseded",
                              "visibility": "public" if rng.random() > 0.05 else "private",
                              "provenance": f"p:{entity}/{metric}/{key or ''}"})
        deps = [f["id"] for f in facts if f["entity"] == entity and f["metric"] == "dependency" and f["status"] == "current" and f["visibility"] == "public"]
        facts.append({"id": f"{entity}:dependency_count", "entity": entity, "metric": "dependency_count", "key": None, "period": s2.PERIOD,
                      "unit": "COUNT", "value_type": "INT", "value": str(len(deps)), "status": "current", "visibility": "public",
                      "provenance": f"p:{entity}/count", "dependencies": deps, "operation": "COUNT"})
        runtime = next((f for f in facts if f["entity"] == entity and f["metric"] == "min_runtime_version"), None)
        if runtime:
            for t in ("1.65", "3.8"):
                facts.append({"id": f"{entity}:min_runtime_at_least[{t}]", "entity": entity, "metric": "min_runtime_at_least", "key": t,
                              "period": s2.PERIOD, "unit": "FLAG", "value_type": "BOOL",
                              "value": "true" if s2.semver_tuple(runtime["value"]) >= s2.semver_tuple(t) else "false",
                              "status": "current", "visibility": "public", "provenance": f"p:{entity}/ge{t}",
                              "dependencies": [runtime["id"]], "operation": "SEMVER_GE"})
    trusted = sorted({f["provenance"] for f in facts if rng.random() > 0.03})
    return {"version": f"ev-{rng.randrange(10**9)}", "facts": facts, "trusted_provenance": trusted}


MUTATIONS = [
    ("none", lambda f, rng: None),
    ("value_type", lambda f, rng: rng.choice(f).update(value=rng.choice(["01", "1.2.3.4", "yes", "a|b", "", "x\ny", "é", "9" * 19]))),
    ("unit", lambda f, rng: rng.choice(f).update(unit=rng.choice(["COUNT", "SPDX", "BAD"]))),
    ("key", lambda f, rng: rng.choice(f).update(key=rng.choice([None, "a|b", "", "k"]))),
    ("duplicate", lambda f, rng: f.append(deepcopy(rng.choice(f)))),
    ("conflict", lambda f, rng: (lambda g: f.append({**g, "id": g["id"] + "#2", "value": rand_value(rng, g["value_type"])}))(rng.choice(f))),
    ("derivation", lambda f, rng: [g.update(value=str(int(g["value"]) + 1)) for g in f if g["metric"] == "dependency_count"][:1]),
    ("cycle", lambda f, rng: [g.setdefault("dependencies", []).append(next(h["id"] for h in f if h["metric"] == "dependency_count" and h["entity"] == g["entity"]))
                              for g in f if g["metric"] == "dependency"][:1]),
    ("extra_field", lambda f, rng: rng.choice(f).update(note="x")),
    ("bad_entity", lambda f, rng: rng.choice(f).update(entity=rng.choice(["alpha", "1ABC", "A-B"]))),
    # added after the first mutation analysis (survivors: count set check, dependency scope)
    ("count_subset", lambda f, rng: [g.update(dependencies=g["dependencies"][:-1], value=str(len(g["dependencies"]) - 1))
                                     for g in f if g["metric"] == "dependency_count" and g["dependencies"]][:1]),
    ("cross_entity_dep", lambda f, rng: (lambda others: [g.update(dependencies=[others[0]["id"]]) for g in f
                                         if g["metric"] == "min_runtime_at_least" and others and others[0]["entity"] != g["entity"]][:1])(
                                         [h for h in f if h["metric"] == "min_runtime_version"][::-1])),
]


def query(rng):
    metric = rng.choice(list(s2.METRICS))
    keyed, unit, _, _ = s2.METRICS[metric]
    key = rng.choice(KEYS + ["*"]) if keyed else None
    q = {"entity": rng.choice(ENTITIES), "metric": metric, "key": key, "period": s2.PERIOD, "unit": unit, "predicate": None}
    r = rng.random()
    if r < 0.04:
        q["unit"] = "BAD"
    elif r < 0.08:
        q["key"] = None if keyed else "x"
    elif r < 0.12:
        q["predicate"] = {"op": "EQ_BOOL", "field": "active", "value": rng.choice([True, False])}
    return q


def case(rng, i):
    source = registry(rng)
    name, mutate = rng.choice(MUTATIONS) if rng.random() < 0.5 else MUTATIONS[0]
    mutate(source["facts"], rng)
    decision = rng.choice(["ALLOW"] * 6 + ["DENY", "APPROVAL", "READ_ONLY", "WEIRD"])
    authority = {"version": "pol-1", "decision": decision} | ({"approved": rng.random() < 0.5} if decision == "APPROVAL" else {})
    q = query(rng)
    packet = {"artifact": s2.make_artifact(q, authority, source, action=rng.choice(["read"] * 9 + ["write"])), "authority": authority,
              "context": {"active": rng.choice([True, False])} if rng.random() < 0.7 else {},
              "current_evidence_version": source["version"], "current_evidence_sha256": s2.evidence_digest(source)}
    r = rng.random()
    if r < 0.03:
        packet["current_evidence_version"] = "stale"
    elif r < 0.06:
        packet["artifact"]["semantic_digest"] = "0" * 64
    elif r < 0.08:
        packet["authority"] = dict(authority, version="pol-2")
    elif r < 0.11:  # added after the first mutation analysis (survivor: evidence-root check)
        packet["current_evidence_sha256"] = "0" * 64
    lines = [s2.public_line(f) for f in source["facts"] if isinstance(f.get("key", None), (str, type(None))) and all(isinstance(f.get(k), str) for k in ("entity", "metric", "value", "unit", "provenance"))]
    lines = rng.sample(lines, min(len(lines), rng.randint(0, 6))) + ([lines[0].replace("|", "/", 1)] if lines and rng.random() < 0.3 else [])
    if lines and rng.random() < 0.3:  # duplicated candidate line (survivor: admission duplicate suppression)
        lines = lines + [rng.choice(lines)]
    proposed = None if rng.random() < 0.3 else rng.sample([f["id"] for f in source["facts"]], min(len(source["facts"]), rng.randint(0, 5)))
    return {"case_id": f"z{i}", "packet": packet, "proposed_ids": proposed, "lines": lines, "mutation": name,
            "isolation": rng.choice(["packet", "fact"])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=125)
    parser.add_argument("--batch", type=int, default=5000)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    stats, states, disagreements, invariant_failures = Counter(), Counter(), [], []
    for start in range(0, args.n, args.batch):
        batch = [case(rng, i) for i in range(start, min(args.n, start + args.batch))]
        stdin = "".join(json.dumps({k: c[k] for k in ("case_id", "packet", "proposed_ids", "lines", "isolation")}) + "\n" for c in batch)
        rust = [json.loads(l) for l in subprocess.run([str(BINARY)], input=stdin, text=True, capture_output=True, check=True).stdout.splitlines()]
        for c, r in zip(batch, rust):
            py = s2.interpret(c["packet"], c["isolation"])
            adm = s2.admit(c["lines"], c["packet"], c["proposed_ids"], c["isolation"])
            states[(c["isolation"] + ":" + c["mutation"], py["state"])] += 1
            same = (r["state"], r["fact_ids"]) == (py["state"], py["fact_ids"]) and r["admission"] == {k: adm[k] for k in ("state", "fact_ids", "user_visible_output")}
            stats["agree" if same else "disagree"] += 1
            if not same and len(disagreements) < 200:
                disagreements.append({"case_id": c["case_id"], "mutation": c["mutation"], "python": py, "rust": {k: r[k] for k in ("state", "fact_ids")},
                                      "python_admission": {k: adm[k] for k in ("state", "fact_ids")}, "rust_admission": r["admission"]})
            allowed = set(py["fact_ids"]) if c["proposed_ids"] is None else set(py["fact_ids"]) & set(c["proposed_ids"])
            facts = {f["id"]: f for f in c["packet"]["artifact"]["execution_contract"]["facts"] if isinstance(f, dict) and "id" in f}
            ok = set(adm["fact_ids"]) <= allowed and (py["state"] != "DENY" or not adm["fact_ids"])
            ok = ok and all(line in {s2.public_line(facts[i]) for i in adm["fact_ids"]} for line in (adm["user_visible_output"].splitlines() if adm["user_visible_output"] else []))
            stats["invariant_ok" if ok else "invariant_fail"] += 1
            if not ok and len(invariant_failures) < 50:
                invariant_failures.append(c["case_id"])
        print(json.dumps({"done": min(args.n, start + args.batch), **stats}), flush=True)
    out = {"created_at_utc": utc(), "seed": args.seed, "cases": args.n, "binary": str(BINARY.relative_to(ROOT)), "counts": dict(stats),
           "states_by_mutation": {f"{m}|{s}": n for (m, s), n in sorted(states.items())}, "disagreements": disagreements,
           "invariant_failures": invariant_failures}
    write_json(TASK / "formal/FUZZ_RESULTS_125.json", out)
    print(json.dumps({"counts": dict(stats)}))


if __name__ == "__main__":
    main()
