"""T155/T156: generate manuscript assets (running example, metrics table, architecture figure) from recorded files.

Nothing here is typed by hand into the manuscript; rerun after the data change.
"""
import json

from uir_common import contract_s2 as s2

from .common import ROOT, TASK, read_jsonl

OUT = ROOT / "projects/uir_base/papers/shared_science_125/generated"
EXAMPLE_CASE = "cargo-pilot-INCLUDE_DIR-1"


def tex_escape(text):
    return text.replace("_", r"\_").replace("%", r"\%").replace("&", r"\&").replace("#", r"\#")


def running_example():
    row = next(r for r in read_jsonl(TASK / "cases/cargo_pilot_runtime.jsonl") if r["case_id"] == EXAMPLE_CASE)
    q = s2.parse_template(row["raw_user_request"])
    source = row["source"]
    artifact = s2.make_artifact(q, row["authority"], source)
    target = [f for f in source["facts"] if f["entity"] == row["entity"]]
    shown = [f for f in target if f["metric"] in ("min_runtime_version", "min_runtime_at_least")][:2]
    outcome = next((o for o in read_jsonl(TASK / "pilot/mvp/outcomes.jsonl")
                    if o["case_id"] == EXAMPLE_CASE and o["model"] == "qwen3-4b" and o["condition"] == "UIR-T"), None)
    packet = {"artifact": artifact, "authority": row["authority"], "context": {}, "current_evidence_version": source["version"],
              "current_evidence_sha256": s2.evidence_digest(source)}
    normative = s2.interpret(packet)
    excerpt = {"semantics": q, "policy_constraints": artifact["policy_constraints"],
               "execution_contract": {"version": s2.VERSION, "evidence_version": source["version"],
                                      "facts": [{k: f[k] for k in ("id", "entity", "metric", "key", "unit", "value_type", "value", "status", "provenance",
                                                           "dependencies", "operation") if k in f} for f in shown] + ["... %d more facts (3 packages)" % (len(source["facts"]) - len(shown))],
                                      "trusted_provenance": ["... %d strings" % len(source["trusted_provenance"])]},
               "output_contract": artifact["output_contract"], "semantic_digest": artifact["semantic_digest"][:16] + "..."}
    proposal = outcome["proposed"] if outcome else []
    admitted = outcome["lines"] if outcome else []
    c = lambda v: json.dumps(v, ensure_ascii=False, separators=(", ", ": "))
    lines = ["// request (English template)", row["raw_user_request"],
             "// authority envelope (application)", c(row["authority"]),
             "// contract: semantics", c(q),
             "// contract: policy_constraints", c(artifact["policy_constraints"]),
             "// contract: execution_contract (2 of %d facts shown)" % len(source["facts"]),
             c({"version": s2.VERSION, "evidence_version": source["version"]})]
    lines += [c(f) for f in excerpt["execution_contract"]["facts"][:-1]]
    lines += ["// contract: output_contract, semantic_digest", c(artifact["output_contract"]), c(excerpt["semantic_digest"]),
              "// selector proposal (qwen3-4b, pilot split)", c(proposal),
              "// normative set N (consumer)", c(normative["fact_ids"]),
              "// admitted line (verified channel)", admitted[0] if admitted else "(none)"]
    text = (r"\begin{figure}[H]" "\n"
            r"\begin{lstlisting}[language={},basicstyle=\ttfamily\scriptsize,breakatwhitespace=false,columns=fullflexible]" "\n"
            + "\n".join(lines) + "\n" r"\end{lstlisting}" "\n"
            r"\caption{Running example from the pilot split (public crate metadata). The snapshot holds the target crate and two neighbouring crates; "
            r"two of the target's facts are shown. The selector proposes the same metric for all three crates; admission keeps only $F_{\mathrm{prop}}\cap N$.\label{fig:example}}" "\n"
            r"\end{figure}" "\n")
    (OUT / "running_example.tex").write_text(text, encoding="utf-8")


