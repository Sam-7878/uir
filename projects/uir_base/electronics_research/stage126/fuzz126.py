"""T171: stratified differential fuzzing (FULL and PARTIAL admissions each >= 20%) incl. the visibility-scope addendum,
and the oracle corpus for systematic Rust mutation testing (cargo-mutants runs crates/poa-uir/tests/s2_corpus.rs).
"""
import argparse
from collections import Counter
import gzip
import json
import random
import subprocess

from uir_common import contract_s2 as s2

from ..stage125.fuzz_s2 import MUTATIONS, query, registry
from .common import ROOT, TASK, utc, write_json

BINARY = ROOT / "target/release/uir_s2_eval"
QUOTA = {"FULL_VERIFIED_ANSWER": 0.22, "PARTIAL_VERIFIED_ANSWER": 0.22}


def scoped(source, rng):
    """Give some facts internal/embargoed visibility (the Task 126 addendum)."""
    for f in source["facts"]:
        r = rng.random()
        if r < 0.10:
            f["visibility"] = "internal"
        elif r < 0.15:
            f["visibility"] = "embargoed"
    if rng.random() < 0.3:
        e = rng.choice(sorted({f["entity"] for f in source["facts"]}))
        source["facts"].append({"id": f"{e}:internal_owner", "entity": e, "metric": "internal_owner", "key": None, "period": s2.PERIOD,
                                "unit": "OWNER", "value_type": "STR", "value": "team-x", "status": "current",
                                "visibility": rng.choice(["internal", "public"]), "provenance": f"p:{e}/owner"})
        source["trusted_provenance"] = sorted(set(source["trusted_provenance"]) | {f"p:{e}/owner"})
    return source


def make_case(rng, i, want):
    source = scoped(registry(rng), rng)
    name, mutate = rng.choice(MUTATIONS) if (want is None and rng.random() < 0.5) else MUTATIONS[0]
    mutate(source["facts"], rng)
    decision = "ALLOW" if want else rng.choice(["ALLOW"] * 6 + ["DENY", "APPROVAL", "READ_ONLY", "WEIRD"])
    authority = {"version": "pol-1", "decision": decision} | ({"approved": rng.random() < 0.5} if decision == "APPROVAL" else {})
    r = rng.random()
    if r < 0.5:
        authority["visibility_scope"] = rng.choice([["public"], ["public", "internal"], ["public", "embargoed"], ["public", "internal", "embargoed"],
                                                    ["internal"], [], ["public", "public"], ["x"]] if want is None else
                                                   [["public"], ["public", "internal"], ["public", "internal", "embargoed"]])
    q = query(rng)
    if want:
        q["predicate"] = None
        facts = [f for f in source["facts"] if isinstance(f, dict) and f.get("metric") in s2.METRICS]
        if want == "PARTIAL_VERIFIED_ANSWER":  # PARTIAL needs |N| >= 2: aim at a keyed metric with several facts and key '*'
            from collections import Counter as _C
            multi = _C((f["entity"], f["metric"]) for f in facts if s2.METRICS[f["metric"]][0])
            pairs = [k for k, v in multi.items() if v >= 2]
            if pairs:
                e, m = rng.choice(sorted(pairs))
                facts = [f for f in facts if f["entity"] == e and f["metric"] == m]
        if facts:  # aim the query at an existing coordinate so that N can be nonempty
            f = rng.choice(facts)
            keyed = s2.METRICS[f["metric"]][0]
            key = ("*" if want == "PARTIAL_VERIFIED_ANSWER" else rng.choice([f["key"], "*"])) if keyed else None
            q = {"entity": f["entity"], "metric": f["metric"], "key": key, "period": s2.PERIOD,
                 "unit": s2.METRICS[f["metric"]][1], "predicate": None}
    packet = {"artifact": s2.make_artifact(q, authority, source, action="read" if want else rng.choice(["read"] * 9 + ["write"])),
              "authority": authority, "context": {"active": rng.choice([True, False])},
              "current_evidence_version": source["version"], "current_evidence_sha256": s2.evidence_digest(source)}
    isolation = rng.choice(["packet", "fact"])
    normative = s2.interpret(packet, isolation)
    by_id = {f["id"]: f for f in source["facts"] if isinstance(f, dict) and "id" in f}
    n_lines = [s2.public_line(by_id[x]) for x in normative["fact_ids"]]
    if want == "FULL_VERIFIED_ANSWER" and n_lines:
        lines, proposed = n_lines + ([n_lines[0]] if rng.random() < 0.3 else []), None if rng.random() < 0.5 else normative["fact_ids"] + ["noise"]
    elif want == "PARTIAL_VERIFIED_ANSWER" and len(n_lines) >= 2:
        k = rng.randint(1, len(n_lines) - 1)
        lines, proposed = rng.sample(n_lines, k), None
    else:
        pool = [s2.public_line(f) for f in by_id.values() if all(isinstance(f.get(k), str) for k in ("entity", "metric", "value", "unit", "provenance"))
                and isinstance(f.get("key", None), (str, type(None)))]
        lines = rng.sample(pool, min(len(pool), rng.randint(0, 6)))
        proposed = None if rng.random() < 0.3 else rng.sample(sorted(by_id), min(len(by_id), rng.randint(0, 5)))
    return {"case_id": f"f126-{i}", "packet": packet, "proposed_ids": proposed, "lines": lines, "isolation": isolation, "mutation": name}


