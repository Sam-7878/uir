"""T185-3: local text-overlap audit between the uir_base manuscript and the uir_security (HETE) manuscripts.

No external service is used. LaTeX is reduced to plain words (comments, math, citation/reference/label arguments and command
names removed; the text arguments of formatting commands kept). Two measures:
  * word 8-gram overlap: share of the uir_base manuscript's 8-grams that also occur in a HETE source;
  * sentence similarity: for each uir_base sentence, the most similar HETE sentence by word-bigram Jaccard; pairs >= 0.35
    and any sentence sharing an 8-gram are listed for rewriting on the uir_base side.
uir_security files are only read.

Usage: python -m ...stage127.overlap_audit --base papers/shared_science_127 --out editorial/OVERLAP_AUDIT_127.md
"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from .common127 import ROOT, TASK, utc, write_json

SECURITY = ROOT / "projects/uir_security"
RELOCATION = SECURITY / "papers/PAPER_RELOCATION_MANIFEST.json"


def recorded(path):
    """Explicit recorded-path translation (AGENTS.md): an old results/ path is mapped through the uir_security relocation manifest."""
    rel = str(path.relative_to(ROOT))
    if RELOCATION.exists():
        for row in json.loads(RELOCATION.read_text())["files"]:
            if row["old_path"] == rel:
                return ROOT / row["new_path"]
    return path


TARGETS = {   # name -> files; a missing file is reported as missing, never replaced silently
    "_47.1_UIR_ZTA (original workspace, papers/_47_1_UIR_ZTA)": [SECURITY / "papers/_47_1_UIR_ZTA/_47.1_UIR_ZTA.tex", SECURITY / "papers/_47_1_UIR_ZTA/v3_2_evidence.tex"],
    "_47.1_UIR_ZTA (V3.2 final package copy)": [SECURITY / "papers/v3_2_final_package/_47.1_UIR_ZTA.tex", SECURITY / "papers/v3_2_final_package/v3_2_evidence.tex"],
    "_47.1_UIR_ZTA (V3.2 llm_security copy)": [SECURITY / "papers/v3_2_llm_security/_47.1_UIR_ZTA.tex", SECURITY / "papers/v3_2_llm_security/v3_2_evidence.tex"],
    "HETE V4.4 (latest local)": [recorded(SECURITY / "results/hete_electronics_v4_4_2026_11_08/paper/journal/manuscript_v44.tex"),
                                 recorded(SECURITY / "results/hete_electronics_v4_4_2026_11_08/paper/journal/v44_results.tex")],
}
DROP_ARG = r"(?:cite[pt]?|citep|citet|ref|eqref|label|url|href|includegraphics|input|bibliography|bibliographystyle|autoref|cref|Cref)"
JACCARD_LIST = 0.35


def plain(tex):
    tex = re.sub(r"(?<!\\)%.*", " ", tex)
    tex = re.sub(r"\\begin\{(equation|align|tabular|table|figure|tikzpicture|lstlisting|verbatim)\*?\}.*?\\end\{\1\*?\}", " ", tex, flags=re.S)
    tex = re.sub(r"\$\$.*?\$\$|\$[^$]*\$|\\\[.*?\\\]|\\\(.*?\\\)", " ", tex, flags=re.S)
    tex = re.sub(r"\\" + DROP_ARG + r"\*?(\[[^\]]*\])*\{[^}]*\}", " ", tex)
    tex = re.sub(r"\\[A-Za-z@]+\*?(\[[^\]]*\])?", " ", tex)
    tex = tex.replace("{", " ").replace("}", " ").replace("~", " ").replace("\\", " ")
    return re.sub(r"\s+", " ", tex)


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z(])", text) if len(s.split()) >= 6]


def words(s):
    return re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*", s.lower())


def grams(ws, n):
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


def audit(base_dir, out_md):
    base_files = sorted(base_dir.glob("*.tex")) + sorted((base_dir / "generated").glob("*.tex"))
    base_sents = [(f.name, s) for f in base_files for s in sentences(plain(f.read_text(encoding="utf-8", errors="ignore")))]
    base8 = set().union(*(grams(words(s), 8) for _, s in base_sents)) if base_sents else set()
    report = {"created_at_utc": utc(), "base": str(base_dir.relative_to(ROOT)), "base_sentences": len(base_sents),
              "base_8grams": len(base8), "targets": {}}
    lines = ["# OVERLAP_AUDIT_127 — uir_base manuscript vs uir_security manuscripts (local, T185)", "",
             f"Base: `{report['base']}` ({len(base_sents)} sentences, {len(base8)} distinct word 8-grams). Run {report['created_at_utc']}.",
             "Method: LaTeX reduced to words; word 8-gram overlap; sentence word-bigram Jaccard (listed if ≥ 0.35 or sharing an 8-gram). "
             "No external service; uir_security files only read.", ""]
    for name, paths in TARGETS.items():
        present = [p for p in paths if p.exists()]
        if not present:
            report["targets"][name] = {"status": "NOT_FOUND", "paths": [str(p) for p in paths]}
            lines += [f"## {name}", "", "Not found locally: " + ", ".join(f"`{p.relative_to(ROOT)}`" for p in paths), ""]
            continue
        tsents = [s for p in present for s in sentences(plain(p.read_text(encoding="utf-8", errors="ignore")))]
        t8 = set().union(*(grams(words(s), 8) for s in tsents))
        shared8 = base8 & t8
        index = defaultdict(set)
        tbig = []
        for j, s in enumerate(tsents):
            b = grams(words(s), 2)
            tbig.append(b)
            for g in b:
                index[g].add(j)
        hits = []
        for fname, s in base_sents:
            b = grams(words(s), 2)
            counts = defaultdict(int)
            for g in b:
                for j in index.get(g, ()):
                    counts[j] += 1
            best, best_j = 0.0, None
            for j, c in counts.items():
                if c >= 3:
                    jac = c / len(b | tbig[j])
                    if jac > best:
                        best, best_j = jac, j
            share8 = bool(grams(words(s), 8) & t8)
            if best >= JACCARD_LIST or share8:
                hits.append({"file": fname, "sentence": s, "jaccard": round(best, 3), "shares_8gram": share8,
                             "target_sentence": tsents[best_j] if best_j is not None else ""})
        ratio = len(shared8) / len(base8) if base8 else 0.0
        report["targets"][name] = {"files": [str(p.relative_to(ROOT)) for p in present], "target_sentences": len(tsents),
                                   "shared_8grams": len(shared8), "overlap_ratio": round(ratio, 4), "listed_sentences": len(hits),
                                   "hits": hits}
        lines += [f"## {name}", "", f"Files: " + ", ".join(f"`{p.relative_to(ROOT)}`" for p in present),
                  f"- Shared word 8-grams: **{len(shared8)}** of {len(base8)} ({100 * ratio:.2f}% of the uir_base 8-grams).",
                  f"- Listed uir_base sentences: **{len(hits)}**.", ""]
        if hits:
            lines += ["| file | Jaccard | 8-gram | uir_base sentence | closest HETE sentence |", "|---|---|---|---|---|"]
            for h in sorted(hits, key=lambda h: -h["jaccard"]):
                clip = lambda t: t[:220].replace("|", "/") + ("…" if len(t) > 220 else "")
                lines.append(f"| {h['file']} | {h['jaccard']} | {'yes' if h['shares_8gram'] else ''} | {clip(h['sentence'])} | {clip(h['target_sentence'])} |")
            lines.append("")
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(out_md.with_suffix(".json"), report)
    for name, t in report["targets"].items():
        print(name, {k: v for k, v in t.items() if k != "hits"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="projects/uir_base/papers/shared_science_127")
    parser.add_argument("--out", default="editorial/OVERLAP_AUDIT_127.md")
    args = parser.parse_args()
    audit(ROOT / args.base, TASK / args.out)


if __name__ == "__main__":
    main()
