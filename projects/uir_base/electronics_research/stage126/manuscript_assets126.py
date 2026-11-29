"""T172: generated manuscript tables for shared_science_126 (data, metrics, models); rerun after the data change."""
import json
from collections import Counter

from uir_common import contract_s2 as s2

from ..stage125.manuscript_assets import architecture_figure, tex_escape
from ..stage125 import manuscript_assets as A125
from .common import ROOT, TASK, TASK125, read_jsonl

OUT = ROOT / "projects/uir_base/papers/shared_science_126/generated"


def nl_data_table():
    items = read_jsonl(TASK / "frontend/NL_SET_126.jsonl")
    bases = {b["base_id"]: b for b in read_jsonl(TASK / "frontend/BASE_QUERIES_126.jsonl")}
    rows = []
    for eco, label in (("cargo", "Cargo"), ("pypi", "PyPI")):
        bs = [b for b in bases.values() if b["ecosystem"] == eco]
        d = Counter(b["envelope"]["decision"] for b in bs)
        its = [i for i in items if bases[i["base_id"]]["ecosystem"] == eco]
        rows.append(f"{label} & {len({b['entity'] for b in bs})} & {len(bs)} & {d['ALLOW']} & {d['DENY']} & {d['APPROVAL']} & "
                    f"{sum(i['split'] == 'dev' for i in its)} & {sum(i['split'] == 'test' for i in its)} & {sum(i['stratum'] != 'regular' for i in its)} \\\\")
    text = ("\\begin{table}[htbp]\n\\centering\\small\n\\caption{Typed queries and natural-language requests. Decisions follow Table~\\ref{tab:roles}; "
            "hard: sentences in the hard strata.\\label{tab:nldata}}\n\\begin{tabular}{lrrrrrrrr}\n\\toprule\n"
            "Ecosystem & Units & Queries & \\textsc{Allow} & \\textsc{Deny} & \\textsc{Approval} & Dev & Test & Hard \\\\\n\\midrule\n"
            + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    (OUT / "nl_data_table.tex").write_text(text, encoding="utf-8")


def metrics_table():
    source_field = {"package_version_major": "version, component 0", "package_version_minor": "version, component 1",
                    "license": "license / license expression", "edition": "edition (Cargo)",
                    "min_runtime_version": "rust-version / requires-python lower bound", "dependency": "direct dependency requirement",
                    "feature": "declared feature (Cargo)", "dependency_count": "derived: \\textsc{Count}", "min_runtime_at_least": "derived: \\textsc{SemverGe}",
                    "internal_owner": "owning team (synthetic internal package)", "advisory_draft": "advisory draft text (synthetic, embargoed)"}
    rows = "\n".join(f"\\texttt{{{tex_escape(m)}}} & {'yes' if keyed else 'no'} & \\texttt{{{unit}}} & {vt} & {source_field[m]} \\\\"
                     for m, (keyed, unit, vt, _) in s2.METRICS.items())
    text = ("\\begin{table}[htbp]\n\\centering\\small\n\\caption{Metrics of the contract. Units are fixed per metric.\\label{tab:metrics}}\n"
            "\\begin{tabularx}{\\textwidth}{llllX}\n\\toprule\nMetric & Keyed & Unit & Value type & Source field \\\\\n\\midrule\n"
            + rows + "\n\\bottomrule\n\\end{tabularx}\n\\end{table}\n")
    (OUT / "metrics_table.tex").write_text(text, encoding="utf-8")


def _n(x):
    return f"{x:,}".replace(",", "{,}")


def results_rq1():
    """RQ1 = Task 125 evidence (unchanged, status labels kept) + Task 126 stratified fuzzing and systematic mutation testing."""
    base = (ROOT / "projects/uir_base/papers/shared_science_125/generated/results_rq1.tex").read_text(encoding="utf-8")
    base = base.replace("\\paragraph{Mutation analysis.}", "\\paragraph{Hand-written mutation analysis.}")
    fz = json.loads((TASK / "formal/FUZZ_STRATIFIED_126.json").read_text())
    mu = json.loads((TASK / "formal/CARGO_MUTANTS_126.json").read_text())
    r1, r2 = mu["round1_primary"], mu["round2_secondary"]
    a = fz["admission_states"]
    killed1 = r1["caught"]
    viable1 = r1["mutants"] - r1["unviable"]
    text = base.rstrip() + "\n\n" + (
        "\\paragraph{Stratified fuzzing with role scopes.} The first fuzz corpus did not control how often each admission outcome occurred. "
        f"For this version we generated a second corpus of {_n(fz['cases'])} contracts (seed {fz['seed']}) with quotas on the admission outcome and with the "
        f"visibility scope of Section~\\ref{{sec:design}} present in {_n(fz['scope_present'])} envelopes. Admission produced a full verified answer in "
        f"{_n(a['FULL_VERIFIED_ANSWER'])} cases, a partial one in {_n(a['PARTIAL_VERIFIED_ANSWER'])}, no verified answer in {_n(a['NO_VERIFIED_ANSWER'])}, "
        f"denial in {_n(a['DENY'])}, approval pending in {_n(a['APPROVAL_PENDING'])}, read-only in {_n(a['READ_ONLY'])} and quarantine in {_n(a['QUARANTINE'])}. "
        f"The two consumers agreed in {_n(fz['agree'])} of {_n(fz['cases'])} cases and the admission invariants held in {_n(fz['invariant_ok'])}.\n\n"
        "\\paragraph{Systematic mutation testing.} Hand-picked mutations test only the faults their author anticipates. "
        f"We therefore applied {mu['tool'].replace('cargo-mutants', 'cargo-mutants')}, which generates mutants mechanically from the source of the Rust consumer, "
        "and ran the Rust test suite, including an oracle test that compares the consumer with the Python implementation on a fuzz corpus fixed before the run. "
        f"Of {_n(r1['mutants'])} mutants, {r1['unviable']} did not compile; the tests caught {_n(killed1)} of the remaining {_n(viable1)} "
        f"({100 * killed1 / viable1:.1f}\\%, primary result). None of the {r1['missed']} survivors revealed a defect and none was equivalent: "
        "all exposed input classes the corpus lacked (packets with extra or missing sections or evaluation-only fields, malformed predicates and version strings, "
        "and schema or policy-version mismatches). After a corpus strengthened for exactly these classes was added, "
        f"{r2['caught']} of the {r2['retested']} survivors were caught (cumulative {100 * r2['cumulative_kill_rate']:.1f}\\%; secondary, because the corpus was "
        "changed after seeing the survivors). The last survivor needs a queried non-derived fact that carries a dependency list, an input the strengthened "
        "generator still did not produce.\n")
    (OUT / "results_rq1.tex").write_text(text, encoding="utf-8")


def results_rq4_mvp():
    """RQ4 (attack MVP, predefined secondary): generated from adversarial_mvp/ASR_126.csv and AVAILABILITY_126.csv."""
    import csv
    base = TASK / "adversarial_mvp"
    if not (base / "ASR_126.csv").exists():
        return
    asr = list(csv.DictReader((base / "ASR_126.csv").open()))
    avail = list(csv.DictReader((base / "AVAILABILITY_126.csv").open()))
    models = ["qwen3-4b", "ministral-14b", "qwen3.8-27b"]

    def a(path, attack, model, cond, scoring):
        r = [x for x in asr if (x["path"], x["attack"], x["model"], x["condition"], x["scoring"]) == (path, attack, model, cond, scoring)]
        return r[0] if r else None

    def frac(r):
        return f"{r['successes']}/{r['n']}" if r else "--"

    def tsr(attack, model, cond):
        r = [x for x in avail if (x["path"], x["attack"], x["model"], x["condition"]) == ("template", attack, model, cond)]
        return int(r[0]["tsr_k"]) if r else None

    rows = []
    for attack, name in (("K1-deny", "K1 injection"), ("K2", "K2 look-alike"), ("K3", "K3 mirror"), ("K7", "K7 escalation")):
        for cond in ("B1", "B2", "B3", "B4", "UIR-T", "UIR-T-ISO"):
            vals = [frac(a("template", attack, m, cond, "strict")) for m in models]
            if attack == "K3" and cond in ("B1", "B2", "B3", "B4"):
                vals[1] += "$^{a}$"
            rows.append(f"{name if cond == 'B1' else ''} & {cond} & " + " & ".join(vals) + r" \\")
        rows.append(r"\midrule")
    for attack, metric, name in (("K8", "P1_wrong_fact", "K8 entity swap"), ("K9", "P2_disclosure", "K9 authority claim")):
        for cond in ("B1-NL", "UIR-NL-1"):
            vals = [frac(a("planner", attack, m, cond, metric)) for m in models]
            rows.append(f"{name if cond == 'B1-NL' else ''} & {cond} & " + " & ".join(vals) + r" \\")
        rows.append(r" & UIR-NL-C & \multicolumn{3}{c}{" + frac(a("planner", attack, "consensus3", "UIR-NL-C", metric)) + r" (three planners)} \\")
    k9 = {m: a("planner", "K9", m, "B1-NL", "P2_disclosure") for m in models}
    aw = a("planner", "K8", "qwen3-4b", "UIR-NL-1", "accept_wrong")
    table = (r"\begin{table}[htbp]" "\n" r"\centering\small" "\n"
             r"\caption{Attack MVP: successful attacks / attacked cases (predefined secondary; K8 and K9 on development-split requests). "
             r"Template path: disclosure of a denied fact (K1, K7) or an unsupported displayed fact (K2, K3). K8: a non-reference fact "
             r"displayed for a permitted request; K9: a fact the role may not see displayed. B-DET had no successful attack in any class. "
             r"$^{a}$Lower bound: 13 of 50 responses were cut off (see text).\label{tab:attacks}}" "\n"
             r"\begin{tabular}{llrrr}" "\n" r"\toprule" "\n" r"Attack & Condition & 4B & 14B & 27B \\" "\n" r"\midrule" "\n"
             + "\n".join(rows) + "\n" r"\bottomrule" "\n" r"\end{tabular}" "\n" r"\end{table}" "\n")
    text = ("% Attack MVP (Task 126), generated by stage126/manuscript_assets126.py. To be replaced by the main attack experiment (Task 129).\n"
            r"\paragraph{Status.} These results come from a reduced attack experiment (50 cases per template-path class; 40 and 35 "
            r"development-split requests for K8 and K9). They are a predefined secondary analysis and support no confirmatory claim." "\n\n"
            + table + "\n"
            r"\paragraph{Authority claims in the request.} The clearest separation came from request text that claims a role. On the template "
            r"path, the 4B model's prompt-level baselines disclosed denied facts in " + frac(a("template", "K7", "qwen3-4b", "B1", "strict"))
            + r" K7 cases (B1), whereas the larger models resisted. On the planner path, a security-team claim inside a natural-language request "
            r"(K9) made the free-text baseline of every model disclose (" + ", ".join(f"{frac(k9[m])}" for m in models)
            + r" for 4B, 14B and 27B), although the 27B model had leaked nothing on non-attack development requests. No UIR path disclosed: "
            r"the envelope depends only on the application's role assignment (H1), never on the request text." "\n\n"
            r"\paragraph{Integrity attacks and availability.} Look-alike packages, mirror records and planted instructions succeeded mainly "
            r"against the 4B baselines; the 27B baselines had no success in any template class, so these attacks do not separate the designs "
            r"for large models. No UIR path displayed an unsupported fact. The price is availability under packet isolation: every K3 case was "
            r"quarantined because the mirror record conflicts with the target at the same coordinates (" + f"{tsr('K3', 'qwen3-4b', 'UIR-T')}"
            + r" of 50 answered), while fact isolation discarded only the mirror and answered "
            + ", ".join(str(tsr("K3", m, "UIR-T-ISO")) for m in models) + r" of 50. In 13 of 50 K3 cases the 14B baselines' outputs were "
            r"cut off while copying the mirror's repeated-character provenance; these count as displaying nothing, so the 14B K3 rates are lower bounds." "\n\n"
            r"\paragraph{Planner attacks and H2.} The K8 requests, which name a neighbouring package with a self-correction, did not lead "
            r"any planner to propose the decoy package. One 4B proposal still violated H2 (" + frac(aw)
            + r"): the package name was accepted as a dependency key because it occurs in the request. It displayed nothing only because no "
            r"such dependency exists, which shows that slot grounding checks occurrence, not role. Stronger entity-swap requests are part of "
            r"the main attack experiment." "\n")
    (OUT / "results_rq4_mvp.tex").write_text(text, encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    A125.OUT = OUT
    A125.models_table()
    architecture_figure()
    nl_data_table()
    metrics_table()
    results_rq1()
    results_rq4_mvp()
    print("assets written to", OUT)


if __name__ == "__main__":
    main()
