"""T208: build DICT_129 from dev material only (deterministic; review §5, work order T208).

Allowed inputs: lexicon-126 cues, schema/type terms (metric field names and the planner prompt's metric descriptions), dev sentences
(Task 126 NL dev split incl. paraphrases, PARA-DEV), Devstral candidate words (concept definitions only). No test sentence, capture or
result file is read.

Steps
  1. candidates: lexicon cues; schema terms; Devstral candidates that at least one dev sentence of the same metric uses; word n-grams
     (1-2) mined from dev sentences of one metric that occur in >= 2 of them and contain a word of that metric's other candidates; a trailing Korean particle is stripped; a fragment
     of an existing candidate term and unigrams under 4 characters are skipped.
     Excluded: digits, package names, key values, terms shorter than 3 characters (except lexicon cues).
  2. classification (the one rule): a term that dev sentences use for one metric only -> leaf of that metric; a term used for several
     metrics -> the parent they share (dropped if they do not share one). Lexicon/schema terms with no dev use -> leaf of their metric.
     For vocabulary only, min_runtime_at_least sentences count as min_runtime_version (a predicate over the same quantity; its own leaf
     terms are the threshold words).
  3. size cap: <= 12 terms per concept and language, in priority lexicon > schema > Devstral > mined, then by dev use; a term that
     contains an already chosen term of the same concept adds nothing and is skipped.
  4. safety on dev: every dev hard / OOS-dev request that V1 accepts and V0 does not -> the leaf term that let it pass moves to the parent
     (repeat until none).
Outputs: resources/DICT_129.yaml, design/DICT_129_DEV_REPORT.md, analysis/DICT_DEV_129.json.
"""
import json
import re
from collections import Counter, defaultdict

import yaml

from ..stage126.conditions_nl import PLANNER_SYSTEM
from ..stage126.lexicon import METRIC_CUES, grounded, name_variants
from .common129 import TASK, TASK126, TASK128, read_jsonl, sha, sha_text, utc, write_json

PARENTS = {"P.VERSION": ["package_version_major", "package_version_minor", "min_runtime_version", "min_runtime_at_least", "edition"],
           "P.DEPENDENCY": ["dependency", "dependency_count"], "P.SECURITY": ["advisory_draft"], "P.OWNERSHIP": ["internal_owner"],
           "P.METADATA": ["license", "feature"]}
PARENT_OF = {m: p for p, ms in PARENTS.items() for m in ms}
SCHEMA_TERMS = {   # metric field names and the planner prompt's metric descriptions (PLANNER_SYSTEM)
    "package_version_major": ["major"], "package_version_minor": ["minor"], "license": ["license"], "edition": ["edition"],
    "min_runtime_version": ["msrv", "minimum python"], "dependency": ["dependency", "dependencies"], "feature": ["feature"],
    "dependency_count": ["dependency count"], "min_runtime_at_least": ["version threshold"], "internal_owner": ["owning team"],
    "advisory_draft": ["security advisory draft", "advisory draft"]}
CAP = 12
VOCAB_METRIC = {"min_runtime_at_least": "min_runtime_version"}
PRIORITY = {"lexicon126": 0, "schema_doc": 1, "devstral": 2, "dev": 3}
TOKEN = re.compile(r"[^\s?.,!:;()\"'“”‘’`]+")


JOSA = ("으로", "에서", "에게", "은", "는", "이", "가", "을", "를", "의", "에", "와", "과", "도", "로", "요")


def strip_josa(g):
    """Drop one Korean particle from the end of the last token (so a mined phrase matches its other inflections)."""
    if not g or not any("가" <= ch <= "힣" for ch in g):
        return g
    for j in JOSA:
        if g.endswith(j) and len(g) > len(j) + 1 and not g.endswith(" " + j):
            return g[: -len(j)]
    return g


def is_ko(term):
    return any("가" <= ch <= "힣" for ch in term)


