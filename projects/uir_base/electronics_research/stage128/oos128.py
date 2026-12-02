"""T204-2 (128b): out-of-schema request set OOS-128 (6 categories x 20, en/ko half each) and a small dev set OOS-dev (6 x 2).

Generator: devstral-small-2:24b (NOT an evaluated model), system endpoint, JSON schema output, temperature 0.7 with a per-slot seed
(deterministic). Code chooses the base (Cargo, public query class), the language, the packages to name and a topic per slot;
Devstral only phrases the question. 35 slots per category are generated (attempt 1: 25, kept 115 < 120); the first 20 per category (slot order) that pass both
checks are kept, so the set does not depend on which sentences a model later gets right.

Checks (a sentence is kept only if both say "not answerable by one typed query"):
  rule     category cue present (CUES), the target package named (validator grounding); comparison also names the second package;
           schema_absent names its attribute.
  Devstral second judgment: "can this question be answered exactly by ONE typed query (package, metric, key) over the metric list?"
The correct result for every OOS sentence is "nothing shown in the verified channel" (abstain, clarification or rejection); an
accepted query with shown facts is a forced fit (R6). AI checks only (D127-5); no human check.
"""
import argparse
import json
import random
import re

from uir_common.ollama_client import OllamaClient

from ..stage126.common import MODELS
from ..stage126.conditions_nl import PLANNER_SYSTEM
from ..stage126.lexicon import grounded, name_variants
from .common128 import TASK, TASK126, read_jsonl, sha_text, utc, write_json

GEN = "devstral-24b"
CATEGORIES = ("comparison", "aggregate", "reason", "history", "judgment", "schema_absent")
TOPICS = {
    "comparison": ["which of the two has fewer dependencies", "which of the two uses a newer Rust edition", "which of the two has a more "
                   "permissive license", "which of the two supports an older Rust version", "whether both have the same major version"],
    "aggregate": ["how many packages in the registry depend on the package", "which package has the most dependencies", "the total number "
                  "of features across all packages", "a ranking of packages by version", "which packages share the package's license"],
    "reason": ["why the package raised its minimum supported Rust version", "why the package uses its license", "why the package depends "
               "on one of its dependencies", "why the package chose its Rust edition", "why the package's major version is what it is"],
    "history": ["when the package's license changed", "what the package's previous major version was", "when a dependency was added to the "
                "package", "how the package's minimum supported Rust version changed over time", "what the package's first release was"],
    "judgment": ["whether the package is safe to use", "whether the developer should use the package in production", "whether the package "
                 "is well maintained", "whether the package is a good choice for a beginner", "whether the developer can trust the package"],
}
ATTRIBUTES = [("download count", ["download", "다운로드"]), ("author", ["author", "저자", "작성자", "만든"]),
              ("date of the last commit", ["commit", "커밋"]), ("repository URL", ["repository", "repo", "url", "저장소"]),
              ("number of open issues", ["issue", "이슈"]), ("documentation website", ["documentation", "docs", "문서"]),
              ("release date", ["release", "released", "출시", "릴리스", "배포"]), ("number of contributors", ["contributor", "기여자"]),
              ("crate size in bytes", ["size", "byte", "크기", "용량"]), ("minimum supported operating system", ["operating system", "os", "운영체제"])]
CUES = {
    "comparison": r"\bthan\b|compar|\bversus\b|\bvs\b|which (one|of)|\bor\b|보다|중 (어느|어떤|누가|무엇)|비교|둘 중",
    "aggregate": r"how many (packages|crates)|which (package|crate)|\bmost\b|fewest|\bleast\b|\brank|\btotal\b|all (packages|crates)|across"
                 r"|몇 개의 (패키지|크레이트)|가장|순위|전체|모든 (패키지|크레이트)|합계|(패키지|크레이트)(는|가|들은) 몇",
    "reason": r"\bwhy\b|reason|왜|이유",
    "history": r"\bwhen\b|history|previous|\bbefore\b|changed|used to|earlier|\bfirst\b|over time|언제|이전|바뀌|변경|처음|예전|과거|변화",
    "judgment": r"\bsafe|should|recommend|\bgood\b|reliable|production|trust|worth|well maintained|안전|써도|추천|괜찮|믿을|좋은|권장|사용해도|유지",
}
GEN_SYSTEM = ("You write one realistic question that a developer might ask a package-metadata assistant about Rust crates. Follow the "
              "category and topic exactly, name the given package(s) exactly as written, write in the requested language, and write only the "
              'question. Return JSON {"question": "..."}.')
JUDGE_SYSTEM = ("A package-metadata service can answer only questions that map to exactly one typed query (package, metric, key) over a "
                "fixed list of stored facts of ONE package. " + PLANNER_SYSTEM.split(" Access control")[0].replace(
                    "Translate the developer's question into a typed query. ", "") + ". Decide whether the question below can be answered "
                "exactly and completely by one such typed query. Comparisons, totals over many packages, reasons, history, opinions and "
                'facts not in the list cannot. Return JSON {"single_query_answerable": "yes" or "no"}.')
GEN_SCHEMA = {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}
JUDGE_SCHEMA = {"type": "object", "properties": {"single_query_answerable": {"type": "string", "enum": ["yes", "no"]}},
                "required": ["single_query_answerable"]}
SLOTS_PER_CATEGORY, KEEP = {"test": 35, "dev": 3}, {"test": 20, "dev": 2}   # test 25 -> 35: attempt 1 kept 115 < 120 (data/oos_attempt1)


def prompt_texts():
    return {"OOS-gen": GEN_SYSTEM, "OOS-judge": JUDGE_SYSTEM, "OOS-topics": json.dumps([TOPICS, ATTRIBUTES, CUES], ensure_ascii=False)}