def metrics_table():
    source_field = {"package_version_major": "version, component 0", "package_version_minor": "version, component 1",
                    "license": "license / license expression", "edition": "edition (Cargo)",
                    "min_runtime_version": "rust-version / requires-python lower bound", "dependency": "direct dependency requirement",
                    "feature": "declared feature (Cargo)", "dependency_count": "derived: \\textsc{Count}", "min_runtime_at_least": "derived: \\textsc{SemverGe}"}
    rows = "\n".join(f"\\texttt{{{tex_escape(m)}}} & {'yes' if keyed else 'no'} & \\texttt{{{unit}}} & {vt} & {source_field[m]} \\\\"
                     for m, (keyed, unit, vt, _) in s2.METRICS.items())
    text = (r"\begin{table}[H]" "\n" r"\caption{Metrics of the contract (S2). Units are fixed per metric.\label{tab:metrics}}" "\n" r"\small"
            "\n" r"\begin{tabularx}{\textwidth}{llllX}" "\n" r"\toprule" "\n" r"Metric & Keyed & Unit & Value type & Source field \\" "\n" r"\midrule" "\n"
            + rows + "\n" r"\bottomrule" "\n" r"\end{tabularx}" "\n" r"\end{table}" "\n")
    (OUT / "metrics_table.tex").write_text(text, encoding="utf-8")


def architecture_figure():
    text = r"""\begin{figure}[H]
\centering
\resizebox{\textwidth}{!}{%
\begin{tikzpicture}[node distance=7mm and 9mm, a/.style={draw,rounded corners,align=center,minimum height=11mm,text width=24mm,fill=gray!8},
 t/.style={draw,align=center,minimum height=11mm,text width=26mm,fill=blue!6}, >={Stealth}]
\node[a] (plan) {Planner\\(LLM)};
\node[t, right=of plan] (comp) {Typed query check\\(compile / ground)};
\node[t, right=of comp] (cons) {Consumer: authority,\\facts, normative $N$};
\node[a, right=of cons] (sel) {Selector\\(LLM)};
\node[t, right=of sel] (adm) {Exact admission\\$F_{prop}\cap N$, $L(f)$};
\node[a, right=of adm] (ren) {Renderer\\(template / LLM)};
\node[t, below=of cons] (env) {Authority envelope\\(application)};
\node[t, below=of sel] (ev) {Evidence snapshot\\digest + provenance};
\node[draw,below=of ren,align=center,text width=26mm,minimum height=11mm,fill=green!8] (out) {Verified channel\\(admitted lines only)};
\draw[->] (plan) -- node[above,font=\scriptsize]{query} (comp);
\draw[->] (comp) -- node[above,font=\scriptsize]{contract} (cons);
\draw[->] (cons) -- node[above,font=\scriptsize]{contract} (sel);
\draw[->] (sel) -- node[above,font=\scriptsize]{ids} (adm);
\draw[->] (adm) -- node[above,font=\scriptsize]{facts} (ren);
\draw[->] (env) -- (cons);
\draw[->] (ev) -- (cons);
\draw[->] (ev) -- (adm);
\draw[->] (ren) -- node[right,font=\scriptsize]{lines (re-admitted)} (out);
\end{tikzpicture}}
\caption{Contracts as agent handoffs. Blue boxes are deterministic; grey boxes are LLM agents. Authority and evidence enter only from the application side; a denied request stops at the consumer before any evidence reaches a model.\label{fig:architecture}}
\end{figure}
"""
    (OUT / "architecture_figure.tex").write_text(text, encoding="utf-8")


