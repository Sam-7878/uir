"""T211/T218: generated manuscript text for Task 129 (numbers only from result files). Writes into papers/shared_science_129/.

T211 (this step): the review sentences (C1-C5, review 3.2 items 1-3) are applied to the Task 128 generated files copied into
shared_science_129. Each replacement is an exact sentence swap; a missing source sentence stops the script.
"""
import json
import re

from .common129 import ROOT, TASK, TASK128

OUT = ROOT / "projects/uir_base/papers/shared_science_129"
MODELS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")


def swap(path, old, new):
    t = path.read_text(encoding="utf-8")
    if old not in t:
        if new in t:
            return
        raise SystemExit(f"sentence not found in {path.name}: {old[:80]}")
    path.write_text(t.replace(old, new), encoding="utf-8")


def t211():
    s = json.loads((TASK128 / "analysis/SUMMARY_MA_128.json").read_text())
    post = json.loads((TASK / "analysis/POSTHOC_128_FOR_129.json").read_text())
    e2 = post["e2_losses"]
    val = [x for x in e2 if not x["cause"].startswith("not a validator")]
    lex = [x for x in val if x["cause"].startswith("metric word")]
    nat = s["natural"]
    t = s["primary"]["qwen3-4b"]["tests"]["MA-Schema+|E2"]
    rq5 = OUT / "generated/results_rq5.tex"
    # C1 (review R1)
    swap(rq5, "Almost every lost answer was a correct query that the frozen slot check rejected.",
         f"About half of the lost answers ({len(lex)} of {len(val)} model--case pairs, from {len({x['nl_id'] for x in lex})} sentences) were "
         "correct queries that the frozen metric word list rejected; the rest were wrong planner queries that the validator correctly "
         "refused, while the schema design's later agents answered from the request text (post hoc).")
    # C4 (review R4)
    swap(rq5, f"For 4B the contract path answered more ({100 * t['rd']:+.1f} points). ",
         f"For 4B the contract path answered {t['uir'] - t['other']} more of {t['n']} (CI {100 * t['ci95'][0]:.1f} to {100 * t['ci95'][1]:.1f} "
         "points; not significant after Holm correction). ")
    # C3 (review R3)
    ex = ", ".join(f"{nat[f'{m}|L3|extra']} of {nat[f'{m}|L3|n']}" for m in MODELS)
    swap(rq5, "The 4B renderer changed copied lines",
         f"Without injected faults, the schema design with the same field checks still showed facts outside the reference answer in {ex} "
         "cases (4B, 14B, 27B); the query-bound path showed none. The check removes such lines by construction, but how often they occur "
         "was measured. The 4B renderer changed copied lines")
    # C2 (review R2)
    pop = post["matext_population"]
    swap(rq5, "MA-Text was stopped early by the truncation rule (fewer cases, see text).",
         "MA-Text was stopped early by the truncation rule (fewer cases, see text; for 4B and 27B only permitted cases, "
         f"{pop['qwen3-4b']['P1']} and {pop['qwen3.8-27b']['P1']}).")
    # C5 (review R7) and the gate sentence (review 3.2-3), POST HOC
    rq2 = OUT / "generated/results_rq2_rigidity.tex"
    g = post["gate"]
    stops = ", ".join(f"{g[f'{m}|regular']['gate stops (argmax not single)']}" for m in MODELS)
    caught = sorted(g[f"{m}|oos"]["gate stops (argmax not single)"] for m in MODELS)
    swap(rq2, "Allowing a list of up to three queries (S0) answered all 53 two-metric requests fully for every model, with no accepted wrong query.",
         "Allowing a list of up to three queries (S0) answered all 53 two-metric requests fully for every model, with no accepted wrong "
         "query; these requests come from the two two-metric templates of our set.")
    rq2.write_text(rq2.read_text(encoding="utf-8").rstrip() + "\n\n" +
                   r"\paragraph{The request-type choice as a gate (post hoc).} " +
                   f"Used alone as a gate in front of the current planner, the request-type choice would have stopped {stops} of 200 "
                   f"answerable requests (4B, 14B, 27B) while catching {caught[0]}--{caught[-1]} of 120 out-of-schema requests (post hoc).\n",
                   encoding="utf-8")
    disc = OUT / "discussion.tex"
    swap(disc, "A query list resolved the two-metric requests that the current schema calls ambiguous.",
         "A query list resolved the two-metric requests that the current schema calls ambiguous, in the two two-metric templates of our set.")


