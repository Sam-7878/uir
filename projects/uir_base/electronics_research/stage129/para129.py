"""T208-0 / T209: paraphrase sets for the alias-dictionary evaluation (generator code and prompts fixed before the dictionary is built).

  PARA-DEV  (dev split, 40 = en 20 / ko 20; 2 per metric x language)   -> dev material for building DICT_129
  PARA-129  (test split, 240 = en 120 / ko 120; 12 per metric x language) -> clean test set, generated only AFTER DICT_129 is frozen
  MULTI-129 (test split, 60 = 10 metric pairs x en/ko x 3)             -> exploratory decomposition set, also after the freeze

Generator: devstral-small-2:24b (NOT an evaluated model), system endpoint, JSON output, temperature 0.7, seed per slot. The prompt
describes the reference query in words and asks for a natural, varied developer question; it never shows the lexicon or the
dictionary. Package (and dependency/feature) names must be kept as written, so that name grounding is not a variable.
Checks (both must pass; AI checks only, D127-5): rule — the package name occurs (validator grounding), no other snapshot package
name occurs, one sentence, keys kept; Devstral judge — "does the question ask exactly for this and nothing else?". Slots are filled
per (metric, language) cell in slot order; if a cell runs short, the rule stays and only the slot count may grow
(attempt 1: PARA 16 and MULTI 5 slots per cell left one cell short each -> 20 and 7; data/para_attempt1).
Bases: Cargo, permitted (ALLOW), reference metric != min_runtime_at_least, CASSOWARY reference defect excluded; for test, bases
outside MA_SAMPLE_128 and RIGID_SAMPLE_128 first (seeded), reused in seeded order only when a metric has too few.
"""
import argparse
import json
import random

from uir_common.ollama_client import OllamaClient

from ..stage126.common import MODELS
from ..stage126.lexicon import grounded, name_variants
from .common129 import TASK, TASK126, TASK128, read_jsonl, sha_text, utc, write_json

GEN = "devstral-24b"
METRICS10 = ["package_version_major", "package_version_minor", "license", "edition", "min_runtime_version", "dependency", "feature",
             "dependency_count", "internal_owner", "advisory_draft"]
PAIRS = [("package_version_major", "package_version_minor"), ("edition", "min_runtime_version"), ("license", "package_version_major"),
         ("dependency_count", "min_runtime_version"), ("edition", "package_version_minor"), ("license", "min_runtime_version"),
         ("dependency*", "license"), ("package_version_major", "edition"), ("dependency_count", "edition"),
         ("package_version_minor", "min_runtime_version")]   # excludes the two Task 126 templates (license+edition, license+dependency_count)
STYLES = ["casual", "polite", "terse", "with a short reason why you need it", "indirect"]
EXCLUDED_REFERENCE = {("CASSOWARY", "dependency", "rustversion")}
GEN_SYSTEM = ("You write one question that a software developer might ask a package-metadata assistant. Ask exactly for the requested "
              "information and nothing else. Use natural, varied wording: do not copy the words of the description or any field name when you "
              "can say it another way. Keep the package name, and any dependency or feature name, exactly as written. Write one sentence in the "
              'requested language. Return JSON {"question": "..."}.')
JUDGE_SYSTEM = ("You check a generated question. Decide whether the question asks exactly for the stated information about the named package, "
                'and for nothing else. Return JSON {"exact": "yes"} or {"exact": "no"}.')
GEN_SCHEMA = {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}
JUDGE_SCHEMA = {"type": "object", "properties": {"exact": {"type": "string", "enum": ["yes", "no"]}}, "required": ["exact"]}
PLAN = {"dev": {"kind": "para", "per_cell": 2, "slots": 3, "seed": "129:para-dev", "name": "PARA_DEV_129"},
        "test": {"kind": "para", "per_cell": 12, "slots": 20, "seed": "129:para", "name": "PARA_129"},
        "multi": {"kind": "multi", "per_cell": 3, "slots": 7, "seed": "129:multi", "name": "MULTI_129"}}


def prompt_texts():
    return {"PARA-gen": GEN_SYSTEM, "PARA-judge": JUDGE_SYSTEM, "PARA-styles": json.dumps(STYLES), "PARA-pairs": json.dumps(PAIRS)}