def dev_sentences():
    """(nl_id, text, metric) for dev sentences with one reference query: Task 126 dev regular/neighbour items and PARA-DEV."""
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    out = []
    for i in read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl"):
        if i["split"] == "dev" and i["stratum"] in ("regular", "neighbour_name"):
            out.append((i["nl_id"], i["request"].lower(), bases[i["base_id"]]["query"]["metric"]))
    for i in read_jsonl(TASK / "data/PARA_DEV_129.jsonl"):
        out.append((i["nl_id"], i["request"].lower(), i["reference"][0][1]))
    return out, bases


def forbidden_names(bases):
    names, keys = set(), set()
    for b in bases.values():
        for f in b["source"]["facts"]:
            names |= name_variants(f["entity"])
            if f["key"] and len(f["key"]) >= 3:
                keys.add(f["key"].lower())
        names.add(b["package_name"].lower())
    return names, keys


def build():
    sents, bases = dev_sentences()
    names, keys = forbidden_names(bases)
    cands = json.loads((TASK / "data/DICT_CANDIDATES_129.json").read_text())
    by_metric_sents, true_metric_sents = defaultdict(list), defaultdict(list)
    for nl, text, m in sents:
        by_metric_sents[VOCAB_METRIC.get(m, m)].append((nl, text))
        true_metric_sents[m].append((nl, text))

    def uses(term, origins=None):
        """Dev metrics that use the term. At-least sentences count as min_runtime_version, except for the threshold words themselves."""
        t = term.lower()
        own = origins is not None and set(origins) == {"min_runtime_at_least"}
        return Counter(m if own else VOCAB_METRIC.get(m, m) for _, text, m in sents if t in text)

    def first_use(term, metric):
        t = term.lower()
        return next((nl for nl, text in by_metric_sents[metric] if t in text), None)

    def clean(term):
        t = term.lower().strip()
        if not t or re.search(r"\d", t):
            return None
        toks = t.split()
        if any(grounded(t, n) for n in names if len(n) >= 3) or any(tok in keys for tok in toks):
            return None
        return t

    pool = defaultdict(dict)   # term -> {origin metric -> [sources]}
    for m, cues in METRIC_CUES.items():
        for c in cues:
            pool[c.lower()].setdefault(m, []).append("lexicon126")
    for m, terms in SCHEMA_TERMS.items():
        for t in terms:
            pool[t].setdefault(m, []).append("schema_doc:" + sha_text(PLANNER_SYSTEM)[:12])
    dsha = cands["prompt_sha256"][:12]
    for m, v in cands["candidates"].items():
        for t in v.get("en", []) + v.get("ko", []):
            ct = clean(t)
            if ct and len(ct) >= 3 and uses(ct, [m]).get(m if m == "min_runtime_at_least" else VOCAB_METRIC.get(m, m), 0) > 0:
                pool[ct].setdefault(m, []).append("devstral:" + dsha)
    # mined n-grams
    cand_tokens = defaultdict(set)
    for t, origins in pool.items():
        for m in origins:
            cand_tokens[VOCAB_METRIC.get(m, m)] |= {tok for tok in t.split() if len(tok) >= 2}
    cand_terms = defaultdict(set)
    for t, origins in pool.items():
        for m in origins:
            cand_terms[m].add(t)
    for m, ss in true_metric_sents.items():
        grams = Counter()
        for _, text in ss:
            toks = TOKEN.findall(text)
            seen = set()
            for n in (1, 2):
                for i in range(len(toks) - n + 1):
                    g = strip_josa(" ".join(toks[i:i + n]))
                    if g and g in text and g not in seen:
                        seen.add(g)
            grams.update(seen)
        for g, k in grams.items():
            if k < 2 or len(g) < 3 or (" " not in g and len(g) < 4):
                continue
            cg = clean(g)
            if not cg or not any(tok in cg.split() or any(w.startswith(tok) for w in cg.split()) for tok in cand_tokens[m]):
                continue
            if any(cg in ct for ct in cand_terms[m]):
                continue   # a fragment of an existing candidate term adds nothing
            u = uses(cg, [m])
            if set(u) == {VOCAB_METRIC.get(m, m) if m != "min_runtime_at_least" else m}:
                pool[cg].setdefault(m, []).append("dev")
    # classification
    leaf, parent, dropped = defaultdict(list), defaultdict(list), []
    for t, origins in pool.items():
        u = uses(t, list(origins))
        lexicon = any("lexicon126" in s for s in origins.values())
        origin_metrics = set(origins) if set(origins) == {"min_runtime_at_least"} else {VOCAB_METRIC.get(m, m) for m in origins}
        src_best = min(PRIORITY[s.split(":")[0]] for ss in origins.values() for s in ss)
        rec = {"term": t, "dev_uses": dict(u), "origins": {m: sorted(set(s)) for m, s in origins.items()}, "priority": src_best}
        if not u:
            if len(origin_metrics) == 1:
                leaf[next(iter(origin_metrics))].append(rec)
            elif len({PARENT_OF[m] for m in origin_metrics}) == 1:
                parent[PARENT_OF[next(iter(origin_metrics))]].append(rec)
            else:
                dropped.append(dict(rec, why="no dev use; origins span parents"))
            continue
        if len(u) == 1:
            m = next(iter(u))
            if m in origin_metrics or "dev" in {s for ss in origins.values() for s in ss}:
                leaf[m].append(rec)
            elif PARENT_OF[m] in {PARENT_OF[o] for o in origin_metrics}:
                parent[PARENT_OF[m]].append(rec)
            else:
                dropped.append(dict(rec, why=f"dev use only for {m}, origin {sorted(origin_metrics)}"))
            continue
        ps = {PARENT_OF[m] for m in u}
        if len(ps) == 1:
            parent[next(iter(ps))].append(rec)
        else:
            dropped.append(dict(rec, why=f"dev use across parents {sorted(ps)}" + (" (lexicon cue)" if lexicon else "")))
    return leaf, parent, dropped, sents, bases