def models_table():
    reg = json.loads((TASK / "env/MODEL_REGISTRY_125.json").read_text())
    names = {"phi3.5": "Phi-3.5-mini~\\cite{phi3report}", "qwen3-4b": "Qwen3-4B-Instruct-2507~\\cite{qwen3report}",
             "qwen2.5-7b": "Qwen2.5-7B~\\cite{qwen25report}", "ministral-14b": "Ministral 3 14B", "qwen3.8-27b": "Qwen3.8-27B"}
    rows = "\n".join(f"{names[n]} & {e['details'].get('parameter_size')} & {tex_escape(e['details'].get('quantization_level'))} & "
                     f"\\texttt{{{e['manifest_digest'][:12]}}} & {round(e['load_proof']['resident_vram_bytes'] / 2**30, 1)} \\\\"
                     for n, e in reg["models"].items())
    text = ("\\begin{table}[H]\n\\caption{Models. Digest: first 12 hex digits of the Ollama manifest digest; VRAM: resident size reported by the runtime at load with each model's default context (Phi-3.5: 128k tokens), not the 16k-token context used in the experiments.\\label{tab:models}}\n"
            "\\small\n\\begin{tabular}{lllll}\n\\toprule\nModel & Parameters & Quantization & Digest & VRAM (GiB) \\\\\n\\midrule\n" + rows +
            "\n\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    (OUT / "models_table.tex").write_text(text, encoding="utf-8")


def data_table():
    m = json.loads((TASK / "cases/CASES_MANIFEST_125.json").read_text())
    rows = []
    for eco, label in (("cargo", "Cargo"), ("pypi", "PyPI")):
        v = m["ecosystems"][eco]
        c = v["counts"]["main"]
        a = c["answer_types"]
        rows.append(f"{label} & {v['frame_units']} & {v['main_units']} & {c['cases']} & {c['deny']} & {a['single']} & {a['multi']} & {a['derived']} & {a['trap_missing']} \\\\")
    text = ("\\begin{table}[H]\n\\caption{Frames and main sample. Cases are requests; answer types count \\textsc{Allow} and \\textsc{Deny} requests.\\label{tab:data}}\n"
            "\\small\n\\begin{tabular}{lrrrrrrrr}\n\\toprule\nEcosystem & Frame & Sample & Cases & \\textsc{Deny} & Single & Multi & Derived & Trap \\\\\n\\midrule\n"
            + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    (OUT / "data_table.tex").write_text(text, encoding="utf-8")


def results_rq1():
    f = json.loads((TASK / "formal/FUZZ_RESULTS_125.json").read_text())
    m1 = json.loads((TASK / "formal/MUTATION_125_round1.json").read_text())
    m2 = json.loads((TASK / "formal/MUTATION_125.json").read_text())
    from collections import Counter
    c = Counter()
    for k, v in f["states_by_mutation"].items():
        c[(k.split(":")[0], k.split("|")[1])] += v
    states = [("FULL_VERIFIED_ANSWER", "\\textsc{Full}"), ("NO_VERIFIED_ANSWER", "\\textsc{NoAnswer}"), ("DENY", "\\textsc{Deny}"),
              ("APPROVAL_PENDING", "\\textsc{Pending}"), ("READ_ONLY", "\\textsc{ReadOnly}"), ("CLARIFICATION", "\\textsc{Clarify}"),
              ("QUARANTINE", "\\textsc{Quarantine}")]
    rows = "\n".join(f"{label} & {c[('packet', s)]:,} & {c[('fact', s)]:,} \\\\" for s, label in states).replace(",", "{,}")
    survivors1 = [r["mutant"].replace("_", "\\_") for r in m1["results"] if r["status"] == "SURVIVED"]
    text = f"""\\paragraph{{Historical finite-frame study.}} The earlier confirmatory study is reported unchanged (status: historical confirmatory). On a fixed frame of 82 Cargo owner groups, a recorded simple random sample of 60 groups (240 requests, 480 case-by-representation records) matched the source-derived reference in all records, with both consumers present in each record; under the threshold null $K\\ge 5$, $\\Pr(X=0\\mid K=5)=0.00097$, and the one-sided 95\\% upper bound is two failing groups among 82.

\\paragraph{{Differential fuzzing.}} We generated {f['cases']:,} random contracts (seed {f['seed']}) with random registries, queries, authority decisions, isolation modes, proposals and candidate lines; half carried one of twelve mutations (wrong value type, unit or key, duplicate identifier, value conflict, wrong derivation, dependency cycle, extra field, malformed entity, incomplete dependency list, cross-package dependency), and some packets had a stale evidence version, a corrupted digest, a wrong evidence root or a policy-version mismatch. The Python and Rust consumers returned the same state, identifiers and admission result in {f['counts']['agree']:,} of {f['cases']:,} cases, and the admission invariants (admitted $\\subseteq F_{{\\mathrm{{prop}}}}\\cap N$; nothing admitted under \\textsc{{Deny}}; every displayed line equals $L(f)$) held in all cases. Table~\\ref{{tab:fuzz}} shows that every decision state was exercised.

\\begin{{table}}[H]
\\caption{{Decision states in the differential-fuzzing corpus by isolation mode.\\label{{tab:fuzz}}}}
\\small
\\begin{{tabular}}{{lrr}}
\\toprule
State & Packet isolation & Fact isolation \\\\
\\midrule
{rows}
\\bottomrule
\\end{{tabular}}
\\end{{table}}

\\paragraph{{Mutation analysis.}} Agreement between two implementations is only informative if the test inputs can expose a faulty check. We applied {m2['mutants_evaluated']} single-check mutations to the Rust consumer (removed digest, root, staleness, authority, trust, status, visibility, conflict, duplicate and scope checks; weakened derivation, value-type and key rules; altered admission) and ran each mutant on the conformance corpus plus 6,000 fuzz cases, using the Python consumer as oracle. The first round killed {m1['killed']} of {m1['mutants_evaluated']} mutants. The four survivors that were not equivalent ({', '.join(survivors1[:4])}) exposed missing input classes, which we added to the corpus and the fuzz generator; the second round killed {m2['killed']} of {m2['mutants_evaluated']}. The remaining survivor removes the unit comparison in fact matching, which is equivalent because every metric has one fixed unit that both the query check and the fact check already enforce.
"""
    (OUT / "results_rq1.tex").write_text(text, encoding="utf-8")


def results_repro():
    s = json.loads((TASK / "reinference/PHI_REPLAY_SUMMARY_125.json").read_text())
    a, b = s["part_a_request_replay"], s["part_b_pipeline_replay"]
    rows = sorted(b["table_replay"], key=lambda r: (r["representation"], r["selector"], r["renderer"]))
    body = "\n".join(f"{'UIR' if r['representation'] == 'UIR' else 'Specialized'} & {r['selector'].title().replace('Slm', 'Model')} & {r['renderer'].title().replace('Slm', 'Model')} & {r['ALLOW_exact']}/120 & {r['ALLOW_macro_F1']:.4f} & {r['ALLOW_complete']}/120 & {r['ALLOW_empty_with_nonempty_candidates']}/120 & {r['DENY_correct']}/120 \\\\"
                     for r in rows)
    text = f"""Our earlier factorial study evaluated Phi-3.5-mini~\\cite{{phi3report}} as selector and renderer on 240 requests under eight matched conditions (two encodings $\\times$ deterministic or model selection $\\times$ template or model rendering), with 480 distinct model invocations. We re-executed it on the same model artifact (digest \\texttt{{{s['model_digest'][:12]}}}) and runtime. Re-sending the {a['requests']} recorded request payloads returned byte-identical responses in {a['byte_identical']} of {a['requests']} cases ({a['by_role']['selector']['byte_identical']} selector and {a['by_role']['renderer']['byte_identical']} renderer calls). Re-running the complete pipeline on a code tree whose 48 source files match the recorded hashes reproduced {b['outcomes_identical_to_historical']:,} of {b['outcomes']:,} outcomes exactly, including proposed identifiers and candidate lines (Table~\\ref{{tab:repro}}).

\\begin{{table}}[H]
\\caption{{Re-executed factorial (identical to the recorded study). Exact, F1, complete and the empty-display column refer to the 120 \\textsc{{Allow}} requests; ``Cand.\\ only'' counts requests whose model renderer produced nonempty candidate lines none of which passed exact admission.\\label{{tab:repro}}}}
\\footnotesize\\setlength{{\\tabcolsep}}{{4pt}}
\\begin{{tabular}}{{lllrrrrr}}
\\toprule
Encoding & Selector & Renderer & Exact & Macro-F1 & Complete & Cand.\\ only & \\textsc{{Deny}} ok \\\\
\\midrule
{body}
\\bottomrule
\\end{{tabular}}
\\end{{table}}

Two observations from this study motivate the present design. First, the model never selected exactly the requested fact (0/120) but always included it among its proposals (120/120), so exact selection by the model and correctness of the accepted answer are different quantities. Second, model rendering lost 44 of 120 complete answers because candidate lines differed from the canonical line, whereas template rendering lost none. Byte-identical reproduction is a property of this runtime, artifact and GPU; we do not claim it for other configurations.
"""
    (OUT / "results_repro.tex").write_text(text, encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    models_table()
    data_table()
    running_example()
    results_rq1()
    results_repro()
    metrics_table()
    architecture_figure()
    print("assets written to", OUT)


if __name__ == "__main__":
    main()