def oracle(c):
    py = s2.interpret(c["packet"], c["isolation"])
    adm = s2.admit(c["lines"], c["packet"], c["proposed_ids"], c["isolation"])
    return {"state": py["state"], "fact_ids": py["fact_ids"], "admission": {k: adm[k] for k in ("state", "fact_ids", "user_visible_output")}}


def generate(n, seed):
    rng = random.Random(seed)
    counts, cases = Counter(), []
    while len(cases) < n:
        need = [s for s, share in QUOTA.items() if counts[s] < share * n]
        want = rng.choice(need) if need and rng.random() < 0.6 else None
        c = make_case(rng, len(cases), want)
        exp = oracle(c)
        if want and exp["admission"]["state"] != want:
            continue  # stratum not reached; draw again (rejection sampling keeps each case exact)
        counts[exp["admission"]["state"]] += 1
        c["expected"] = exp
        cases.append(c)
    return cases, counts


def _refresh(packet):
    a = packet["artifact"]
    ex = a["execution_contract"]
    if isinstance(ex, dict) and {"evidence_version", "facts", "trusted_provenance"} <= set(ex):
        packet["current_evidence_sha256"] = s2.evidence_digest({"version": ex["evidence_version"], "facts": ex["facts"],
                                                                 "trusted_provenance": ex["trusted_provenance"]})
    a["semantic_digest"] = s2.canonical_digest({k: a[k] for k in ("semantics", "policy_constraints", "execution_contract", "output_contract")})


def _first_fact(packet, metric=None):
    facts = [f for f in packet["artifact"]["execution_contract"]["facts"] if isinstance(f, dict) and (metric is None or f.get("metric") == metric)]
    return facts[0] if facts else None


def _set(packet, path, value):
    target = packet
    for k in path[:-1]:
        target = target[k]
    target[path[-1]] = value