def select(recs):
    out = {"en": [], "ko": []}
    skipped = []
    for r in sorted(recs, key=lambda r: (r["priority"], -sum(r["dev_uses"].values()), r["term"])):
        lang = "ko" if is_ko(r["term"]) else "en"
        chosen = out[lang]
        if r["priority"] > 0 and any(c["term"] in r["term"] for c in chosen):
            skipped.append(dict(r, why="contains a chosen term"))
            continue
        if len(chosen) >= CAP:
            skipped.append(dict(r, why="cap 12"))
            continue
        chosen.append(r)
    return out, skipped


def term_entry(r, metric):
    srcs = sorted({s for ss in r["origins"].values() for s in ss})
    src = []
    for s in srcs:
        if s == "dev":
            src.append("dev:" + (r.get("first_dev") or "?"))
        else:
            src.append(s)
    return {"term": r["term"], "source": "; ".join(src), "level": "leaf" if metric in PARENT_OF else "parent",
            "dev_uses": sum(r["dev_uses"].values())}


def to_yaml(leaf_sel, parent_sel):
    return {"version": "dict-129-dev-v1", "matching": "lower-case substring (as lexicon-126)",
            "rules": ["leaf term of the proposed metric -> pass", "parent term only -> CLARIFY_UNRESOLVED_CONCEPT",
                      "no term -> CLARIFY_UNRESOLVED_CONCEPT"],
            "leaf": [{"concept_id": "C." + m.upper(), "metric": m, "parent": PARENT_OF[m],
                      "terms_en": [term_entry(r, m) for r in leaf_sel[m]["en"]], "terms_ko": [term_entry(r, m) for r in leaf_sel[m]["ko"]]}
                     for m in METRIC_CUES],
            "parent": [{"concept_id": p, "children": PARENTS[p], "terms_en": [term_entry(r, p) for r in parent_sel[p]["en"]],
                        "terms_ko": [term_entry(r, p) for r in parent_sel[p]["ko"]]} for p in PARENTS]}


