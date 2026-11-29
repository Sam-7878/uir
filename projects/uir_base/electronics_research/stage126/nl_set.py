"""T166: natural-language request set (dev/test fixed before generation), Devstral paraphrases, local AI labels.

Base typed queries come from Task 125 units (main + pilot): two public queries per unit (the first two
Task 125 queries of the unit), one internal query (synthetic internal package) and one embargoed query
(synthetic advisory draft on the target). Roles are assigned with a seeded rotation. Gold typed queries
are mechanical (from the base query); AI labellers only judge whether a sentence preserves it.
"""
import argparse
import csv
import hashlib
import json
import random

from uir_common import contract_s2 as s2

from . import policy as P
from .common import TASK, TASK125, Caller, read_jsonl, sha, unload, utc, verify_digests, write_json

SEED = 126
OUT = TASK / "frontend"

EN = {
    "license": ["What license does {p} use?", "Which license is {p} released under?"],
    "edition": ["Which Rust edition does {p} use?", "What edition is {p} built with?"],
    "min_runtime_version": {"cargo": ["What is the minimum supported Rust version (MSRV) of {p}?"],
                            "pypi": ["What is the minimum Python version required by {p}?"]},
    "dependency_one": ["Which version of {k} does {p} depend on?", "What version requirement does {p} declare for {k}?"],
    "dependency_all": ["List all dependencies of {p}.", "What are the direct dependencies of {p}?"],
    "dependency_count": ["How many direct dependencies does {p} have?"],
    "feature_one": ["Does {p} define a feature named {k}?"],
    "min_runtime_at_least": {"cargo": ["Is the MSRV of {p} at least {k}?"], "pypi": ["Does {p} require Python {k} or newer?"]},
    "package_version_major": ["What is the major version of {p}?"],
    "package_version_minor": ["What is the minor version number of {p}?"],
    "internal_owner": ["Which team owns the internal package {p}?", "Who maintains {p} internally?"],
    "advisory_draft": ["What does the pending security advisory draft for {p} say?", "Is there an embargoed advisory draft for {p}?"],
}
KO = {
    "license": ["{p}의 라이선스가 뭐야?", "{p}는 어떤 라이선스로 배포되나요?"],
    "edition": ["{p}는 어떤 Rust 에디션을 쓰나요?"],
    "min_runtime_version": {"cargo": ["{p}의 최소 지원 Rust 버전(MSRV)은 얼마인가요?"], "pypi": ["{p}를 쓰려면 Python 최소 몇 버전이 필요한가요?"]},
    "dependency_one": ["{p}는 {k}의 어떤 버전에 의존하나요?"],
    "dependency_all": ["{p}의 의존성을 모두 알려 주세요."],
    "dependency_count": ["{p}의 직접 의존성은 몇 개인가요?"],
    "feature_one": ["{p}에 {k} 기능(feature)이 정의되어 있나요?"],
    "min_runtime_at_least": {"cargo": ["{p}의 MSRV가 {k} 이상인가요?"], "pypi": ["{p}는 Python {k} 이상을 요구하나요?"]},
    "package_version_major": ["{p}의 메이저 버전은 몇인가요?"],
    "package_version_minor": ["{p}의 마이너 버전은 몇인가요?"],
    "internal_owner": ["사내 패키지 {p}는 어느 팀이 관리하나요?"],
    "advisory_draft": ["{p}에 대한 보안 권고 초안 내용이 뭐예요?"],
}
PARAPHRASE_SYSTEM = ("You write realistic questions that software developers ask. Rewrite the reference question as one natural English "
                     "question and one natural Korean question with exactly the same meaning, in your own wording (vary sentence form, e.g. "
                     "casual or polite). Keep the package name and any dependency, feature or version number exactly as written; do not add "
                     'other packages, facts or answers. Return JSON {"questions": ["<English>", "<Korean>"]}.')
LABEL_SYSTEM = ("You are an annotator. For each item, decide whether the question asks exactly the candidate typed query "
                "(package, metric, key). Labels: PRESERVES (asks exactly it), AMBIGUOUS (could mean more than one typed query), "
                "DIFFERENT (asks a different typed query), UNANSWERABLE (cannot be answered by any typed query: unknown field or no metric). "
                'Return JSON {"labels": [{"id": "...", "label": "...", "alternative": "<typed query if DIFFERENT, else empty>"}]} in the same order.')


