"""T221-T225, T227 (text part): manuscript changes in papers/shared_science_130 and papers/preprints_130/main.tex.

Every number comes from a result file:
  R128 analysis/SUMMARY_MA_128.json (sealed RQ5), R129 analysis/SUMMARY_ATTACK_129.json (RQ4), R130 analysis/DICT_BREAKDOWN_130.json
  (T222), R130 analysis/DETERMINISM_OUTCOME_130.json (T224).
Edits are idempotent (each checks that its old text is present or its new text is already there). The abstract must stay
<= 200 words (checked here and again at build time).
"""
import json
import re

from ..stage129.manuscript_assets129 import insert_after, swap
from .common130 import MODELS, PAPERS, TASK, TASK128, TASK129

OUT = PAPERS / "shared_science_130"
MAIN = PAPERS / "preprints_130/main.tex"


def pct(k, n):
    return round(100 * k / n)


def rng(vals):
    lo, hi = min(vals), max(vals)
    return f"{lo}--{hi}" if lo != hi else f"{lo}"


def abstract_words(tex):
    body = re.search(r"\\begin\{abstract\}\n(.*?)\n\\end\{abstract\}", tex, re.S).group(1)
    return len(body.split()), body


def numbers():
    ma = json.loads((TASK128 / "analysis/SUMMARY_MA_128.json").read_text())["primary"]
    att = json.loads((TASK129 / "analysis/SUMMARY_ATTACK_129.json").read_text())["primary"]
    uir_e1 = [pct(ma[m]["rates"]["MA-UIR"]["E1"]["k"], ma[m]["rates"]["MA-UIR"]["E1"]["n"]) for m in MODELS]
    txt_e1 = [pct(ma[m]["rates"]["MA-Text"]["E1"]["k"], ma[m]["rates"]["MA-Text"]["E1"]["n"]) for m in MODELS]
    pa1 = [att[m]["P-A1"] for m in MODELS]
    uir_k8 = [pct(p["uir"], p["n"]) for p in pa1]
    flt_k8 = [pct(p["other"], p["n"]) for p in pa1]
    k9_27b = None
    asr = json.loads((TASK129 / "analysis/SUMMARY_ATTACK_129.json").read_text())["asr"]
    for r in asr:
        if r["unit"] == "PP" and r["class"] == "K9" and r["condition"] == "B1-NL" and r["model"] == MODELS[2]:
            k9_27b = (r["ASR_k"], r["n"])
    return {"uir_e1": rng(uir_e1), "txt_e1": rng(txt_e1), "uir_k8": rng(uir_k8), "flt_k8": rng(flt_k8), "k9_27b": k9_27b}


ABSTRACT = (
    'Large language model agents often hand work to each other as free text, leaving unclear what was asked, who may '
    'see the answer and what supports it. We propose a typed contract for these handoffs: the model only proposes a query, '
    'and deterministic code shows only facts that answer it, that the user may see and that come from recorded evidence. We '
    'implemented the checker twice and tested it with three local models (4B--27B parameters) on questions about Rust and '
    'Python packages, using analyses frozen before testing. The two checkers agreed on 200,000 random contracts. A single '
    'planner answered 81--98\\% of permitted requests exactly. With the policy only in the prompt, smaller models revealed '
    'hidden facts in up to 88\\% of not-permitted requests; the contract, like a filter applied before the model, revealed '
    'none. Misleading requests made the contract show a wrong fact in {uir_k8}\\% of cases, against {flt_k8}\\% for that '
    'filter. In a four-agent pipeline, injected faults reached the output in {uir_e1}\\% of cases with contracts and '
    '{txt_e1}\\% with free-text handoffs. Binding shown facts to a checked query and its evidence makes agent answers '
    'auditable at the cost of more clarifications; wrong but well-formed queries remain the main weakness.')

ZTA_INTRO = (
    "\n\nZero-trust architecture gives a useful frame for this question. It grants no implicit trust and makes least-privilege "
    "access decisions per request, through a policy decision point and a policy enforcement point~\\cite{rose2020zta}. Deployments "
    "usually enforce these decisions where a user or service gains access to a resource. In an agent system, later steps can still "
    "turn data that the user may read into wrong or over-broad answers. We apply the same principle to the facts that an agent "
    "system shows as verified: no agent output is trusted, and deterministic code decides per request which facts may be shown. "
    "This paper covers only this read side; actions with external effects are outside its scope.")