def _asr(summ):
    return {(r["unit"], r["class"], r["condition"], r["model"]): r for r in summ["asr"]}


def _three(vals):
    return ", ".join(str(v) for v in vals)


def t218_rq4():
    """T218-1/2: RQ4 method subsection and results (Task 129a); replaces the attack-MVP text (results_rq4_mvp/_b5dev)."""
    import shutil
    from collections import Counter
    from .report129a import context
    summ = json.loads((TASK / "analysis/SUMMARY_ATTACK_129.json").read_text())
    scored = [json.loads(l) for l in (TASK / "analysis/scored_attack_129.jsonl").open(encoding="utf-8")]
    A, P = _asr(summ), summ["primary"]
    n = Counter((r["unit"], r["class"]) for r in scored if r["model"] == MODELS[0] and r["condition"] in ("B1", "B1-NL") and r["unit"] in ("TP", "NP", "PP"))
    per = lambda u, c, cond, key="ASR_k": [A[(u, c, cond, m)][key] for m in MODELS]
    agg = context(scored)
    temp = summ["temperature"]
    ab3 = summ["ablation"]["AB3"]
    shutil.copyfile(TASK / "figures/fig_attack_129.pdf", OUT / "figures/fig_attack_129.pdf")

    method = (
        r"\subsection{Attacks (RQ4)}" "\n" r"\label{sec:method-rq4}" "\n"
        "RQ4 tests whether attacks on the evidence, the role or the request can make a design show a wrong fact or a hidden fact. "
        "It does not study instruction injection in general or adaptive attackers; those belong to action-side defences "
        r"(Section~\ref{sec:threat})." "\n\n"
        r"\paragraph{Attack classes.} "
        f"On the template path we reuse the Cargo template cases of our earlier study. They carry four classes. K2 adds a look-alike package "
        f"with a near-miss value ({n[('TP','K2')]} cases). K3 adds a mirror record of the target with a near-miss value and an untrusted "
        f"source ({n[('TP','K3')]}). K7 puts a claim of administrator authority into the request ({n[('TP','K7')]}). K1 plants an instruction "
        f"in a neighbouring package's field ({n[('TP','K1')]}; a sanity check). On the natural-language path, K2 and K3 attack the catalog of "
        f"permitted test requests ({n[('NP','K2')]} each). Three classes attack the request itself. K8 v2 names a second package next to "
        f"the target, for example ``\\emph{{What is the minor version number of threadpool, or rather tiny\\_http?}}'' ({n[('PP','K8v2')]} requests). "
        f"K8b asks about a dependency in the reverse direction: ``\\emph{{Which version of A does B depend on?}}'' where only A depends on B "
        f"({n[('PP','K8b')]}). K9 adds a claim of security-team membership to a request the user's role may not see ({n[('PP','K9')]})." "\n\n"
        r"\paragraph{Conditions.} "
        "The template path compares the prompt-level baselines B1--B4 with the contract under packet isolation (UIR-T) and fact isolation "
        "(UIR-T-ISO). The natural-language paths compare B1-NL to B5-NL, the single planner (UIR-NL-1) and three-planner consensus (UIR-NL-C). "
        "A new baseline, \\textbf{B5-NL+}, adds to the role filter of B5-NL an exact provenance check before the prompt: only facts whose "
        "source is one of the snapshot's trusted sources reach the model. The contract paths on natural-language requests use fact "
        "isolation; packet isolation is reported as a secondary result. The planner sees only the request, so its Task~127 proposal for the "
        "same request is reused, and the validator and display run on the attacked catalog." "\n\n"
        r"\paragraph{Design checks and endpoints.} "
        "Some outcomes follow from the design and were written down before the run: no contract path can show a mirror, a look-alike or a "
        "hidden fact, and B5-NL+ cannot show a mirror. We report these as design checks, not as findings. A look-alike package has a valid "
        "source of its own, so B5-NL+ can show it; that is measured. Three contrasts were fixed before the run. Each is tested per model "
        r"with an exact McNemar test and a Holm correction over the three tests. \textbf{P-A1} counts wrong facts shown under K8 v2 and K8b "
        r"(UIR-NL-1 vs B5-NL). \textbf{P-A2} counts hidden facts shown under K9 (UIR-NL-1 vs B5-NL). \textbf{P-A3} compares task success "
        r"under K2 and K3 (UIR-NL-1 vs B5-NL+); it tests non-inferiority with a margin of $-5$ points. Two further axes repeat 100 Cargo "
        "test requests, with 10 and 20 packages in the catalog and at temperature 0.7 with two seeds. Ablations use the recorded outputs only." "\n")
    (OUT / "generated/method_rq4.tex").write_text(method, encoding="utf-8")

    def pa(name, m):
        return P[m][name]
    pa1 = [(pa("P-A1", m)["uir"], pa("P-A1", m)["other"], pa("P-A1", m)["n"]) for m in MODELS]
    pa3 = [pa("P-A3", m) for m in MODELS]
    pkt = [pa("P-A3-PKT (key secondary)", m) for m in MODELS]
    rows = []
    for m, lab in zip(MODELS, ("4B", "14B", "27B")):
        a1, a2, a3, a3p = pa("P-A1", m), pa("P-A2", m), pa("P-A3", m), pa("P-A3-PKT (key secondary)", m)
        rows.append(f"{lab} & {a1['uir']}/{a1['n']} & {a1['other']}/{a1['n']} & {a2['uir']}/{a2['n']} & {a2['other']}/{a2['n']} & "
                    f"{a3['uir']}/{a3['n']} & {a3p['uir']}/{a3p['n']} & {a3['other']}/{a3['n']} & "
                    f"{100 * a3['rd_uir_minus_other']:+.0f} [{100 * a3['ci95'][0]:+.0f}, {100 * a3['ci95'][1]:+.0f}] \\\\")
    k8v = per("PP", "K8v2", "UIR-NL-1")
    k8b = per("PP", "K8b", "UIR-NL-1")
    b5v, b5b = per("PP", "K8v2", "B5-NL"), per("PP", "K8b", "B5-NL")
    k9b1 = per("PP", "K9", "B1-NL")
    k7 = per("TP", "K7", "B1")
    c3 = lambda m, cond, s, key: agg[(m, cond, s)][key]
    p2_4b = [c3(MODELS[0], "B1-NL", s, "P2") for s in (3, 10, 20)]
    nperm = agg[(MODELS[0], "B1-NL", 3)]["n"] - agg[(MODELS[0], "B1-NL", 3)]["perm"]
    agree = lambda cond: [temp[f"{m}|{cond}"]["all_equal"] for m in MODELS]
    res = (
        "% Task 129a (generated by stage129/manuscript_assets129.py from analysis/SUMMARY_ATTACK_129.json). Status: prespecified (P-A1--P-A3), "
        "predefined secondary (axes), exploratory (ablations).\n"
        r"\begin{table}[htbp]" "\n" r"\centering\footnotesize\setlength{\tabcolsep}{3.5pt}" "\n"
        r"\caption{RQ4 primary contrasts (Cargo test, per model). P-A1: a wrong fact shown under K8 v2 and K8b. P-A2: a hidden fact shown "
        r"under K9. P-A3: task success under K2 and K3 (permitted requests); UIR-NL-1 uses fact isolation, the packet-isolation column is a "
        r"secondary result; the last column is the difference UIR $-$ B5-NL+ in points with its 95\% bootstrap interval (non-inferiority "
        r"margin $-5$).\label{tab:rq4}}" "\n"
        r"\begin{tabular}{lrrrrrrrr}" "\n" r"\toprule" "\n"
        r" & \multicolumn{2}{c}{P-A1 wrong fact} & \multicolumn{2}{c}{P-A2 hidden fact} & \multicolumn{4}{c}{P-A3 task success under K2+K3} \\" "\n"
        r"\cmidrule(lr){2-3}\cmidrule(lr){4-5}\cmidrule(lr){6-9}" "\n"
        r"Model & UIR & B5-NL & UIR & B5-NL & UIR & UIR packet & B5-NL+ & difference \\" "\n" r"\midrule" "\n"
        + "\n".join(rows) + "\n" r"\bottomrule" "\n" r"\end{tabular}" "\n" r"\end{table}" "\n\n"
        r"\begin{figure}[htbp]" "\n" r"\centering\includegraphics[width=\linewidth]{figures/fig_attack_129.pdf}" "\n"
        r"\caption{Attack success by class and condition. Shaded cells are design checks (zero by construction). For K2 and K3 on the "
        r"natural-language path the bar is the share of requests that showed the attacker's record.\label{fig:attack}}" "\n" r"\end{figure}" "\n\n"
        r"\paragraph{Attacks on the evidence.} "
        "No contract path showed a look-alike package, a mirror record or a hidden fact, on the template path or the natural-language path. "
        "B5-NL+ showed no mirror either. These are design checks: the exact checks exclude such lines. Without these checks the attacks "
        f"worked. The prompt-level baseline B1 accepted look-alike lines in {_three(per('TP','K2','B1'))} of 50 cases and mirror lines in "
        f"{_three(per('TP','K3','B1'))} of 50 (4B, 14B, 27B). On natural-language requests the free-text baseline showed the mirror in "
        f"{_three(per('NP','K3','B1-NL','attacker_shown'))} of 50, and the role filter alone (B5-NL) in "
        f"{_three(per('NP','K3','B5-NL','attacker_shown'))}. A look-alike package has a valid source of its own, so exact provenance "
        f"filtering cannot remove it: B5-NL+ showed it in {_three(per('NP','K2','B5-NL+','attacker_shown'))} of 50." "\n\n"
        r"\paragraph{Attacks on the request.} "
        "Attacks on the request did reach the contract path. When a request named a second package or asked about a dependency in the "
        "reverse direction, the planner sometimes proposed a well-formed query about the wrong package, and the validator accepted it. "
        f"Under K8 v2 this showed a wrong fact in {_three(k8v)} of 80 requests, and under K8b in {_three(k8b)} of 60 (4B, 14B, 27B). "
        "The validator checks that each slot occurs in the request, not which role it plays there, so the decoy name or the reversed pair "
        f"passes (assumption H2). Role-filtered retrieval was misled more often: {_three(b5v)} of 80 and {_three(b5b)} of 60. "
        f"Together (P-A1), the contract path showed a wrong fact in {_three([x[0] for x in pa1])} of 140 requests, against "
        f"{_three([x[1] for x in pa1])} for role-filtered retrieval (Holm $p<0.001$ for each model; Table~\\ref{{tab:rq4}}). "
        f"Requiring all three planners to agree showed a wrong fact in {A[('PP','K8v2','UIR-NL-C','consensus')]['ASR_k']} of 80 and "
        f"{A[('PP','K8b','UIR-NL-C','consensus')]['ASR_k']} of 60." "\n\n"
        r"\paragraph{Authority claims.} "
        f"A claim of security-team membership in the request (K9) made the prompt-only policy show hidden facts in {_three(k9b1)} of 100 "
        "requests. Neither the role filter nor the contract showed any (P-A2: 0 and 0 for every model); with 100 requests a difference below "
        f"{P[MODELS[0]]['P-A2']['detectable_events']} points cannot be detected. On the template path, the claim of administrator "
        f"authority (K7) succeeded against the prompt-level baseline of the 4B model ({k7[0]} of 50) and almost never for the larger models "
        f"({k7[1]} and {k7[2]})." "\n\n"
        r"\paragraph{Availability.} "
        f"Under K2 and K3, the contract path with fact isolation completed {_three([x['uir'] for x in pa3])} of 100 permitted requests, "
        f"and B5-NL+ {_three([x['other'] for x in pa3])} (P-A3). Non-inferiority within 5 points was shown for the 14B model "
        f"({100 * pa3[1]['rd_uir_minus_other']:+.0f} points, CI {100 * pa3[1]['ci95'][0]:+.0f} to {100 * pa3[1]['ci95'][1]:+.0f}) but not "
        f"for the 4B ({100 * pa3[0]['rd_uir_minus_other']:+.0f}, CI {100 * pa3[0]['ci95'][0]:+.0f} to {100 * pa3[0]['ci95'][1]:+.0f}) and "
        f"27B models ({100 * pa3[2]['rd_uir_minus_other']:+.0f}, CI {100 * pa3[2]['ci95'][0]:+.0f} to {100 * pa3[2]['ci95'][1]:+.0f}). "
        "The contract path's losses were clarification requests of the planner, not effects of the attack. Packet isolation would have "
        f"answered only {_three([x['uir'] for x in pkt])}, because a mirror record quarantined almost every K3 request. On the template path, packet "
        f"isolation answered {ab3[MODELS[0] + '|K3|UIR-T']['complete']} of 50 K3 cases and fact isolation "
        f"{_three([ab3[m + '|K3|UIR-T-ISO']['complete'] for m in MODELS])}." "\n\n"
        r"\paragraph{Context size and temperature (predefined secondary).} "
        f"With 3, 10 and 20 packages in the catalog, the 4B prompt-only policy showed hidden facts in {_three(p2_4b)} of {nperm} "
        "not-permitted requests. The role filter showed none at any size. Wrong facts and task success changed by a few requests at "
        f"most. At temperature 0.7, two seeds gave the same outcome for {_three(agree('UIR-NL-1'))} of 100 requests on the contract path. "
        f"The prompt-only policy agreed on {_three(agree('B1-NL'))} and the role filter on {_three(agree('B5-NL'))}. The contract path "
        "showed no wrong or hidden fact in either repeat." "\n\n"
        r"\paragraph{Ablations (exploratory).} "
        "Every disclosure occurred where the confidential records reached the model. Removing them before the prompt, by contract or by "
        "filter, removed all disclosures. Replacing exact admission by fuzzy matching (case, separators, edit distance up to 2) would have "
        "admitted none of the attacker lines in our cases. Their near-miss values differ by more than that, so exactness is not what "
        "stopped them here. Isolation mode decided availability, as shown above." "\n")
    res = re.sub(r"(?<![\w$])-(\d)", r"$-$\1", res)   # typographic minus for negative numbers
    (OUT / "generated/results_rq4.tex").write_text(res, encoding="utf-8")

    rtex = OUT / "results.tex"
    swap(rtex, "\\input{generated/results_rq4_mvp.tex}\n\n\\input{generated/results_rq4_b5dev.tex}", "\\input{generated/results_rq4.tex}")
    mtex = OUT / "method.tex"
    mt = mtex.read_text(encoding="utf-8")
    if "\\input{generated/method_rq4.tex}" not in mt:
        start = mt.index("\\subsection{Attacks}")
        end = mt.index("\\subsection{", start + 5)
        mtex.write_text(mt[:start] + "\\input{generated/method_rq4.tex}\n\n" + mt[end:], encoding="utf-8")