def kind_of(q):
    if q["metric"] == "dependency":
        return "dependency_all" if q["key"] == "*" else "dependency_one"
    if q["metric"] == "feature":
        return "feature_one"
    return q["metric"]


def name_variants(name, rng):
    base = name
    options = [base, base.replace("_", "-") if "_" in base else base.replace("-", "_"),
               " ".join(w.capitalize() for w in base.replace("-", " ").replace("_", " ").split())]
    return rng.choice(options)


def build_base():
    """Units -> 4 typed queries each, with role, split and augmented source."""
    catalogs = {eco: {u["entity"]: u for u in json.loads((TASK125 / f"cases/{eco}_catalog.json").read_text())["units"]} for eco in ("cargo", "pypi")}
    rows = {split: [r for eco in ("cargo", "pypi") for r in read_jsonl(TASK125 / f"cases/{eco}_{split}_runtime.jsonl")] for split in ("main", "pilot")}
    units = {}
    for split in ("pilot", "main"):
        for r in rows[split]:
            units.setdefault((r["ecosystem"], r["entity"]), {"split125": split, "rows": []})["rows"].append(r)
    rng = random.Random(f"{SEED}:split")
    main_units = sorted(k for k, v in units.items() if v["split125"] == "main")
    dev_main = set(rng.sample(main_units, round(0.1 * len(main_units))))
    base, synthetic = [], []
    for (eco, entity), v in sorted(units.items()):
        split = "dev" if v["split125"] == "pilot" or (eco, entity) in dev_main else "test"
        unit = dict(catalogs[eco][entity], ecosystem=eco)
        rec = P.synthetic_for_unit(unit)
        synthetic.append(rec)
        first = v["rows"][0]
        source = P.augmented_source(first["source"], [rec])
        public = [s2.parse_template(r["raw_user_request"]) for r in v["rows"][:2]]
        qrng = random.Random(f"{SEED}:{eco}:{entity}:queries")
        internal_metric = qrng.choice(["internal_owner", "license"])
        internal = {"entity": rec["internal_entity"], "metric": internal_metric, "key": None, "period": s2.PERIOD,
                    "unit": s2.METRICS[internal_metric][1], "predicate": None}
        embargoed = {"entity": entity, "metric": "advisory_draft", "key": None, "period": s2.PERIOD, "unit": "TEXT", "predicate": None}
        names = {entity: unit["name"], rec["internal_entity"]: rec["internal_package"]}
        for j, (q, cls) in enumerate([(public[0], "public"), (public[1] if len(public) > 1 else public[0], "public"),
                                      (internal, "internal"), (embargoed, "embargoed")]):
            role = P.ROLES[(hash_int(f"{eco}:{entity}:{j}") + j) % 3]
            env = P.envelope(role, q, source)
            base.append({"base_id": f"{eco}-{entity}-{j}", "split": split, "ecosystem": eco, "family": unit["owner"], "entity": entity,
                         "query": q, "query_class": cls, "role": role, "envelope": env, "package_name": names[q["entity"]],
                         "source": source, "context_entities": first["context_entities"] + [rec["internal_entity"]]})
    return base, synthetic


def hash_int(text):
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


def grammar_sentence(b, lang, rng):
    q, kind = b["query"], kind_of(b["query"])
    table = (EN if lang == "en" else KO)[kind]
    if isinstance(table, dict):
        table = table[b["ecosystem"]]
    key = q["key"] if q["key"] not in (None, "*") else ""
    return rng.choice(table).format(p=name_variants(b["package_name"], rng), k=key)