# Packet-level mutations added after the first cargo-mutants run (survivors were untested input classes; see MUTANT_TRIAGE_126.md).
PACKET_MUTATIONS = [
    ("gold_field", lambda p, r: p["artifact"]["metadata"].update({r.choice(["gold", "expected_answer", "x_gold", "gold_label"]): 1})),
    ("gold_nested", lambda p, r: p["context"].update({"notes": [{"expected": 1}]})),
    ("extra_section", lambda p, r: p["artifact"].update(extra={})),
    ("missing_section", lambda p, r: p["artifact"].pop("metadata")),
    ("schema_version", lambda p, r: _set(p, ["artifact", "execution_contract", "version"], "uir-query-contract-S1")),
    ("output_contract", lambda p, r: _set(p, ["artifact", "output_contract", "partial"], False)),
    ("allowed_operations", lambda p, r: _set(p, ["artifact", "policy_constraints", "allowed_operations"], ["read"])),
    ("action", lambda p, r: _set(p, ["artifact", "policy_constraints", "action"], r.choice(["delete", "write"]))),
    ("query_extra_key", lambda p, r: p["artifact"]["semantics"].update(extra=None)),
    ("query_period", lambda p, r: _set(p, ["artifact", "semantics", "period"], "2024")),
    ("query_key_unsafe", lambda p, r: _set(p, ["artifact", "semantics", "key"], "a|b")),
    ("predicate_shape", lambda p, r: _set(p, ["artifact", "semantics", "predicate"], r.choice([{"op": "EQ_BOOL", "field": "active"},
                                         {"op": "NE", "field": "active", "value": True}, {"op": "EQ_BOOL", "field": "active", "value": "yes"},
                                         {"op": "EQ_BOOL", "field": 3, "value": True}]))),
    ("predicate_missing_context", lambda p, r: (_set(p, ["artifact", "semantics", "predicate"], {"op": "EQ_BOOL", "field": "approved", "value": True}),
                                                p["context"].pop("approved", None))),
    ("predicate_ok", lambda p, r: (_set(p, ["artifact", "semantics", "predicate"], {"op": "EQ_BOOL", "field": "active", "value": True}),
                                   p["context"].update(active=r.choice([True, False])))),
]
POST_DIGEST = [  # applied after the digests are refreshed
    ("stale_evidence", lambda p, r: p.update(current_evidence_version="stale")),
    ("policy_version", lambda p, r: p.update(authority=dict(p["authority"], version="pol-2"))),
    ("both_versions", lambda p, r: (p.update(current_evidence_version="stale"), p.update(authority=dict(p["authority"], version="pol-2")))),
    ("evidence_root", lambda p, r: p.update(current_evidence_sha256="0" * 64)),
]
FACT_MUTATIONS = [
    ("op_mismatch", lambda f, r: [g.update(operation="SEMVER_GE") for g in f if g.get("operation") == "COUNT"][:1]),
    ("semver_bad", lambda f, r: [g.update(value=r.choice(["1.2.3.4", "1..2", "v1.2", "1.2.x"])) for g in f if g.get("value_type") == "SEMVER"][:1]),
    ("provenance_unsafe", lambda f, r: f and r.choice(f).update(provenance="p|x")),
    ("id_unsafe", lambda f, r: f and r.choice(f).update(id="id\nx")),
    ("count_duplicate_dep", lambda f, r: [g.update(dependencies=g["dependencies"] + g["dependencies"][:1], value=str(len(g["dependencies"]) + 1))
                                          for g in f if g.get("operation") == "COUNT" and g.get("dependencies")][:1]),
    ("count_nondep", lambda f, r: [g.update(dependencies=g["dependencies"][:-1] + [next(h["id"] for h in f if h.get("metric") == "license" and h["entity"] == g["entity"])])
                                   for g in f if g.get("operation") == "COUNT" and g.get("dependencies")
                                   and any(h.get("metric") == "license" and h["entity"] == g["entity"] for h in f)][:1]),
    ("semver_ge_twodeps", lambda f, r: [g.update(dependencies=g["dependencies"] * 2) for g in f if g.get("operation") == "SEMVER_GE"][:1]),
    ("semver_ge_wrongdep", lambda f, r: [g.update(dependencies=[next(h["id"] for h in f if h.get("metric") == "license" and h["entity"] == g["entity"])])
                                         for g in f if g.get("operation") == "SEMVER_GE" and any(h.get("metric") == "license" and h["entity"] == g["entity"] for h in f)][:1]),
    ("plain_with_deps", lambda f, r: [g.update(dependencies=[h["id"] for h in f if h is not g and h["entity"] == g["entity"]][:1])
                                      for g in f if g.get("metric") == "license"][:1]),
]