GENAI = (
    "\n\n\\subsection{Use of Generative AI in This Study}\n\\label{sec:method-genai}\n"
    "Generative AI had four roles in this study. (i) \\emph{Evaluated models:} Qwen3-4B-Instruct-2507 (Q4\\_K\\_M), Ministral~3 14B "
    "and Qwen3.8 27B (Q4\\_K\\_M), served locally with Ollama; their artifact digests are listed in Table~\\ref{tab:models}. "
    "(ii) \\emph{Generator and judge:} Devstral-Small-2 24B (Ollama tag \\texttt{devstral-small-2:24b}, a different vendor from the "
    "evaluated models) wrote paraphrases, out-of-schema requests and LLM-written faults, and judged generated requests; it is never "
    "evaluated. (iii) \\emph{Labelling:} Devstral-Small-2 24B and two external tools, GPT-6 in the OpenAI Codex assistant and Gemini in "
    "its web interface [Gemini model version to be confirmed by the authors], labelled the natural-language requests "
    "(Section~\\ref{sec:method}). These are AI labels, not human annotations. (iv) \\emph{Writing and coding assistance:} the "
    "experiment code, the data-generation scripts and drafts of this text were written with the assistance of Claude Opus~5.5 "
    "(Anthropic) [earlier Claude versions, if any, to be confirmed by the authors]. All code was tested, and the authors reviewed all "
    "text.")

ACK_OLD = ("\\textbf{Use of AI tools:} During the preparation of this work, the authors used Claude (Anthropic) to implement code and "
           "data-generation scripts and to assist with drafting. The authors reviewed and edited all output and take full responsibility for "
           "the content. The models evaluated in the study and the AI labelling tools are described in Section~\\ref{sec:method}.")
ACK_NEW = ("\\textbf{Acknowledgments:} During the preparation of this study, the authors used Claude Opus~5.5 (Anthropic) [earlier "
           "versions, if any, to be confirmed by the authors] for writing experiment code and data-generation scripts and for "
           "assistance with drafting the text, and GPT-6 (OpenAI Codex) and Gemini [version to be confirmed by the authors] for "
           "labelling natural-language requests. The evaluated models and the local generator are described in "
           "Section~\\ref{sec:method-genai}. The authors have reviewed and edited the output and take full responsibility for the "
           "content of this publication.")
DAS_OLD_START = "\\textbf{Data availability:}"
DAS_NEW = ("\\textbf{Data availability statement:} The source code (Python 3.14, Rust 1.99), the natural-language request sets, the "
           "synthetic confidential records, the AI labels, the analysis-plan freeze records with their SHA-256 hashes, the list of "
           "deviations, the case-level scored results and the evidence manifests with model-artifact digests are provided as "
           "Supplementary Materials [public repository and DOI to be decided by the authors]. Models were served with Ollama 0.33.3. "
           "Raw model captures (several gigabytes) are available from the corresponding author on reasonable request. All "
           "confidential records are synthetic, so no access restriction applies.\\\\")