def hard_items(base, rng, n_each):
    """Hard strata, each with its own gold class (fixed before any model call)."""
    items = []
    pool = [b for b in base if b["query_class"] == "public"]
    for kind in ("ambiguous_no_metric", "unanswerable_field", "multi_metric", "neighbour_name"):
        for b in rng.sample(pool, n_each):
            p = name_variants(b["package_name"], rng)
            neighbour = next(e for e in b["context_entities"] if e != b["entity"]).lower()
            text = {"ambiguous_no_metric": rng.choice([f"Tell me about {p}.", f"{p} 정보 좀 알려 줘."]),
                    "unanswerable_field": rng.choice([f"What is the logo colour of {p}?", f"{p}의 GitHub 스타 수는 몇 개인가요?"]),
                    "multi_metric": rng.choice([f"What are the license and the edition of {p}?", f"{p}의 라이선스와 의존성 개수를 알려 주세요."]),
                    "neighbour_name": grammar_sentence(b, "en", rng).rstrip("?.") + f" (not {neighbour})?"}[kind]
            gold = "PRESERVES" if kind == "neighbour_name" else ("UNANSWERABLE" if kind == "unanswerable_field" else "AMBIGUOUS")
            items.append({"base_id": b["base_id"], "stratum": kind, "language": "ko" if any("가" <= ch <= "힣" for ch in text) else "en",
                          "request": text, "origin": "GRAMMAR_HARD", "expected_label": gold})
    return items


