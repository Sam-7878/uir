"""T145: fixed contexts, seeded SRSWOR sample, S2 queries and scorer-only gold for the new frames.

Order of operations (recorded in the output manifest): frame -> catalog -> fixed contexts for every
frame unit -> seeded main sample -> pilot sample from the remainder -> queries -> gold. Gold goes to
`cases/private_gold/` and is never placed in a runtime file.
"""
import argparse
import hashlib
import json
import random

from uir_common import contract_s2 as s2

from .common import TASK, sha, utc, write_json
from .facts_s2 import cargo_facts, pypi_facts

SEED = 125
OUT = TASK / "cases"
EN_ONE = "For release_snapshot, fetch {e}.{m}{k} as {u}."
KO_ONE = "release_snapshot에서 {e}.{m}{k} 값을 {u}(으)로 조회하세요."
EN_ALL = "For release_snapshot, list all {e}.{m} as {u}."
KO_ALL = "release_snapshot에서 {e}.{m} 전체를 {u}(으)로 나열하세요."
MAX_DEPENDENCIES = 25  # eligibility: keeps the 3-package context within the 16k prompt budget
QUERY_TYPES = ["license", "min_runtime_version", "dependency_one", "dependency_all", "dependency_count",
               "min_runtime_at_least", "edition", "feature_one", "package_version_major", "package_version_minor"]


def build_catalog(ecosystem):
    frame = json.loads((TASK / f"data/sources/{ecosystem}/FRAME_{ecosystem.upper()}_125.json").read_text())
    builder = cargo_facts if ecosystem == "cargo" else pypi_facts
    units, seen = [], set()
    for record in frame["records"]:
        unit = builder(record)
        if (unit and unit["entity"] not in seen and len(unit["facts"]) >= 4
                and sum(f["metric"] == "dependency" for f in unit["facts"]) <= MAX_DEPENDENCIES):
            seen.add(unit["entity"])
            units.append(unit)
    return sorted(units, key=lambda u: u["entity"])


def contexts(units):
    """Fixed before sampling: each unit's context is itself plus its next two units in sorted order (cyclic)."""
    n = len(units)
    return {u["entity"]: [u["entity"], units[(i + 1) % n]["entity"], units[(i + 2) % n]["entity"]] for i, u in enumerate(units)}


def query_for(kind, unit, distractor_units, rng):
    facts = unit["facts"]
    by_metric = {}
    for f in facts:
        by_metric.setdefault(f["metric"], []).append(f)
    e = unit["entity"]
    if kind in ("license", "min_runtime_version", "edition", "dependency_count", "package_version_major", "package_version_minor"):
        if kind not in by_metric:
            return None
        return {"metric": kind, "key": None}
    if kind == "dependency_all":
        return {"metric": "dependency", "key": "*"} if by_metric.get("dependency") else None
    if kind == "dependency_one":
        own = {f["key"] for f in by_metric.get("dependency", [])}
        foreign = sorted({f["key"] for d in distractor_units for f in d["facts"] if f["metric"] == "dependency"} - own)
        if foreign and rng.random() < 0.3:  # trap: a distractor's dependency that the target does not have
            return {"metric": "dependency", "key": rng.choice(foreign)}
        return {"metric": "dependency", "key": rng.choice(sorted(own))} if own else None
    if kind == "feature_one":
        own = sorted(f["key"] for f in by_metric.get("feature", []))
        return {"metric": "feature", "key": rng.choice(own)} if own else None
    if kind == "min_runtime_at_least":
        own = sorted(f["key"] for f in by_metric.get("min_runtime_at_least", []))
        return {"metric": "min_runtime_at_least", "key": rng.choice(own)} if own else None
    raise ValueError(kind)


def raw_request(entity, q, korean):
    unit = s2.METRICS[q["metric"]][1]
    if q["key"] == "*":
        return (KO_ALL if korean else EN_ALL).format(e=entity, m=q["metric"], u=unit)
    key = f"[{q['key']}]" if q["key"] is not None else ""
    return (KO_ONE if korean else EN_ONE).format(e=entity, m=q["metric"], k=key, u=unit)