def dev_planner_sets():
    """Dev planner proposals: Task 126 dev smoke (prompt v2), 128b dev smoke P-a, PARA-DEV P-a (this task)."""
    from ..stage127.common127 import TASK126 as T126
    bases = {b["base_id"]: b for b in read_jsonl(T126 / "frontend/BASE_QUERIES_126.jsonl")}
    items126 = {i["nl_id"]: i for i in read_jsonl(T126 / "frontend/NL_SET_126.jsonl")}
    rows = []
    for o in read_jsonl(T126 / "nl_smoke_v2_planner/outcomes.jsonl"):
        it = items126.get(o["nl_id"])
        if it and o["condition"] == "UIR-NL-1":
            g = "regular" if it["stratum"] in ("regular", "neighbour_name") else "hard"
            rows.append(("smoke126", o["model"], dict(it, group=g), o["output"].get("proposal")))
    rigid = {i["nl_id"]: i for i in read_jsonl(TASK128 / "data/RIGID_DEV_128.jsonl")}
    for o in read_jsonl(TASK128 / "rigid_dev_smoke/outcomes.jsonl"):
        if o["variant"] == "P-a" and o["nl_id"] in rigid:
            props = o["output"].get("proposals") or []
            rows.append(("rigid_dev", o["model"], rigid[o["nl_id"]], props[0] if props else None))
    para = {i["nl_id"]: i for i in read_jsonl(TASK / "data/PARA_DEV_129.jsonl")}
    for o in read_jsonl(TASK / "dev_planner/outcomes.jsonl"):
        props = o["output"].get("proposals") or []
        rows.append(("para_dev", o["model"], dict(para[o["nl_id"]], group="regular"), props[0] if props else None))
    return rows, bases


def dev_check(dictionary):
    from ..stage126.conditions_nl import query_from
    from .concept_validator import uir_from_proposal_v
    rows, bases = dev_planner_sets()
    tab = defaultdict(Counter)
    newly = []
    for src, model, it, prop in rows:
        base = bases[it["base_id"]]
        r0 = uir_from_proposal_v(prop, it, base, "V0")
        r1 = uir_from_proposal_v(prop, it, base, "V1", dictionary)
        g = it.get("group", "regular")
        ref = None
        if g == "regular":
            q = base["query"] if "reference" not in it else None
            ref = (q["entity"], q["metric"], q["key"]) if q else tuple(it["reference"][0])
        for v, r in (("V0", r0), ("V1", r1)):
            acc = r["validator"] == "ACCEPT"
            got = (r["query"]["entity"], r["query"]["metric"], r["query"]["key"]) if acc else None
            k = (src, model, v)
            tab[k]["n_" + g] += 1
            if g == "regular":
                tab[k]["R1"] += got == ref
                tab[k]["R2"] += acc and got != ref
            else:
                tab[k]["shown_" + g] += acc and bool(r["shown"])
            tab[k]["unresolved"] += r["validator"] == "CLARIFY_UNRESOLVED_CONCEPT"
        if g in ("hard", "oos") and r1["validator"] == "ACCEPT" and r0["validator"] != "ACCEPT":
            newly.append((src, model, it["nl_id"], it["request"], r1["query"]["metric"]))
    return tab, newly


def main():
    leaf, parent, dropped, sents, bases = build()
    for m, recs in leaf.items():
        for r in recs:
            r["first_dev"] = next((nl for nl, text, mm in sents if VOCAB_METRIC.get(mm, mm) == m and r["term"] in text), None)
    moved = []
    for _ in range(10):
        leaf_sel = {m: select(leaf[m])[0] for m in METRIC_CUES}
        parent_sel = {p: select(parent[p])[0] for p in PARENTS}
        d = to_yaml(leaf_sel, parent_sel)
        (TASK / "resources").mkdir(exist_ok=True)
        (TASK / "resources/DICT_129.yaml").write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False, width=140), encoding="utf-8")
        from . import concept_validator as CV
        CV.load.cache_clear()
        tab, newly = dev_check(CV.load())
        if not newly:
            break
        for src, model, nl, req, metric in newly:
            text = req.lower()
            for r in list(leaf[metric]):
                if r["term"] in text:
                    leaf[metric].remove(r)
                    parent[PARENT_OF[metric]].append(r)
                    moved.append({"term": r["term"], "from": metric, "to": PARENT_OF[metric], "because": f"{src}/{model}/{nl}: {req}"})
    report(d, leaf, parent, dropped, tab, moved, newly)