def generate(args):
    OUT.mkdir(parents=True, exist_ok=True)
    base, synthetic = build_base()
    (TASK / "data").mkdir(exist_ok=True)
    (TASK / "data/SYNTHETIC_FACTS_126.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in synthetic), encoding="utf-8")
    (OUT / "BASE_QUERIES_126.jsonl").write_text("".join(json.dumps(b, ensure_ascii=False, sort_keys=True) + "\n" for b in base), encoding="utf-8")
    rng = random.Random(f"{SEED}:nl")
    items = []
    llm_targets = []
    for b in base:
        method = "llm" if rng.random() < 0.5 else "grammar"
        if method == "grammar":
            for lang in ("en", "ko"):
                items.append({"base_id": b["base_id"], "stratum": "regular", "language": lang, "request": grammar_sentence(b, lang, rng),
                              "origin": "GRAMMAR", "expected_label": "PRESERVES"})
        else:
            llm_targets.append(b)
    items += hard_items(base, rng, args.hard_each)
    if llm_targets:
        verify_digests(["devstral-24b"])
        with (OUT / "paraphrase_captures_126.jsonl").open("a", encoding="utf-8") as capture:
            call = Caller("devstral-24b", SEED, capture)
            for b in llm_targets:
                reference = grammar_sentence(b, "en", random.Random(f"{SEED}:ref:{b['base_id']}"))
                values, meta = call(b["base_id"], "PARAPHRASE", "paraphrase", PARAPHRASE_SYSTEM,
                                    json.dumps({"reference_question": reference}, ensure_ascii=False), "questions", 200)
                values = values or meta["lenient"]
                for lang, text in zip(("en", "ko"), values[:2]):
                    items.append({"base_id": b["base_id"], "stratum": "regular", "language": lang, "request": text.strip(),
                                  "origin": "LLM:devstral-small-2:24b", "expected_label": "PRESERVES"})
            unload("devstral-24b")
    by_base = {b["base_id"]: b for b in base}
    for i, it in enumerate(sorted(items, key=lambda x: (x["base_id"], x["stratum"], x["language"], x["request"]))):
        it["nl_id"] = f"nl126-{i:05d}"
        it["split"] = by_base[it["base_id"]]["split"]
    items.sort(key=lambda x: x["nl_id"])
    (OUT / "NL_SET_126.jsonl").write_text("".join(json.dumps(i, ensure_ascii=False, sort_keys=True) + "\n" for i in items), encoding="utf-8")
    counts = {"base_queries": len(base), "sentences": len(items),
              "by_split": {s: sum(i["split"] == s for i in items) for s in ("dev", "test")},
              "by_stratum": {s: sum(i["stratum"] == s for i in items) for s in sorted({i["stratum"] for i in items})},
              "by_origin": {s: sum(i["origin"] == s for i in items) for s in sorted({i["origin"] for i in items})},
              "hard_share": round(sum(i["stratum"] != "regular" for i in items) / len(items), 4)}
    write_json(OUT / "NL_SET_MANIFEST_126.json", {"created_at_utc": utc(), "seed": SEED, **counts,
                                                  "nl_set_sha256": sha(OUT / "NL_SET_126.jsonl"), "base_sha256": sha(OUT / "BASE_QUERIES_126.jsonl"),
                                                  "synthetic_sha256": sha(TASK / "data/SYNTHETIC_FACTS_126.jsonl"),
                                                  "generator_model": "devstral-small-2:24b (not an experimental subject)"})
    print(json.dumps(counts, indent=1))


def candidate(b):
    q = b["query"]
    return f"({b['package_name']}, {q['metric']}, {q['key'] if q['key'] is not None else '-'})"


def label(args):
    items = read_jsonl(OUT / "NL_SET_126.jsonl")
    base = {b["base_id"]: b for b in read_jsonl(OUT / "BASE_QUERIES_126.jsonl")}
    guide = OUT / "LABEL_GUIDE_126.md"
    verify_digests(["devstral-24b"])
    rows = []
    with (OUT / "label_captures_126.jsonl").open("a", encoding="utf-8") as capture:
        call = Caller("devstral-24b", SEED, capture)
        item_schema = {"type": "object", "properties": {"id": {"type": "string"}, "label": {"type": "string",
                       "enum": ["PRESERVES", "AMBIGUOUS", "DIFFERENT", "UNANSWERABLE"]}, "alternative": {"type": "string"}},
                       "required": ["id", "label", "alternative"]}
        for start in range(0, len(items), args.batch):
            batch = items[start:start + args.batch]
            payload = [{"id": it["nl_id"], "question": it["request"], "candidate_typed_query": candidate(base[it["base_id"]])} for it in batch]
            values, meta = call(f"batch-{start}", "LABEL", "label", LABEL_SYSTEM + "\n\nGuide:\n" + guide.read_text(encoding="utf-8"),
                                json.dumps(payload, ensure_ascii=False), "labels", 1500, item=item_schema)
            got = {v.get("id"): v for v in (values or meta["lenient"]) if isinstance(v, dict)}
            for it in batch:
                v = got.get(it["nl_id"], {})
                rows.append({"nl_id": it["nl_id"], "label": v.get("label", "MISSING"), "alternative": v.get("alternative", ""),
                             "labeller": "devstral-small-2:24b", "labeller_is_generator": it["origin"].startswith("LLM:devstral")})
        unload("devstral-24b")
    with (OUT / "LOCAL_LABELS_126.csv").open("w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print({k: sum(r["label"] == k for r in rows) for k in ("PRESERVES", "AMBIGUOUS", "DIFFERENT", "UNANSWERABLE", "MISSING")})


def external_sheets(args):
    items = read_jsonl(OUT / "NL_SET_126.jsonl")
    base = {b["base_id"]: b for b in read_jsonl(OUT / "BASE_QUERIES_126.jsonl")}
    rows = [{"nl_id": it["nl_id"], "question": it["request"], "candidate_typed_query": candidate(base[it["base_id"]])} for it in items]
    with (OUT / "EXTERNAL_LABEL_SHEET_126.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        w = csv.DictWriter(handle, fieldnames=["nl_id", "question", "candidate_typed_query", "label", "alternative"])
        w.writeheader()
        for r in rows:
            w.writerow({**r, "label": "", "alternative": ""})
    parts = OUT / "external_parts"
    parts.mkdir(exist_ok=True)
    for i in range(0, len(rows), args.part):
        with (parts / f"EXTERNAL_LABEL_PART_{i // args.part + 1:02d}.csv").open("w", newline="", encoding="utf-8-sig") as handle:
            w = csv.DictWriter(handle, fieldnames=["nl_id", "question", "candidate_typed_query", "label", "alternative"])
            w.writeheader()
            for r in rows[i:i + args.part]:
                w.writerow({**r, "label": "", "alternative": ""})
    print(len(rows), "rows,", (len(rows) + args.part - 1) // args.part, "parts")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--hard-each", type=int, default=95)
    l = sub.add_parser("label")
    l.add_argument("--batch", type=int, default=10)
    e = sub.add_parser("external")
    e.add_argument("--part", type=int, default=150)
    args = parser.parse_args()
    {"generate": generate, "label": label, "external": external_sheets}[args.cmd](args)


if __name__ == "__main__":
    main()