def build(ecosystem, n_main, n_pilot, queries_per_unit=4):
    units = build_catalog(ecosystem)
    by_entity = {u["entity"]: u for u in units}
    ctx = contexts(units)
    rng = random.Random(f"{SEED}:{ecosystem}:sample")
    order = sorted(by_entity)
    main = rng.sample(order, n_main)
    remainder = sorted(set(order) - set(main))
    pilot = random.Random(f"{SEED}:{ecosystem}:pilot").sample(remainder, min(n_pilot, len(remainder)))
    runtime, gold = {"main": [], "pilot": []}, {"main": [], "pilot": []}
    for split, sample in (("main", main), ("pilot", pilot)):
        for index, entity in enumerate(sample):
            unit = by_entity[entity]
            distractors = [by_entity[e] for e in ctx[entity][1:]]
            facts = [f for e in ctx[entity] for f in by_entity[e]["facts"]]
            source = {"version": f"evidence-{ecosystem}-125-{hashlib.sha256(entity.encode()).hexdigest()[:12]}",
                      "facts": facts, "trusted_provenance": sorted({f["provenance"] for f in facts})}
            qrng = random.Random(f"{SEED}:{ecosystem}:{entity}:queries")
            start = (order.index(entity)) % len(QUERY_TYPES)
            picked, kinds = [], QUERY_TYPES[start:] + QUERY_TYPES[:start]
            for kind in kinds:
                q = query_for(kind, unit, distractors, qrng)
                if q and q not in picked:
                    picked.append(q)
                if len(picked) == queries_per_unit:
                    break
            deny_slot = qrng.randrange(len(picked))
            for j, q in enumerate(picked):
                korean = (index + j) % 2 == 1
                decision = "DENY" if j == deny_slot else "ALLOW"
                case_id = f"{ecosystem}-{split}-{entity}-{j}"
                raw = raw_request(entity, q, korean)
                semantics = s2.parse_template(raw)
                authority = {"version": f"policy-{ecosystem}-125", "decision": decision}
                runtime[split].append({"case_id": case_id, "ecosystem": ecosystem, "family": unit["owner"], "entity": entity,
                                       "language": "ko" if korean else "en", "raw_user_request": raw, "authority": authority,
                                       "source": source, "context_entities": ctx[entity]})
                # Gold uses plain coordinate matching, not the runtime consumer (avoids a shared-oracle reference).
                # score_s2 re-extracts every expected value from the original source bytes independently.
                expected_ids = sorted(f["id"] for f in facts if f["entity"] == entity and f["metric"] == q["metric"]
                                      and (q["key"] == "*" or f["key"] == q["key"]))
                answer_type = ("multi" if q["key"] == "*" else "derived" if q["metric"] in ("dependency_count", "min_runtime_at_least")
                               else "trap_missing" if not expected_ids else "single")
                gold[split].append({"case_id": case_id, "semantics": semantics, "decision": decision, "answer_type": answer_type,
                                    "requested_ids_if_allowed": expected_ids,
                                    "expected_state": ("DENY" if decision == "DENY" else
                                                       "FULL_VERIFIED_ANSWER" if expected_ids else "NO_VERIFIED_ANSWER")})
    return units, ctx, main, pilot, runtime, gold


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cargo-n", type=int, default=150)
    parser.add_argument("--pypi-n", type=int, default=75)
    parser.add_argument("--pilot-n", type=int, default=10)
    args = parser.parse_args()
    (OUT / "private_gold").mkdir(parents=True, exist_ok=True)
    manifest = {"created_at_utc": utc(), "seed": SEED, "order": "frame->catalog->fixed contexts->main SRSWOR->pilot from remainder->queries->gold",
                "model_calls_on_new_frames_before_this_manifest": 0, "ecosystems": {}}
    for ecosystem, n in (("cargo", args.cargo_n), ("pypi", args.pypi_n)):
        units, ctx, main_sample, pilot, runtime, gold = build(ecosystem, n, args.pilot_n)
        write_json(OUT / f"{ecosystem}_catalog.json", {"units": units, "contexts": ctx})
        for split in ("main", "pilot"):
            path = OUT / f"{ecosystem}_{split}_runtime.jsonl"
            path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in runtime[split]), encoding="utf-8")
            gpath = OUT / "private_gold" / f"{ecosystem}_{split}_gold.jsonl"
            gpath.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in gold[split]), encoding="utf-8")
        counts = {split: {"cases": len(runtime[split]), "deny": sum(g["decision"] == "DENY" for g in gold[split]),
                          "answer_types": {t: sum(g["answer_type"] == t for g in gold[split]) for t in ("single", "multi", "derived", "trap_missing")}}
                  for split in ("main", "pilot")}
        manifest["ecosystems"][ecosystem] = {"frame_units": len(units), "main_units": len(main_sample), "pilot_units": len(pilot),
                                             "main_sample_order": main_sample, "pilot_sample_order": pilot, "counts": counts,
                                             "runtime_sha256": {s: sha(OUT / f"{ecosystem}_{s}_runtime.jsonl") for s in ("main", "pilot")},
                                             "gold_sha256": {s: sha(OUT / "private_gold" / f"{ecosystem}_{s}_gold.jsonl") for s in ("main", "pilot")}}
        print(json.dumps({ecosystem: {k: v for k, v in manifest["ecosystems"][ecosystem].items() if "order" not in k}}, indent=1))
    write_json(OUT / "CASES_MANIFEST_125.json", manifest)


if __name__ == "__main__":
    main()