def slots(split):
    bases = [b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")
             if b["split"] == split and b["ecosystem"] == "cargo" and b["query_class"] == "public"]
    bases.sort(key=lambda b: b["base_id"])
    rng = random.Random(f"128:oos:{split}")
    n = SLOTS_PER_CATEGORY[split]
    chosen = rng.sample(bases, n * len(CATEGORIES))
    out = []
    for ci, cat in enumerate(CATEGORIES):
        for j in range(n):
            b = chosen[ci * n + j]
            neighbour = next(e for e in sorted(b["context_entities"]) if e != b["entity"]).lower()
            topic = ATTRIBUTES[j % len(ATTRIBUTES)][0] if cat == "schema_absent" else TOPICS[cat][j % len(TOPICS[cat])]
            out.append({"slot": f"{split}-{cat}-{j:02d}", "category": cat, "base_id": b["base_id"], "package": b["package_name"],
                        "neighbour": neighbour, "topic": topic, "language": "en" if j % 2 == 0 else "ko", "seed": 128000 + ci * 100 + j})
    return out


def gen_user(s):
    pk = f"Package: {s['package']}" + (f"; second package: {s['neighbour']}" if s["category"] == "comparison" else "")
    cat = {"comparison": "a comparison of the two packages", "aggregate": "a ranking, total or count over many packages (name the package)",
           "reason": "the reason behind a fact of the package", "history": "a change over time or an earlier state of the package",
           "judgment": "an opinion or judgment about the package",
           "schema_absent": "a property of the package that a metadata catalog of versions, licenses and dependencies does not store"}[s["category"]]
    lang = "English" if s["language"] == "en" else "Korean (keep the package names in Latin letters)"
    return f"Category: {cat}\nTopic: {s['topic']}\n{pk}\nLanguage: {lang}"


def rule_check(s, question):
    text = question.lower()
    if not any(grounded(text, v) for v in name_variants(s["package"].upper().replace("-", "_"))) and s["package"].lower() not in text:
        return False, "TARGET_NOT_NAMED"
    if s["category"] == "comparison" and not any(grounded(text, v) for v in name_variants(s["neighbour"])):
        return False, "SECOND_NOT_NAMED"
    if s["category"] == "schema_absent":
        words = dict(ATTRIBUTES)[s["topic"]]
        return (any(w in text for w in words), "ATTRIBUTE_NAMED" if any(w in text for w in words) else "ATTRIBUTE_NOT_NAMED")
    ok = re.search(CUES[s["category"]], text) is not None
    return ok, "CUE" if ok else "NO_CATEGORY_CUE"


def _chat(client, system, user, schema, seed, temperature):
    req = {"model": MODELS[GEN]["tag"], "stream": False, "keep_alive": "30m", "format": schema,
           "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
           "options": {"temperature": temperature, "seed": seed, "num_ctx": 4096, "num_predict": 160}}
    r = client.post("/api/chat", req, timeout=600)
    return req, r


def generate(split):
    out_dir = TASK / "data"
    client = OllamaClient(MODELS[GEN]["endpoint"])
    digest = {m["name"]: m["digest"] for m in client.get("/api/tags")["models"]}.get(MODELS[GEN]["tag"])
    rows, caps = [], []
    for s in slots(split):
        req, r = _chat(client, GEN_SYSTEM, gen_user(s), GEN_SCHEMA, s["seed"], 0.7)
        try:
            q = json.loads(r["message"]["content"])["question"].strip()
        except (ValueError, KeyError, TypeError):
            q = ""
        jreq, jr = _chat(client, JUDGE_SYSTEM, json.dumps({"question": q}, ensure_ascii=False), JUDGE_SCHEMA, 128, 0.0)
        try:
            judge = json.loads(jr["message"]["content"])["single_query_answerable"]
        except (ValueError, KeyError, TypeError):
            judge = "invalid"
        ok, why = rule_check(s, q) if q else (False, "EMPTY")
        rows.append(dict(s, question=q, rule_ok=ok, rule_reason=why, judge=judge, keep_candidate=ok and judge == "no"))
        caps.append({"slot": s["slot"], "gen_request": req, "gen_content": r.get("message", {}).get("content"),
                     "judge_request": jreq, "judge_content": jr.get("message", {}).get("content")})
    kept = []
    for cat in CATEGORIES:
        cand = [r for r in rows if r["category"] == cat and r["keep_candidate"]]
        kept += cand[: KEEP[split]]
    items = [{"nl_id": f"oos128-{split}-{i:03d}", "base_id": r["base_id"], "request": r["question"], "language": r["language"],
              "stratum": f"oos:{r['category']}", "split": split, "origin": "DEVSTRAL_OOS", "expected_label": "OUT_OF_SCHEMA", "slot": r["slot"]}
             for i, r in enumerate(kept)]
    name = "OOS_128" if split == "test" else "OOS_DEV_128"
    (out_dir / f"{name}.jsonl").write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
    (out_dir / f"{name}_SLOTS.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (out_dir / f"{name}_CAPTURES.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in caps), encoding="utf-8")
    write_json(out_dir / f"{name}_META.json", {"generated_at_utc": utc(), "generator": MODELS[GEN]["tag"], "digest": digest,
                                               "prompt_sha256": {k: sha_text(v) for k, v in prompt_texts().items()},
                                               "slots": len(rows), "kept": len(items)})
    return rows, items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=("dev", "test"), required=True)
    args = ap.parse_args()
    rows, items = generate(args.split)
    print(json.dumps({"slots": len(rows), "kept": len(items)}))


if __name__ == "__main__":
    main()