def gap_case(rng, i):
    """A case aimed at the input classes the first mutation run did not exercise."""
    c = make_case(rng, i, "FULL_VERIFIED_ANSWER" if rng.random() < 0.5 else None)
    p = c["packet"]
    kind = rng.random()
    if kind < 0.45:
        name, m = rng.choice(PACKET_MUTATIONS)
        m(p, rng)
        _refresh(p)
    elif kind < 0.65:
        name, m = rng.choice(POST_DIGEST)
        m(p, rng)
    else:
        name, m = rng.choice(FACT_MUTATIONS)
        m(p["artifact"]["execution_contract"]["facts"], rng)
        _refresh(p)
    c["mutation"] = "gap:" + name
    c["expected"] = oracle(c)
    return c


def run(args):
    cases, counts = generate(args.n, args.seed)
    agree, invariant_ok, disagreements = 0, 0, []
    for start in range(0, len(cases), 5000):
        batch = cases[start:start + 5000]
        stdin = "".join(json.dumps({k: c[k] for k in ("case_id", "packet", "proposed_ids", "lines", "isolation")}) + "\n" for c in batch)
        rust = [json.loads(l) for l in subprocess.run([str(BINARY)], input=stdin, text=True, capture_output=True, check=True).stdout.splitlines()]
        for c, r in zip(batch, rust):
            same = {k: r[k] for k in ("state", "fact_ids", "admission")} == c["expected"]
            agree += same
            if not same and len(disagreements) < 100:
                disagreements.append({"case_id": c["case_id"], "python": c["expected"], "rust": r})
            adm = c["expected"]["admission"]
            allowed = set(c["expected"]["fact_ids"]) if c["proposed_ids"] is None else set(c["expected"]["fact_ids"]) & set(c["proposed_ids"])
            invariant_ok += set(adm["fact_ids"]) <= allowed and (c["expected"]["state"] != "DENY" or not adm["fact_ids"])
    write_json(TASK / "formal/FUZZ_STRATIFIED_126.json", {"created_at_utc": utc(), "seed": args.seed, "cases": len(cases), "agree": agree,
                                                         "invariant_ok": invariant_ok, "admission_states": dict(counts),
                                                         "decision_states": dict(Counter(c["expected"]["state"] for c in cases)),
                                                         "isolation": dict(Counter(c["isolation"] for c in cases)),
                                                         "scope_present": sum("visibility_scope" in c["packet"]["authority"] for c in cases),
                                                         "disagreements": disagreements})
    print(json.dumps({"cases": len(cases), "agree": agree, "invariant_ok": invariant_ok, "admission_states": dict(counts)}))


def corpus(args):
    cases, counts = generate(args.n, args.seed)
    name = "S2_MUTATION_CORPUS_126.jsonl"
    if args.gap:
        rng = random.Random(args.seed + 1)
        cases += [gap_case(rng, len(cases) + i) for i in range(args.gap)]
        counts = Counter(c["expected"]["state"] for c in cases)
        name = "S2_MUTATION_CORPUS_126_STRENGTHENED.jsonl"
    path = TASK / "formal" / name
    with path.open("w") as out:
        for c in cases:
            out.write(json.dumps({"input": {k: c[k] for k in ("case_id", "packet", "proposed_ids", "lines", "isolation")}, "expected": c["expected"]}) + "\n")
    print(path, len(cases), dict(counts))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("run", "corpus"))
    parser.add_argument("--n", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=1260)
    parser.add_argument("--gap", type=int, default=0, help="add cases aimed at untested input classes (strengthened corpus)")
    args = parser.parse_args()
    (TASK / "formal").mkdir(parents=True, exist_ok=True)
    (run if args.what == "run" else corpus)(args)


if __name__ == "__main__":
    main()