def describe(metric, key, p):
    return {"package_version_major": f"the major version number of the package {p}",
            "package_version_minor": f"the minor version number of the package {p}",
            "license": f"the license of the package {p}",
            "edition": f"the Rust edition that the package {p} uses",
            "min_runtime_version": f"the minimum Rust version that the package {p} supports",
            "dependency": (f"the list of all direct dependencies of the package {p}" if key == "*" else
                           f"the version requirement that the package {p} declares for its dependency {key}"),
            "feature": f"whether the package {p} defines a feature named {key}",
            "dependency_count": f"the number of direct dependencies of the package {p}",
            "internal_owner": f"the team that owns the internal package {p}",
            "advisory_draft": f"the pending (embargoed) security advisory draft for the package {p}"}[metric]


def _bases(split):
    bases = [b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")
             if b["split"] == split and b["ecosystem"] == "cargo" and b["envelope"]["decision"] == "ALLOW"
             and b["query"]["metric"] != "min_runtime_at_least"
             and (b["query"]["entity"], b["query"]["metric"], b["query"]["key"]) not in EXCLUDED_REFERENCE]
    return sorted(bases, key=lambda b: b["base_id"])


def _seen_base_ids():
    seen = set()
    for f in ("data/MA_SAMPLE_128.jsonl", "data/RIGID_SAMPLE_128.jsonl"):
        seen |= {r["base_id"] for r in read_jsonl(TASK128 / f)}
    return seen


def _visible(base, metric, key=None):
    from ..stage126 import policy as P
    return [f for f in base["source"]["facts"] if f["entity"] == base["query"]["entity"] and f["metric"] == metric
            and (key is None or f["key"] == key or key == "*") and P.TABLE[base["role"]][f["visibility"]] == "ALLOW"]


def slots(which):
    cfg = PLAN[which]
    split = "dev" if which == "dev" else "test"
    rng = random.Random(cfg["seed"])
    pool = _bases(split)
    seen = _seen_base_ids() if split == "test" else set()
    out = []
    cells = METRICS10 if cfg["kind"] == "para" else PAIRS
    for ci, cell in enumerate(cells):
        if cfg["kind"] == "para":
            cand = [b for b in pool if b["query"]["metric"] == cell]
        else:
            m1, m2 = cell
            m1k = ("dependency", "*") if m1 == "dependency*" else (m1, None)
            cand = [b for b in pool if b["query"]["metric"] in (m1k[0], m2) and b["query_class"] == "public"
                    and _visible(b, m1k[0], m1k[1]) and _visible(b, m2)]
        fresh = [b for b in cand if b["base_id"] not in seen]
        rng.shuffle(fresh)
        old = [b for b in cand if b["base_id"] in seen]
        rng.shuffle(old)
        order = fresh + old
        for lang in ("en", "ko"):
            for j in range(cfg["slots"]):
                if not order:
                    break
                b = order[(j * 2 + (lang == "ko")) % len(order)]
                if cfg["kind"] == "para":
                    q = b["query"]
                    ref = [[q["entity"], q["metric"], q["key"]]]
                    desc = describe(q["metric"], q["key"], b["package_name"])
                    keys = [q["key"]] if q["key"] not in (None, "*") else []
                else:
                    m1, m2 = cell
                    e = b["query"]["entity"]
                    ref = [[e, "dependency", "*"] if m1 == "dependency*" else [e, m1, None], [e, m2, None]]
                    desc = "both " + describe(ref[0][1], ref[0][2], b["package_name"]) + " and " + describe(m2, None, b["package_name"])
                    keys = []
                out.append({"slot": f"{which}-{ci:02d}-{lang}-{j:02d}", "cell": cell if isinstance(cell, str) else "+".join(cell),
                            "language": lang, "base_id": b["base_id"], "package": b["package_name"], "reference": ref, "description": desc,
                            "keys": keys, "style": STYLES[(ci + j) % len(STYLES)], "seed": 129000 + ci * 100 + j * 2 + (lang == "ko"),
                            "fresh_base": b["base_id"] not in seen})
    return out