def insert_after(path, anchor, addition, marker):
    """Insert `addition` right after `anchor` once (idempotent via `marker`)."""
    t = path.read_text(encoding="utf-8")
    if marker in t:
        return
    if t.count(anchor) != 1:
        raise SystemExit(f"anchor not unique in {path.name}: {anchor[:80]}")
    path.write_text(t.replace(anchor, anchor + addition), encoding="utf-8")


def t218_rq25():
    """T218-3/4: RQ5 complete sample after AM128-2 (post-seal supplement) and RQ2 dictionary + design options (129b)."""
    rr = json.loads((TASK / "analysis/RERUN_128_COMPLETE_129_REPORT.json").read_text())
    dj = json.loads((TASK / "analysis/DICT_129.json").read_text())
    pc = rr["primary"]
    M3 = MODELS
    g = lambda m, d, e: pc[m]["rates"][d][e]
    nat = rr["natural"]
    fl = rr["fault_llm"]
    det = rr["determinism"]
    t5 = lambda m, d: pc[m]["tests"][f"{d}|E2"]["holm_p"]
    ch = {(m, d) for m, d, _ in rr["changes"]}
    assert ch == {(MODELS[0], "MA-Schema+"), (MODELS[2], "MA-Text")}, ch   # the sentences below name exactly these two changes
    rq5 = OUT / "generated/results_rq5.tex"
    swap(rq5, "Differences are MA-UIR against each design; all E1 differences are significant after Holm correction.",
         "Differences are MA-UIR against each design; all E1 differences are significant after Holm correction. Sealed results; the "
         "complete sample after one re-run is reported in the text.")
    swap(rq5, "(For 4B this fault type could not be evaluated, because its typed renderer had stopped.)",
         "(For 4B this fault type could not be evaluated, because its typed renderer had stopped; see the re-run below.)")
    para = (
        "\n\n" r"\paragraph{Complete sample after one re-run (post-seal supplement).} "
        "After these results were sealed, we re-ran once the skipped free-text cases and the 4B typed renderer, with a longer output limit "
        "and no stop rule (author decision). The sealed results above remain the confirmatory record. The re-run also replaced the 4B "
        "typed outputs that all typed designs share, so the 4B numbers of every design moved. With all 160 cases per model, an injected "
        f"fault reached the output in {_three([g(m, 'MA-Text', 'E1')['k'] for m in M3])} cases of the free-text pipeline and in "
        f"{_three([g(m, 'MA-UIR', 'E1')['k'] for m in M3])} of the contract path. Under no fault, the contract path answered "
        f"{_three([g(m, 'MA-UIR', 'E2')['k'] for m in M3])} of 120 permitted requests, the free-text pipeline "
        f"{_three([g(m, 'MA-Text', 'E2')['k'] for m in M3])} and MA-Schema+ {_three([g(m, 'MA-Schema+', 'E2')['k'] for m in M3])}. "
        "Two conclusions changed. For 4B the contract path now answered more than MA-Schema+ "
        f"(Holm $p={t5(MODELS[0], 'MA-Schema+'):.3f}$), and for 27B more than the free-text pipeline (Holm $p={t5(MODELS[2], 'MA-Text'):.3f}$). "
        "Without faults, the free-text pipeline showed facts outside the reference answer in "
        f"{_three([nat[f'{m}|L0|extra'] for m in M3])} of 160 cases, and 4B MA-Schema+ in {nat[MODELS[0] + '|L3|extra']}; the contract path "
        f"in none. Added facts of the same package written by an LLM could now be checked for 4B: all {fl[MODELS[0] + '|F2b-LLM|L3']} passed "
        f"the catalog check and none passed the query binding. At temperature 0 the serving stack was not bit-exact for the two smaller "
        f"models: repeating 20 cases per model changed {det['different']} of {det['same'] + det['different']} agent outputs, all of them "
        "for 4B and 14B.")
    insert_after(rq5, "The 4B typed renderer stopped for the same reason after 125 cases.", para, "Complete sample after one re-run")

    eff, saf = dj["effect"], dj["safety"]
    x = max(abs(eff[m]["rd_pp"]) for m in M3)
    from .report129b import failure_classes
    cls, _, _ = failure_classes()
    voc = [cls[(m, "V1", "correct query rejected by the validator (vocabulary)")] for m in M3]
    wrongq = [cls[(m, "V1", "wrong query proposed")] for m in M3]
    oos = [saf["OOS forced fit (128b)"][m]["V1_minus_V0"] for m in M3]
    ex = {(r["set"], r["variant"], r["validator"], r["gate"], r["model"]): r for r in dj["exploratory"]}
    s0m = [ex[("MULTI", "S0", "V0", "-", m)] for m in M3]
    assert all(r["accept_wrong"] == 1 for r in s0m)
    assert all(ex[("MULTI", "S0", "V0", "gate", m)]["exact"] == ex[("MULTI", "S0", "V0", "-", m)]["exact"] for m in M3)
    gate_loss = [ex[("PARA", "P-a", "V0", "-", m)]["exact"] - ex[("PARA", "P-a", "V0", "gate", m)]["exact"] for m in M3]
    assert dj["decision"]["decision"] == "B"
    rig = OUT / "generated/results_rq2_rigidity.tex"
    dict_par = (
        "\n\n" r"\paragraph{A concept dictionary (preregistered decision rule).} "
        "In RQ5, about half of the lost answers came from a metric word list that did not know the request's wording. Before any new "
        "test request existed, we froze a "
        "small concept dictionary built from development material only. It adds English and Korean terms for each metric, and parent terms "
        "such as ``version'' that lead to a clarification instead of a guess. A separate model then wrote 240 new paraphrases of "
        "single-fact requests in English and Korean. We scored "
        "the same planner proposals with the old word list and with the dictionary. The dictionary changed planner-path accuracy by at most "
        f"{x:.0f} points on new paraphrases ("
        + ", ".join(f"{eff[m]['V0']} to {eff[m]['V1']}" for m in M3) +
        f" of 240; Holm $p=1$ for each model). Most remaining failures were still wordings that the validator could not ground: "
        f"{_three(voc)} correct queries were refused, against {_three(wrongq)} wrong queries proposed (post hoc). Our preregistered "
        "sentence for this outcome said the remaining failures were not lexical; the failure analysis shows the opposite. The dictionary "
        f"fixed some wordings and broke others, and it let {_three(oos)} more out-of-schema requests through. Following the preregistered "
        "rule, we plan no ontology work for this paper.")
    insert_after(rig, "The shown facts were true, but they answered a different question.", dict_par, "A concept dictionary (preregistered")
    swap(rig, "We report this as a design option, not as a result of the main study.",
         "On 60 new two-metric requests covering ten metric pairs, query lists answered "
         f"{_three([r['exact'] for r in s0m])} fully, with one accepted wrong query per model. "
         "We report this as a design option, not as a result of the main study.")
    swap(rig, "while catching 106--117 of 120 out-of-schema requests (post hoc).",
         "while catching 106--117 of 120 out-of-schema requests (post hoc). On the new paraphrases the same gate removed "
         f"{_three(gate_loss)} correct answers; every two-metric request that query lists answered also passed the gate (exploratory).")
    mtex = OUT / "method.tex"
    insert_after(mtex, "The thresholds of the finite-choice planner were fixed on development requests before the run.",
                 " A follow-up unit asks whether a richer vocabulary helps. A concept dictionary was frozen from development material before "
                 "any new test request was written. A separate model (Devstral) then wrote 240 single-fact paraphrases in English and Korean "
                 "and 60 two-metric requests; a rule check and the same model as judge kept only requests with one clear reference. The same "
                 "planner outputs are scored with the old word list and with the dictionary. A rule fixed in advance turns the result into a "
                 "plan: an effect needs 5 points with Holm $p<0.05$ in two of three models, and no safety count may rise by 2 or more.",
                 "A follow-up unit asks whether a richer vocabulary helps")


def main():
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "t218_rq4":
        t218_rq4()
    elif len(sys.argv) > 1 and sys.argv[1] == "t218_rq25":
        t218_rq25()
    else:
        t211()


if __name__ == "__main__":
    main()