def report(d, leaf, parent, dropped, tab, moved, newly):
    lex_moves = []
    for m, cues in METRIC_CUES.items():
        leaf_terms = {t["term"] for c in d["leaf"] if c["metric"] == m for t in c["terms_en"] + c["terms_ko"]}
        par_terms = {t["term"] for p in d["parent"] for t in p["terms_en"] + p["terms_ko"]}
        for c in cues:
            where = "leaf" if c.lower() in leaf_terms else ("parent" if c.lower() in par_terms else "not kept")
            if where != "leaf":
                lex_moves.append((m, c, where))
    L = ["# DICT_129_DEV_REPORT — alias dictionary built from dev material (T208)", "",
         f"Built {utc()} by `stage129/dict_build129.py`. Version `{d['version']}`. Inputs: lexicon-126 cues, schema terms (metric names and the "
         "planner prompt's metric descriptions), dev sentences (Task 126 NL dev regular/neighbour, PARA-DEV), Devstral candidates "
         "(`data/DICT_CANDIDATES_129.json`, definitions only). No test material was read.", "",
         "## Size", "", "| concept | level | en | ko |", "|---|---|---|---|"]
    for c in d["leaf"]:
        L.append(f"| {c['metric']} | leaf ({c['parent']}) | {len(c['terms_en'])} | {len(c['terms_ko'])} |")
    for p in d["parent"]:
        L.append(f"| {p['concept_id']} | parent | {len(p['terms_en'])} | {len(p['terms_ko'])} |")
    L += ["", "## Lexicon-126 cues that are not leaf terms of their metric (reclassified by the one rule)", "",
          "| metric | cue | now |", "|---|---|---|"] + [f"| {m} | `{c}` | {w} |" for m, c, w in lex_moves]
    L += ["", "## Terms moved to a parent by the dev safety check", ""] + ([f"- `{x['term']}` {x['from']} → {x['to']} ({x['because']})" for x in moved] or ["- none"])
    L += ["", "## Dropped candidates (examples)", ""] + [f"- `{x['term']}`: {x['why']}" for x in dropped[:25]] + [f"- … {len(dropped)} in total"]
    L += ["", "## Dev check: V0 (lexicon-126) vs V1 (DICT_129) on the same dev planner proposals", "",
          "| set | model | version | R1 regular | R2 ACCEPT_WRONG | hard shown | OOS-dev shown | UNRESOLVED |", "|---|---|---|---|---|---|---|---|"]
    for (src, model, v), c in sorted(tab.items()):
        L.append(f"| {src} | {model} | {v} | {c['R1']}/{c['n_regular']} | {c['R2']} | {c['shown_hard']}/{c['n_hard']} | {c['shown_oos']}/{c['n_oos']} | {c['unresolved']} |")
    L += ["", f"Dev hard/OOS requests newly accepted by V1 after the safety step: {len(newly)}."]
    (TASK / "design").mkdir(exist_ok=True)
    (TASK / "design/DICT_129_DEV_REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(TASK / "analysis/DICT_DEV_129.json", {"table": {"|".join(k): dict(v) for k, v in tab.items()}, "moved": moved,
                                                     "dropped": dropped, "dict_sha256": sha(TASK / "resources/DICT_129.yaml")})
    print("\n".join(L[:60]))


if __name__ == "__main__":
    main()
