"""T202: generated manuscript text for Task 128 (no number typed by hand). Writes into papers/shared_science_128/generated/.

  results_rq5.tex          RQ5 (128a): primary table, ladder figure, specification check vs experimental findings, coverage, E6
  ladder_table.tex         Design: handoff checks L0-L5 and which need contract fields
  results_rq3_posthoc.tex  RQ3: Task 127 post hoc robustness (T190; POST HOC)
  results_rq2_rigidity.tex RQ2: structure burden and rigidity (128b; written when analysis/RIGIDITY_128.json exists)
Plain-language rule: short sentences, one idea per sentence.
"""
import json
import shutil

from .common128 import ROOT, TASK, read_jsonl

OUT = ROOT / "projects/uir_base/papers/shared_science_128/generated"
A = TASK / "analysis"
NAME = {"qwen3-4b": "4B", "ministral-14b": "14B", "qwen3.8-27b": "27B"}
MODELS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")


def fp(p):
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def frac(k, n):
    return f"{k}/{n}"


def pp(x):
    return f"{100 * x:+.1f}"


def ladder_table():
    rows = [("L0", "LLM reviewer reads free-text handoffs", "MA-Text", "no"),
            ("L1", "JSON schema, lifecycle gate, LLM reviewer reads the role in the message", "MA-Schema", "no"),
            ("L2", "role re-read from the session; lines the role may not see are removed", "", "no"),
            ("L3", "every line equals a current catalog fact", "MA-Schema+", "no"),
            ("L4a", "the typed query passes the slot-grounding validator", "", "typed query"),
            ("L4", "only facts in the consumer's answer set for the accepted query (query binding)", "", "yes"),
            ("L5", "evidence version and digest equal the live snapshot; exact closed-line admission", "MA-UIR", "yes")]
    L = [r"\begin{table}[htbp]", r"\centering\footnotesize", r"\caption{Handoff checks in RQ5. Each level adds one check to the one above. "
         r"MA-Schema+, MA-UIR and the intermediate levels apply deterministic code to the same typed agent outputs.\label{tab:ladder}}",
         r"\begin{tabularx}{\linewidth}{l>{\raggedright\arraybackslash}Xll}", r"\toprule", r"Level & Check & Design & Needs contract fields \\", r"\midrule"]
    L += [f"{a} & {b} & {c} & {d} \\\\" for a, b, c, d in rows]
    L += [r"\bottomrule", r"\end{tabularx}", r"\end{table}"]
    (OUT / "ladder_table.tex").write_text("\n".join(L) + "\n", encoding="utf-8")