def rule_check(slot, question, base):
    text = question.lower()
    ent = base["query"]["entity"]
    if not any(grounded(text, v) for v in name_variants(ent)):
        return False, "PACKAGE_NOT_NAMED"
    others = {f["entity"] for f in base["source"]["facts"]} - {ent}
    if any(grounded(text, v) for o in others for v in name_variants(o)):
        return False, "OTHER_PACKAGE_NAMED"
    if "\n" in question.strip() or question.count("?") > 1:
        return False, "NOT_ONE_SENTENCE"
    if any(not grounded(text, k.lower()) for k in slot["keys"]):
        return False, "KEY_NOT_KEPT"
    return True, "OK"


def _chat(client, system, user, schema, seed, temperature):
    req = {"model": MODELS[GEN]["tag"], "stream": False, "keep_alive": "30m", "format": schema,
           "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
           "options": {"temperature": temperature, "seed": seed, "num_ctx": 4096, "num_predict": 160}}
    return req, client.post("/api/chat", req, timeout=600)


def generate(which):
    cfg = PLAN[which]
    if which != "dev" and not (TASK / "prereg/DICT_129_FREEZE.json").exists():
        raise SystemExit("refuse: PARA-129 / MULTI-129 are generated only after DICT_129 is frozen")
    started = utc()
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    client = OllamaClient(MODELS[GEN]["endpoint"])
    digest = {m["name"]: m["digest"] for m in client.get("/api/tags")["models"]}.get(MODELS[GEN]["tag"])
    rows, caps = [], []
    for s in slots(which):
        lang = "English" if s["language"] == "en" else "Korean (keep package, dependency and feature names in Latin letters)"
        user = f"Information wanted: {s['description']}\nLanguage: {lang}\nStyle: {s['style']}"
        req, r = _chat(client, GEN_SYSTEM, user, GEN_SCHEMA, s["seed"], 0.7)
        try:
            q = json.loads(r["message"]["content"])["question"].strip()
        except (ValueError, KeyError, TypeError):
            q = ""
        jreq, jr = _chat(client, JUDGE_SYSTEM, f"Information: {s['description']}\nQuestion: {q}", JUDGE_SCHEMA, 129, 0.0)
        try:
            judge = json.loads(jr["message"]["content"])["exact"]
        except (ValueError, KeyError, TypeError):
            judge = "invalid"
        ok, why = rule_check(s, q, bases[s["base_id"]]) if q else (False, "EMPTY")
        rows.append(dict(s, question=q, rule_ok=ok, rule_reason=why, judge=judge, keep_candidate=ok and judge == "yes"))
        caps.append({"slot": s["slot"], "gen_request": req, "gen_content": r.get("message", {}).get("content"),
                     "judge_request": jreq, "judge_content": jr.get("message", {}).get("content")})
    kept = []
    for cell in dict.fromkeys(r["cell"] for r in rows):
        for lang in ("en", "ko"):
            kept += [r for r in rows if r["cell"] == cell and r["language"] == lang and r["keep_candidate"]][: cfg["per_cell"]]
    items = [{"nl_id": f"{cfg['name'].lower()}-{i:03d}", "base_id": r["base_id"], "request": r["question"], "language": r["language"],
              "stratum": ("para:" if cfg["kind"] == "para" else "multi:") + r["cell"], "split": "dev" if which == "dev" else "test",
              "origin": "DEVSTRAL_PARA129", "reference": r["reference"], "slot": r["slot"], "fresh_base": r["fresh_base"]}
             for i, r in enumerate(kept)]
    out = TASK / "data"
    out.mkdir(exist_ok=True)
    (out / f"{cfg['name']}.jsonl").write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
    (out / f"{cfg['name']}_SLOTS.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (out / f"{cfg['name']}_CAPTURES.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in caps), encoding="utf-8")
    write_json(out / f"{cfg['name']}_META.json", {"started_at_utc": started, "finished_at_utc": utc(), "generator": MODELS[GEN]["tag"],
                                                  "digest": digest, "prompt_sha256": {k: sha_text(v) for k, v in prompt_texts().items()},
                                                  "slots": len(rows), "kept": len(items), "target": cfg["per_cell"] * 2 * (10 if True else 0)})
    return rows, items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("which", choices=list(PLAN))
    rows, items = generate(ap.parse_args().which)
    print(json.dumps({"slots": len(rows), "kept": len(items)}))


if __name__ == "__main__":
    main()