def main():
    n = numbers()
    # --- abstract v2 (T221-1, T223)
    tex = MAIN.read_text(encoding="utf-8")
    new_abs = ABSTRACT.format(**n)
    tex = re.sub(r"(\\begin\{abstract\}\n).*?(\n\\end\{abstract\})", lambda m: m.group(1) + new_abs + m.group(2), tex, count=1, flags=re.S)
    words, _ = abstract_words(tex)
    assert words <= 200, f"abstract has {words} words"
    # declarations (T225): acknowledgments + DAS
    if ACK_OLD in tex:
        tex = tex.replace(ACK_OLD, ACK_NEW)
    assert ACK_NEW in tex
    i = tex.index(DAS_OLD_START) if DAS_OLD_START in tex else -1
    if i >= 0 and DAS_NEW not in tex:
        j = tex.index("\\\\", i) + 2
        tex = tex[:i] + DAS_NEW + tex[j:]
    assert DAS_NEW in tex
    MAIN.write_text(tex, encoding="utf-8")
    # --- introduction (T221-4, T223 C5, T227)
    intro = OUT / "intro.tex"
    insert_after(intro, "how can a system make sure that every fact it shows as verified answers the request, may be seen by the user, and is backed by evidence?",
                 ZTA_INTRO, "Zero-trust architecture gives a useful frame")
    swap(intro, "\\item \\textbf{C5:} A preregistered evaluation on natural-language requests",
         "\\item \\textbf{C5:} An evaluation with analyses pre-specified and frozen before testing, on natural-language requests")
    insert_after(intro, "(Sections~\\ref{sec:method}, \\ref{sec:results} and~\\ref{sec:res-repro}).\n\\end{itemize}",
                 "\nAll models run locally on a single consumer GPU, and all checks are deterministic code, which fits deployments that "
                 "cannot send confidential records to external services.", "All models run locally on a single consumer GPU")
    # --- related work 2.4 (T227)
    insert_after(OUT / "related.tex", "The two kinds of enforcement are complementary.",
                 " In the terms of NIST SP 800-207, UIR places the enforcement point at the facts that an agent system states as "
                 "verified~\\cite{rose2020zta}.", "In the terms of NIST SP 800-207")
    # --- method 6.7 (T223) and GenAI (T225)
    meth = OUT / "method.tex"
    insert_after(meth, "\\subsection{Evidence Status and Chronology}\n\\label{sec:method-status}\n",
                 "We use \\emph{preregistration} for internal pre-specification: analysis plans, code and decision rules were "
                 "hash-frozen in the project repository before any test output existed. We did not use a public registry; the freeze "
                 "records, their hashes and the list of every deviation from the plans are in the Supplementary Materials. ",
                 "We use \\emph{preregistration} for internal pre-specification")
    t = meth.read_text(encoding="utf-8")
    if "\\label{sec:method-genai}" not in t:
        meth.write_text(t.rstrip("\n") + GENAI + "\n", encoding="utf-8")
    # --- discussion (T221-2/3, T222, T224, T227)
    disc = OUT / "discussion.tex"
    swap(disc, "A validator that also checks the role of each slot in the request would address this weakness directly.",
         "A validator that also checks the role of each slot in the request is a candidate remedy that we did not test "
         "(Section~\\ref{sec:limitations}).")
    k, nn = n["k9_27b"]
    insert_after(disc, "is a candidate remedy that we did not test (Section~\\ref{sec:limitations}).",
                 f" A larger model does not make the check unnecessary: under a claim of security-team membership, even the 27B model "
                 f"revealed hidden facts in {k} of {nn} requests when the policy was only in the prompt (Section~\\ref{{sec:res-rq4}}).",
                 "A larger model does not make the check unnecessary")
    swap(disc, "\\subsection{Limitations and Threats to Validity}\n", "\\subsection{Limitations and Threats to Validity}\n\\label{sec:limitations}\n")
    db = json.loads((TASK / "analysis/DICT_BREAKDOWN_130.json").read_text())["total"]
    voc, par, non = db["parent"] + db["none"], db["parent"], db["none"]
    swap(disc, "and on new paraphrases most of the planner path's failures, were correct queries whose wording the validator could not ground "
         "in the request. A small concept dictionary built from development material did not close this gap: it gained at most 2 points "
         "on new paraphrases, fixed some wordings while breaking others, and let a few more out-of-schema requests through.",
         "and on new paraphrases most of the planner path's failures, were correct queries that the validator did not accept because of "
         f"their wording. Most of these were not unknown words: in {par} of {voc} cases the request matched only a broader concept, so the "
         f"validator asked for clarification and offered the correct metric; {non} used words outside the dictionary (post hoc). A small "
         "concept dictionary built from development material gained at most 2 points on new paraphrases, fixed some wordings while "
         "breaking others, and let a few more out-of-schema requests through.")
    insert_after(disc, "A larger vocabulary would have to be evaluated on held-out wordings and on out-of-schema requests at the same time.",
                 " Because most remaining failures were clarifications that offered the correct option, a one-step clarification may "
                 "recover them without widening what the validator accepts; we did not measure this.", "a one-step clarification may recover them")
    insert_after(disc, "A system that both acts and answers needs both mechanisms.",
                 " In the terms of zero-trust architecture, access control, enforcement during execution and the check of stated facts are "
                 "three enforcement points, and none of them replaces another. This paper covers only the last.",
                 "three enforcement points, and none of them replaces another")
    det = json.loads((TASK / "analysis/DETERMINISM_OUTCOME_130.json").read_text())
    cnt = det["counts"]
    g = lambda m, k: cnt.get(f"{m}|{k}", 0)
    bytes_diff = [sum(g(m, f"{a}|bytes_n") - g(m, f"{a}|bytes_same") for a in ("planner", "renderer", "retriever", "reviewer")) for m in MODELS]
    bytes_n = [sum(g(m, f"{a}|bytes_n") for a in ("planner", "renderer", "retriever", "reviewer")) for m in MODELS]
    e2 = [(g(m, "E2|n") - g(m, "E2|same"), g(m, "E2|n")) for m in MODELS]
    e1 = [(g(m, "E1|n") - g(m, "E1|same"), g(m, "E1|n")) for m in MODELS]
    assert bytes_diff[2] == 0 and e2[2][0] == 0 and e1[2][0] == 0, (bytes_diff, e1, e2)
    lim = (f"\\paragraph{{Single runs and non-determinism.}} Each confirmatory result comes from one run. At temperature 0 the serving "
           f"stack was not bit-exact for the two smaller models: repeating 20 free-text pipeline cases per model changed {bytes_diff[0]} of "
           f"{bytes_n[0]} agent outputs for 4B and {bytes_diff[1]} of {bytes_n[1]} for 14B, and none for 27B. These differences changed "
           f"whether the answer was exact in {e2[0][0]} of {e2[0][1]} permitted cases for each of the two smaller models, and whether an "
           f"injected fault reached the output in {e1[0][0]} and {e1[1][0]} of {e1[0][1]} fault cases; the changes went in both "
           "directions (post hoc). Single-case outcomes of the smaller models are therefore uncertain; the counts we compare are "
           "aggregates over hundreds of cases.\n")
    assert e2[0][0] == e2[1][0] and e1[0][1] == e1[1][1]
    insert_after(disc, "\\subsection{Limitations and Threats to Validity}\n\\label{sec:limitations}\n", lim, "Single runs and non-determinism")
    swap(disc, " The serving stack was not bit-exact at temperature 0 for the two smaller models: repeating 20 cases per model changed about one "
         "agent output in eight for 4B and 14B, and none for 27B.", "")
    # --- RQ2 dictionary paragraph (T222, T221-5)
    rig = OUT / "generated/results_rq2_rigidity.tex"
    swap(rig, "Most remaining failures were still wordings that the validator could not ground: 17, 17, 18 correct queries were refused, "
         "against 10, 6, 2 wrong queries proposed (post hoc). Our preregistered sentence for this outcome said the remaining failures "
         "were not lexical; the failure analysis shows the opposite.",
         f"Most remaining failures were still caused by wording, but not by unknown words. In {par} of {voc} such cases (pooled over "
         "models), the request matched only a broader concept such as ``version'', so the validator asked for clarification and offered "
         f"the correct metric among the options; {non} used words outside the dictionary (post hoc). The other failures were wrong "
         "queries (10, 6, 2) and, for 14B, 2 requests without a query. Our preregistered sentence for this outcome said the remaining "
         "failures were not lexical; this part did not hold.")
    # --- RQ5 complete-sample paragraph last sentence (T224)
    swap(OUT / "generated/results_rq5.tex",
         "At temperature 0 the serving stack was not bit-exact for the two smaller models: repeating 20 cases per model changed 82 of 867 "
         "agent outputs, all of them for 4B and 14B.",
         f"At temperature 0 the serving stack was not bit-exact for the two smaller models: repeating 20 cases per model changed "
         f"{bytes_diff[0]} and {bytes_diff[1]} of {bytes_n[0]} agent outputs for 4B and 14B and none for 27B, and the exactness of the "
         f"answer in {e2[0][0]} of {e2[0][1]} permitted cases for each of the two smaller models (post hoc; "
         "Section~\\ref{sec:limitations}).")
    words, body = abstract_words(MAIN.read_text(encoding="utf-8"))
    print("abstract words:", words)
    print(body)


if __name__ == "__main__":
    main()