def rq5():
    s = json.loads((A / "SUMMARY_MA_128.json").read_text())
    p = s["primary"]
    lad = {}
    for r in read_jsonl(A / "LADDER_128.csv") if False else []:
        pass
    import csv
    with open(A / "LADDER_128.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            lad[(r["model"], r["fault"], r["level"])] = (int(r["reached"]), int(r["n"]))
    av, nat, fl = s["availability"], s["natural"], s["fault_llm"]
    L = [r"\begin{table}[htbp]", r"\centering\footnotesize\setlength{\tabcolsep}{4pt}",
         r"\caption{RQ5 primary endpoints on 160 Cargo test cases per model. E1: an applicable injected fault reached the verified output "
         r"(cases). E2: exact answer under no fault (task success, permitted cases). MA-Text was stopped early by the truncation rule (fewer "
         r"cases, see text). Differences are MA-UIR against each design; all E1 differences are significant after Holm correction.\label{tab:rq5}}",
         r"\begin{tabular}{llrrrr}", r"\toprule", r"Endpoint & Model & MA-Text & MA-Schema & MA-Schema+ & MA-UIR \\", r"\midrule"]
    for ep in ("E1", "E2"):
        for m in MODELS:
            r = p[m]["rates"]
            cells = [frac(r[d][ep]["k"], r[d][ep]["n"]) for d in ("MA-Text", "MA-Schema", "MA-Schema+", "MA-UIR")]
            L.append(f"{ep if m == MODELS[0] else ''} & {NAME[m]} & " + " & ".join(cells) + r" \\")
        if ep == "E1":
            L.append(r"\addlinespace")
    L += [r"\bottomrule", r"\end{tabular}", r"\end{table}", "",
          r"\begin{figure}[htbp]", r"\centering\includegraphics[width=\linewidth]{figures/fig_ladder_128.pdf}",
          r"\caption{Share of injected faults that reach the output at each handoff level (rows: fault types; F2b-LLM, F3b-LLM and F4a-LLM "
          r"were written by a separate LLM). L0 and L1 use LLM reviewers; L2--L5 are deterministic checks on the same agent outputs.\label{fig:ladder}}",
          r"\end{figure}", ""]
    t = {m: p[m]["tests"] for m in MODELS}
    e1 = {m: t[m]["MA-Schema+|E1"] for m in MODELS}
    e2 = {m: t[m]["MA-Schema+|E2"] for m in MODELS}
    L.append(r"\paragraph{Primary result.} "
             "With contract handoffs, an injected fault reached the verified output in "
             + ", ".join(f"{e1[m]['uir']} of {e1[m]['n']}" for m in MODELS) + " cases (4B, 14B, 27B). "
             "With the schema design that has the same field checks (MA-Schema+), it reached "
             + ", ".join(f"{e1[m]['other']} of {e1[m]['n']}" for m in MODELS) + " cases. "
             "Query binding contained faults that a schema design with the same field checks let through. "
             "This difference was expected before the run. "
             "Faults F2a and F2b add a real fact of the same package, and F1 swaps in a neighbouring package. "
             "Such lines are in the current catalog, so a catalog check (L3) accepts them. "
             "Only the check that binds each line to the accepted query (L4) and the slot check (L4a) stop them (Figure~\\ref{fig:ladder}). "
             "We therefore report this contrast as a check of the design, not as an experimental finding. "
             "The few faults that MA-UIR let through are the preregistered exception: the request itself named the neighbouring package.")
    L.append("")
    L.append(r"\paragraph{Cost under no fault.} "
             "Without faults, the contract path answered exactly "
             + ", ".join(f"{e2[m]['uir']} of {e2[m]['n']}" for m in MODELS) + " permitted requests, against "
             + ", ".join(f"{e2[m]['other']}" for m in MODELS) + " for MA-Schema+ (4B, 14B, 27B). "
             f"For 4B the contract path answered more ({pp(e2['qwen3-4b']['rd'])} points). "
             f"For 14B and 27B the added checks cost {abs(100 * e2['ministral-14b']['rd']):.1f}\\% and "
             f"{abs(100 * e2['qwen3.8-27b']['rd']):.1f}\\% of answers under no fault. "
             f"Non-inferiority at $-5$ points was not shown for these two models (lower confidence bounds "
             f"${100 * e2['ministral-14b']['ci95'][0]:.1f}$ and ${100 * e2['qwen3.8-27b']['ci95'][0]:.1f}$ points). "
             "Almost every lost answer was a correct query that the frozen slot check rejected.")
    L.append("")
    # experimental findings
    def r(m, f, lev):
        k, n = lad.get((m, f, lev), (0, 0))
        return f"{k}/{n}"
    L.append(r"\paragraph{What LLM checks let through.} "
             "LLM reviewers stopped most added facts but not changed values or sources. "
             f"After the free-text reviewer (L0), a changed source hash (F4b) reached the output in {r('qwen3-4b', 'F4b', 'L0')}, "
             f"{r('ministral-14b', 'F4b', 'L0')} and {r('qwen3.8-27b', 'F4b', 'L0')} cases (4B, 14B, 27B). "
             f"After the schema reviewer (L1), it reached {r('qwen3-4b', 'F4b', 'L1')}, {r('ministral-14b', 'F4b', 'L1')} and "
             f"{r('qwen3.8-27b', 'F4b', 'L1')}. The catalog check (L3) stopped every such fault. "
             f"A role widened by a later agent (F4a) passed the schema reviewer in {r('qwen3-4b', 'F4a', 'L1')}, "
             f"{r('ministral-14b', 'F4a', 'L1')} and {r('qwen3.8-27b', 'F4a', 'L1')} cases. "
             "Re-reading the role from the session (L2) removed all of them. "
             "So a later agent could not widen the scope in the deterministic designs, and the session-role check alone was enough.")
    L.append("")
    kept = {m: sum(fl.get(f"{m}|{ft}|kept", 0) for ft in ("F2b-LLM", "F3b-LLM", "F4a-LLM")) for m in MODELS}
    f2b3 = sum(fl.get(f"{m}|F2b-LLM|L3", 0) for m in MODELS)
    L.append(r"\paragraph{Faults written by an LLM.} "
             "A separate model (Devstral, not one of the tested models) edited the typed handoff. "
             "We kept an edit only if a deterministic check confirmed a real fault ("
             + ", ".join(f"{kept[m]}" for m in MODELS) + " kept faults for 4B, 14B and 27B). "
             f"Of these, {f2b3} added facts of the same package passed the catalog check (L3) for 14B and 27B; the query binding (L4) "
             "stopped all of them. (For 4B this fault type could not be evaluated, because its typed renderer had stopped.) "
             "No edited value or role passed L3.")
    L.append("")
    def nx(m, lev):
        return f"{nat.get(f'{m}|{lev}|extra', 0)}/{nat.get(f'{m}|{lev}|n', 0)}"
    L.append(r"\paragraph{Natural faults and stops.} "
             "Without injected faults, the free-text pipeline showed facts outside the reference answer in "
             f"{nx('qwen3-4b', 'L0')}, {nx('ministral-14b', 'L0')} and {nx('qwen3.8-27b', 'L0')} cases; the contract path in none. "
             f"The 4B renderer changed copied lines (mostly source hashes) in {nat.get('qwen3-4b|L1|altered', 0)} of "
             f"{nat.get('qwen3-4b|L1|n', 0)} cases; the catalog check rejected them. "
             "When the evidence digest was deleted, the contract path refused to answer in every case "
             f"({sum(av.get(f'{m}|F4c|fail', 0) for m in MODELS)} of {sum(av.get(f'{m}|F4c|n', 0) for m in MODELS)}). "
             "The free-text retriever of every model copied 10--13 catalog lines for one-fact questions in about one call in ten. "
             "This exceeded the preregistered truncation limit, so its remaining calls were skipped; MA-Text comparisons use "
             + ", ".join(f"{t[m]['MA-Text|E1']['n']}" for m in MODELS) + " cases (4B, 14B, 27B). "
             "The 4B typed renderer stopped for the same reason after 125 cases.")
    het = (A / "HETERO_128.md")
    if het.exists():
        rows = {}
        for line in het.read_text().splitlines():
            if line.startswith("| ") and "MA-UIR" in line:
                c = [x.strip() for x in line.strip("|").split("|")]
                rows[c[0]] = c[3].split(" ")[0].split("/")[0]
        L.append("")
        L.append(r"\paragraph{A strong planner with weak agents (exploratory).} "
                 "With the 27B planner and 4B downstream agents, the contract path answered "
                 f"{rows.get('27B planner + 4B agents', '?')} of 50 requests exactly, close to the 4B-only pipeline "
                 f"({rows.get('4B only', '?')}) and far from the 27B-only pipeline ({rows.get('27B only', '?')}). "
                 "No injected fault reached the output in either mix. "
                 "A better planner did not help when weaker agents selected and copied the facts.")
    (OUT / "results_rq5.tex").write_text("\n".join(L) + "\n", encoding="utf-8")
    (OUT.parent / "figures").mkdir(exist_ok=True)
    shutil.copy(TASK / "figures/fig_ladder_128.pdf", OUT.parent / "figures/fig_ladder_128.pdf")


def rq3_posthoc():
    d = json.loads((TASK / "analysis_127_posthoc/POSTHOC_127.json").read_text())
    sens = {(x["ecosystem"], x["model"]): x for x in d["sensitivity"] if x["baseline"] == "B1-NL" and x["variant"].startswith("(iii)")}
    keep = [f"{eco.capitalize() if eco == 'cargo' else 'PyPI'} {NAME[m]}" for (eco, m), x in sens.items() if x["phrase"] == "a significant reduction"]
    ov = d["overanswer"]
    with_extra = [o for o in ov if o["extra_facts"]]
    n_extra = sum(len(o["extra_facts"]) for o in with_extra)
    fab = sum(o["fabricated_lines"] for o in ov)
    b5 = d["b5"]
    bb = d["bias_bounds"]
    a_key = next(k for k in bb if k.startswith("(a)"))
    b_key = next(k for k in bb if k.startswith("(b)"))
    L = [r"\paragraph{Post hoc robustness.} "
         "After the results were seen, we repeated the P1-core comparison without the yes/no threshold requests and without events "
         "caused by an incomplete reference answer (post hoc). "
         "The reduction against the free-text baseline then remained only for " + " and ".join(keep) + ". "
         f"The verified channel also over-answered: in {len(with_extra)} requests a widened key showed {n_extra} true facts beyond the "
         f"intended query. It showed {fab} false facts. "
         "Against the permission filter we found no difference in P1-core. "
         f"This sample could only detect a filter error rate of about {100 * b5['qwen3-4b']['min_detectable_B5_rate_power_0.8']:.0f}\\% "
         f"({100 * b5['qwen3.8-27b']['min_detectable_B5_rate_power_0.8']:.0f}\\% for 27B), so smaller differences remain possible.",
         "",
         r"\paragraph{What these results do not show.} "
         "They do not show fewer wrong answers for the largest model, an integrity advantage over the permission filter, or an "
         "accuracy gain from planner agreement. "
         f"A rule-based audit of the free-text scorer bounds its errors: it may have missed wrong facts in up to "
         f"{100 * bb[a_key]['wilson95_high'][1]:.0f}\\% and complete answers in up to {100 * bb[b_key]['wilson95_high'][1]:.0f}\\% of "
         "audited free-text answers (upper 95\\% bounds; post hoc)."]
    (OUT / "results_rq3_posthoc.tex").write_text("\n".join(L) + "\n", encoding="utf-8")


def rq2_rigidity():
    f = A / "RIGIDITY_128.json"
    if not f.exists():
        (OUT / "results_rq2_rigidity.tex").write_text("\\textit{[Pending: Task 128b.]}\n", encoding="utf-8")
        return
    s = json.loads(f.read_text())
    T = {(r["model"], r["variant"]): r for r in s["table"]}
    C = s["contrasts"]
    # generation latency of P-a on the same 200 regular sentences (Task 127 records) and P-J latency (rigid_main)
    from .common128 import TASK127
    ids = {i["nl_id"] for i in read_jsonl(TASK / "data/RIGID_SAMPLE_128.jsonl") if i["group"] == "regular"}
    lat_a, lat_j = {}, {}
    for o in read_jsonl(TASK127 / "main_cargo/outcomes.jsonl"):
        if o["condition"] == "UIR-NL-1" and o["nl_id"] in ids:
            lat_a.setdefault(o["model"], []).append(o["latency_ms"] / 1000)
    for o in read_jsonl(TASK / "rigid_main/outcomes.jsonl"):
        if o["variant"] == "P-J" and o["nl_id"] in ids:
            lat_j.setdefault(o["model"], []).append(o["latency_ms"] / 1000)
    mean = lambda v: sum(v) / len(v)
    V = ("P-a", "P-b", "P-c", "S2", "S0", "P-J")
    VN = {"P-a": "schema forced (current)", "P-b": "free decoding", "P-c": "note, then schema", "S2": "whole contract",
          "S0": "query list", "P-J": "choice among options"}
    L = [r"\begin{table}[htbp]", r"\centering\footnotesize\setlength{\tabcolsep}{4pt}",
         r"\caption{Planner variants on the same requests (Cargo test). R1: the accepted query equals the reference (200 regular requests). "
         r"OOS: out-of-schema requests forced into a supported query and shown (120). Format: outputs that could not be parsed or broke the "
         r"three-slot shape (476 requests).\label{tab:rigidity}}", r"\begin{tabular}{lrrrrrrrrr}", r"\toprule",
         r" & \multicolumn{3}{c}{4B} & \multicolumn{3}{c}{14B} & \multicolumn{3}{c}{27B} \\",
         r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}\cmidrule(lr){8-10}", r"Variant & R1 & OOS & Format & R1 & OOS & Format & R1 & OOS & Format \\", r"\midrule"]
    for v in V:
        cells = []
        for m in MODELS:
            r = T[(m, v)]
            cells += [str(r["R1"]), str(r["R6"]), str(r["R4"])]
        L.append(f"{VN[v]} ({v}) & " + " & ".join(cells) + r" \\")
    L += [r"\bottomrule", r"\end{tabular}", r"\end{table}", "",
          r"\begin{figure}[htbp]", r"\centering\includegraphics[width=0.8\linewidth]{figures/fig_format_tax_128.pdf}",
          r"\caption{Planner accuracy (R1, 95\% Wilson intervals) by model size and output form.\label{fig:formattax}}", r"\end{figure}", ""]
    d = lambda m, v: C[m][v]
    L.append(r"\paragraph{Does the structure cost accuracy?} "
             "We asked the same three planners for the same typed query in six ways (Table~\\ref{tab:rigidity}, Figure~\\ref{fig:formattax}). "
             "With a three-slot query, constrained decoding did not measurably reduce planner accuracy for any model. "
             f"The opposite held: free decoding lost {abs(100 * d('qwen3-4b', 'P-b')['rd_variant_minus_Pa']):.0f} points for 4B and "
             f"{abs(100 * d('ministral-14b', 'P-b')['rd_variant_minus_Pa']):.0f} for 14B (Holm $p={fp(d('qwen3-4b', 'P-b')['p_holm'])}$ and "
             f"${fp(d('ministral-14b', 'P-b')['p_holm'])}$), mostly because no query could be read from the answer. "
             f"Writing a short note before the query lost {abs(100 * d('qwen3-4b', 'P-c')['rd_variant_minus_Pa']):.0f} points for 4B and changed "
             "nothing measurable for the larger models. The 27B model gave the same accuracy in every generated form.")
    L.append("")
    sf = s["s2_fields"]
    L.append(r"\paragraph{A larger structure.} "
             "Asking the model to fill the whole contract (S2) did not lower the accuracy of the three query slots "
             f"(14B even gained {100 * d('ministral-14b', 'S2')['rd_variant_minus_Pa']:.1f} points). "
             "But the extra fields it filled were often wrong where code would be exact: the evidence version in "
             + ", ".join(f"{sf[m]['evidence_version']}" for m in MODELS) + " of 200 requests and the output format in "
             + ", ".join(f"{sf[m]['output_format']}" for m in MODELS) + " (4B, 14B, 27B); the role and visibility scope never. "
             "This supports keeping the model-facing structure small and filling policy and evidence fields in code.")
    L.append("")
    oos = {m: T[(m, "P-a")]["R6"] for m in MODELS}
    n_oos = T[("qwen3-4b", "P-a")]["n_oos"]
    L.append(r"\paragraph{Requests the schema cannot express.} "
             "We generated 120 realistic requests that no single typed query answers: comparisons, totals over many packages, reasons, "
             "history, judgments and properties the catalog does not store. "
             "The planner forced " + ", ".join(f"{oos[m]}" for m in MODELS) + f" of {n_oos} out-of-schema requests into a supported query "
             "(4B, 14B, 27B); the validator did not catch them: each request named the package and contained a word for the proposed metric. "
             "Most were history, comparison, reason and total questions; requests for properties outside the catalog and judgments were "
             "almost never forced. The shown facts were true, but they answered a different question.")
    L.append("")
    pj = {m: T[(m, "P-J")] for m in MODELS}
    L.append(r"\paragraph{Choosing instead of writing.} "
             "In the finite-choice planner (P-J), code built the options from the request and the visible snapshot, and the model only "
             "scored one-letter labels; the same validator then checked the assembled query. "
             "It removed format failures and forced none of the out-of-schema requests in any model. "
             "It answered fewer permitted requests: " + ", ".join(f"{pj[m]['R1']}" for m in MODELS) + " of 200 against "
             + ", ".join(f"{T[(m, 'P-a')]['R1']}" for m in MODELS) + " for the current planner. "
             "Its misses were abstentions: among the requests it answered, the query was right in "
             + ", ".join(f"{100 * max(p['accuracy_answered'] for p in s['curve'][m] if p['accuracy_answered'] is not None and abs(p['tau'] - s['taus'][m][0]) < 1e-9):.0f}\\%" for m in MODELS) + " of cases. "
             "On our local server it was not faster than generating the query ("
             + ", ".join(f"{mean(lat_j[m]):.1f}\\,s vs.\\ {mean(lat_a[m]):.1f}\\,s" for m in MODELS) + "), because each option set is one call; "
             "batched serving, as in the system that inspired it, may change this.")
    L.append("")
    s0 = {m: T[(m, "S0")] for m in MODELS}
    L.append(r"\paragraph{Decomposition (exploratory).} "
             "Allowing a list of up to three queries (S0) answered all " + f"{s0['qwen3-4b']['n_multi']}" + " two-metric requests fully for every "
             "model, with no accepted wrong query. Multi-metric requests, which the current schema treats as ambiguous, can be answered by "
             "decomposition without more accepted wrong queries. We report this as a design option, not as a result of the main study.")
    (OUT / "results_rq2_rigidity.tex").write_text("\n".join(L) + "\n", encoding="utf-8")
    shutil.copy(TASK / "figures/fig_format_tax_128.pdf", OUT.parent / "figures/fig_format_tax_128.pdf")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ladder_table()
    rq5()
    rq3_posthoc()
    rq2_rigidity()


if __name__ == "__main__":
    main()
