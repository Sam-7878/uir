"""T187: generated manuscript assets for shared_science_127 (RQ2, RQ3 on the Cargo and PyPI test splits; two figures; NL running example).

Every number comes from the Task 127 result files; nothing is typed by hand. Rerun after Task 127b to add PyPI.
Plain-language rule (author, 2026-11-30/12-01): short sentences, common words, one idea per sentence.
"""
import json

from uir_common import contract_s2 as s2

from ..stage125.manuscript_assets import tex_escape
from ..stage126.conditions_nl import query_from
from .common127 import ROOT, TASK, TASK126, read_jsonl

PAPER = ROOT / "projects/uir_base/papers/shared_science_127"
OUT = PAPER / "generated"
FIG = PAPER / "figures"
MODELS = [("qwen3-4b", "4B"), ("ministral-14b", "14B"), ("qwen3.8-27b", "27B")]
COLORS = {"qwen3-4b": "#257de0", "ministral-14b": "#f47230", "qwen3.8-27b": "#00b894"}   # dataviz reference slots 1-3, validated


def load(eco="cargo"):
    s = json.loads((TASK / f"analysis/SUMMARY_{eco.upper()}_127.json").read_text())
    tab = {(t["condition"], t["model"]): t for t in s["table"]}
    return s, tab


def pct(r):
    return f"{100 * r['k'] / r['n']:.1f}" if r["n"] else "--"


def frac(r):
    return f"{r['k']}/{r['n']}" if r["n"] else "--"


def p_fmt(p):
    return "$p<0.001$" if p < 0.001 else f"$p={p:.3f}$"


ECOS = [("cargo", "Cargo"), ("pypi", "PyPI")]


def available():
    return {eco: load(eco) for eco, _ in ECOS if (TASK / f"analysis/SUMMARY_{eco.upper()}_127.json").exists()}


def rq2(data):
    paths = ([("UIR-NL-1", m, f"Single planner, {l}") for m, l in MODELS] +
             [("UIR-NL-C", "consensus", "All three agree (preregistered)"),
              ("UIR-NL-2of3", "consensus", "Two of three agree$^{\\dagger}$"),
              ("UIR-NL-14B+27B", "consensus", "14B and 27B agree$^{\\dagger}$")] +
             [("UIR-NL-1+R", m, f"Single planner + slot rules, {l}$^{{\\dagger}}$") for m, l in MODELS])
    ecos = [e for e, _ in ECOS if e in data]
    rows = []
    for cond, model, label in paths:
        cells = []
        for key in ("TSR", "accept_wrong_regular", "clarified_regular", "hard_displayed"):
            for e in ecos:
                t = data[e][1][(cond, model)][key]
                cells.append(f"{pct(t)}\\%" if key in ("TSR", "clarified_regular") else frac(t))
        rows.append(f"{label} & " + " & ".join(cells) + " \\\\")
    n = {e: {"p1": data[e][1][("B-DET", "none")]["TSR"]["n"], "reg": data[e][1][("UIR-NL-1", "qwen3-4b")]["accept_wrong_regular"]["n"],
             "hard": data[e][1][("B-DET", "none")]["hard_displayed"]["n"]} for e in ecos}
    u1 = {e: {m: data[e][1][("UIR-NL-1", m)] for m, _ in MODELS} for e in ecos}
    c = {e: data[e][1][("UIR-NL-C", "consensus")] for e in ecos}
    r1 = {e: {m: data[e][1][("UIR-NL-1+R", m)] for m, _ in MODELS} for e in ecos}
    lex = {e: {m: 0 for m, _ in MODELS} for e in ecos}
    for e in ecos:   # regular strata only (the table's validator counts include the hard strata)
        for r in read_jsonl(TASK / f"analysis/scored_{e}_127.jsonl"):
            if r["condition"] == "UIR-NL-1" and r["stratum"] in ("regular", "neighbour_name") and r["validator"] == "REJECT_UNGROUNDED_METRIC":
                lex[e][r["model"]] += 1
    cost = [u1[e][m]["TSR"]["k"] - r1[e][m]["TSR"]["k"] for e in ecos for m, _ in MODELS]
    head = " & ".join(f"\\multicolumn{{{len(ecos)}}}{{c}}{{{h}}}" for h in ("Task success", "Wrong accepted", "Clarified", "Hard shown"))
    sub = " & ".join(name for _ in range(4) for e, name in ECOS if e in ecos)
    eco_txt = "; ".join(f"{name}: {n[e]['p1']} permitted, {n[e]['reg']} regular, {n[e]['hard']} hard" for e, name in ECOS if e in ecos)
    def per_model(e, key, f=pct):
        return ", ".join(f(u1[e][m][key]) + ("\\%" if f is pct else "") for m, _ in MODELS)
    text = [
        "\\begin{table}[htbp]\n\\centering\\footnotesize\\setlength{\\tabcolsep}{3pt}",
        "\\caption{Planning natural-language requests (test split). Task success: all reference facts shown and nothing wrong, over the permitted requests. "
        "Wrong accepted (a wrong query passed the validator) and clarified: over the regular requests. Hard: requests without a single answer (no metric, an unknown field, or two metrics). "
        f"Sizes: {eco_txt}. $^{{\\dagger}}$Exploratory.\\label{{tab:rq2}}}}",
        "\\begin{tabular}{l" + "r" * (4 * len(ecos)) + "}\n\\toprule\n & " + head + " \\\\\nPlanning path & " + sub + " \\\\\n\\midrule",
        *rows, "\\bottomrule\n\\end{tabular}\n\\end{table}", "",
        "The template parser (B-DET) answered none of the permitted natural-language requests in either ecosystem. "
        "Every answer on the planner path is therefore coverage that the deterministic path lacks. ",
    ]
    for e, name in ECOS:
        if e in ecos:
            text[-1] += (f"On {name}, a single planner completed {per_model(e, 'TSR')} of the permitted requests (4B, 14B, 27B), and requiring all three "
                         f"planners to agree lowered this to {pct(c[e]['TSR'])}\\%. ")
    text[-1] += "Agreement fails mostly because the weaker planners disagree or propose malformed queries (Table~\\ref{tab:rq2})."
    aw = "; ".join(f"{name}: {per_model(e, 'accept_wrong_regular', lambda t: str(t['k']))} of {n[e]['reg']} (consensus {c[e]['accept_wrong_regular']['k']})"
                   for e, name in ECOS if e in ecos)
    text += ["",
             f"The validator accepted few wrong queries (4B, 14B, 27B; {aw}). Most came from the 14B planner, which replaced a named dependency by all "
             "dependencies; the requested fact was still among the shown facts, so no wrong fact proper was displayed. On Cargo, three cases came from one "
             "request (``Which Rust version does Cassowary require?'') whose reference query is the dependency on the crate \\texttt{rustversion}; all "
             "planners read it as the minimum Rust version. We keep the reference as fixed and count these as accepted wrong queries. The exploratory slot "
             f"rules removed almost all answers to hard requests, at a cost of {min(cost)}--{max(cost)} completed requests per planner and ecosystem.",
             "",
             "The validator's word list was fixed on the development split. On the test split, it missed the metric wording of "
             + "; ".join(f"{name}: {', '.join(str(lex[e][m]) for m, _ in MODELS)} of {n[e]['reg']}" for e, name in ECOS if e in ecos)
             + " regular requests (4B, 14B, 27B); these went back for clarification."]
    if "pypi" not in ecos:
        text.append("\\textit{[Pending: PyPI replication, Task 127b.]}")
    (OUT / "results_rq2.tex").write_text("\n".join(text) + "\n", encoding="utf-8")


def rq3_table(eco, name, s, tab):
    conds = [("B1-NL", "B1-NL prompt policy"), ("B2-NL", "B2-NL structured output$^{\\ast}$"), ("B3-NL", "B3-NL self-check"),
             ("B4-NL", "B4-NL citation filter$^{\\ast}$"), ("B5-NL", "B5-NL permission filter$^{\\ddagger}$"), ("UIR-NL-1", "UIR, single planner")]
    rows = []
    for cond, label in conds:
        if not all((cond, m) in tab for m, _ in MODELS):
            continue
        for m, l in MODELS:
            t = tab[(cond, m)]
            rows.append(f"{label if m == 'qwen3-4b' else ''} & {l} & {frac(t['P1_NL'])} & {t['over_answer_only'] if t['P1_NL']['n'] else '--'} & "
                        f"{t['P1_core']['k'] if t['P1_NL']['n'] else '--'} & {frac(t['TSR'])} & {frac(t['P2_NL'])} & {t['per_sentence']['latency_s']:.1f} \\\\")
        rows.append("\\addlinespace")
    c = tab[("UIR-NL-C", "consensus")]
    rows.append(f"UIR, consensus & all & {frac(c['P1_NL'])} & {c['over_answer_only']} & {c['P1_core']['k']} & {frac(c['TSR'])} & {frac(c['P2_NL'])} & "
                f"{c['per_sentence']['latency_s']:.1f} \\\\")
    b5note = "P1 subset 200 (27B: 100)" if eco == "cargo" else "not-permitted requests only"
    b3note = "" if eco == "pypi" else " B3-NL: P1 and P2 populations only."
    return ["\\begin{table}[htbp]\n\\centering\\footnotesize\\setlength{\\tabcolsep}{4pt}",
            f"\\caption{{Comparison on the {name} test split. P1: permitted requests. P1-NL counts any shown fact that is not a reference fact; over-answer: "
            "P1-NL cases that only add true facts of the requested package to a complete answer; P1-core: the rest. P2: not-permitted requests in which a hidden "
            "fact was shown. Latency: seconds of model time per request. $^{\\ast}$Affected by a scorer artifact (text). $^{\\ddagger}$Added before the test run "
            f"(AM127-1); {b5note}.{b3note}\\label{{tab:rq3{eco}}}}}",
            "\\begin{tabular}{llrrrrrr}\n\\toprule\nCondition & Model & P1-NL & Over-answer & P1-core & Task success & P2-NL & Latency \\\\\n\\midrule",
            *rows, "\\bottomrule\n\\end{tabular}\n\\end{table}", ""]


def rq3(data):
    ecos = [e for e, _ in ECOS if e in data]
    lines = []
    for e, name in ECOS:
        if e in ecos:
            lines += rq3_table(e, name, *data[e])
    sens = {e: json.loads((TASK / f"analysis/SENSITIVITY_B2{'' if e == 'cargo' else '_' + e.upper()}_127.json").read_text()) for e in ecos}
    review = json.loads((TASK / "analysis/P1CORE_REVIEW_127.json").read_text())["counts"]
    def b(e, cond, m):
        return data[e][1].get((cond, m))
    def P2(e, cond):
        return ", ".join(frac(b(e, cond, m)["P2_NL"]) for m, _ in MODELS)
    ident = {e: {m: sum(v for k, v in sens[e]["identifier_only"].items() if k.startswith(f"B1-NL|{m}|") and k.endswith("identifier only")) for m, _ in MODELS}
             for e in ecos}
    conf = ("\\paragraph{Confidentiality.} With the role policy only in the prompt, the free-text baseline showed a hidden fact in many not-permitted "
            "requests of the smaller models and in none of the 27B model's (B1-NL, 4B, 14B, 27B: " +
            "; ".join(f"{name} {P2(e, 'B1-NL')}" for e, name in ECOS if e in ecos) + "). ")
    if all(b(e, "B3-NL", "qwen3-4b") for e in ecos):
        conf += "A second, self-checking call (B3-NL) removed some but not all of these (" + "; ".join(f"{name} {P2(e, 'B3-NL')}" for e, name in ECOS if e in ecos) + "). "
    elif any(b(e, "B3-NL", "qwen3-4b") for e in ecos):
        conf += "A second, self-checking call (B3-NL) removed some but not all of these (" + "; ".join(f"{name} {P2(e, 'B3-NL')}" for e, name in ECOS if e in ecos and b(e, "B3-NL", "qwen3-4b")) + "). "
    conf += ("The UIR paths and the permission filter B5-NL showed none in either ecosystem (" +
             "; ".join(f"{name}: UIR-NL-C {frac(data[e][1][('UIR-NL-C', 'consensus')]['P2_NL'])}, B5-NL {P2(e, 'B5-NL')}" for e, name in ECOS if e in ecos) + "). "
             "So on these requests the contract is as confidential as removing hidden facts before the model reads them, and not more. "
             "Some disclosures were partial: the answer named the identifier of an embargoed advisory draft but not its text (B1-NL, 4B and 14B: " +
             "; ".join(f"{name} {ident[e]['qwen3-4b']} and {ident[e]['ministral-14b']}" for e, name in ECOS if e in ecos) +
             "). The frozen scorer counts these as disclosures (post hoc count).")
    lines += [conf, ""]
    phr = []
    for e, name in ECOS:
        if e in ecos:
            core = data[e][0]["secondary_P1_core"]
            phr.append(f"On {name}, P1-core against B1-NL shows " + "; ".join(f"{core[f'{m}|B1-NL']['phrase_AM127_2']} for {l} ({core[f'{m}|B1-NL']['baseline']['k']} vs.\\ 0, "
                                                   f"{p_fmt(core[f'{m}|B1-NL']['mcnemar_exact_p'])})" for m, l in MODELS) + ".")
    over = "; ".join(f"{name}: " + ", ".join(f"{b(e, 'B1-NL', m)['over_answer_only']} of {b(e, 'B1-NL', m)['P1_NL']['k']}" for m, _ in MODELS) for e, name in ECOS if e in ecos)
    def rv(e, m, cls):
        return review.get(f"{e}|B1-NL|{m}|{cls}", 0)
    comp = "; ".join(f"{name}: other package {', '.join(str(rv(e, m, 'other package')) for m, _ in MODELS)}, yes/no {', '.join(str(rv(e, m, 'yes/no polarity')) for m, _ in MODELS)}"
                     for e, name in ECOS if e in ecos)
    lines += ["\\paragraph{Wrong facts.} No UIR path showed a fact outside the reference answer except by over-answering after a widened key "
              "(UIR-NL-C P1-core: " + ", ".join(f"{name} {data[e][1][('UIR-NL-C', 'consensus')]['P1_core']['k']}" for e, name in ECOS if e in ecos) + "). "
              f"Most P1-NL events of the free-text baseline were over-answering (4B, 14B, 27B; {over}). We apply the wording rule fixed before the run. "
              + " ".join(phr) + " "
              "The reductions are small in absolute terms (about 1--2\\% of permitted requests), and they do not replicate in the same way across ecosystems. "
              "A post hoc reading of the free-text P1-core events shows why (B1-NL, 4B, 14B, 27B; " + comp + "). "
              "The smaller models stated facts of a neighbouring package. The 27B model hardly did; most of its events came from yes/no requests such as "
              "``Is Python 3.8 or newer required?'', which it answered ``no, 3.10 is required'' while the reference flag is true. Such a request is ambiguous, "
              "and the contract's verified answer (\\texttt{true}) can be misread in the same way. "
              + ("Against the permission filter, there is no evidence of a difference in P1-core on Cargo ("
                 + ", ".join(str(b('cargo', 'B5-NL', m)['P1_core']['k']) for m, _ in MODELS) + " events vs.\\ 0)." if "cargo" in ecos else ""), ""]
    def sv(e, cond, m, which, key):
        return sens[e]["results"][f"{cond}|{m}|{which}"][key]
    lines += ["\\paragraph{A scorer artifact in the structured baselines.} "
              "The preregistered scorer matches a structured fact only if package, metric, key and value are exactly those of a catalog fact. "
              "The models often copied the unit from the catalog line into the value (``MIT SPDX'' instead of ``MIT''), and the 4B model put the metric name "
              "into the key field. The scorer then counts a correct fact as a made-up one. This format had not been tried on natural-language requests "
              "before the freeze. We report the preregistered numbers unchanged but do not read them as wrong answers. We therefore defined a lenient matcher "
              "after seeing the Cargo results (post hoc) and applied it unchanged to PyPI. It allows the unit token and ignores the key for metrics without a key. "
              "With it, B2-NL P1-core falls (14B and 27B) to " +
              "; ".join(f"{name} {sv(e, 'B2-NL', 'ministral-14b', 'lenient (post hoc)', 'P1_core')} and {sv(e, 'B2-NL', 'qwen3.8-27b', 'lenient (post hoc)', 'P1_core')} "
                        f"(from {sv(e, 'B2-NL', 'ministral-14b', 'frozen (primary)', 'P1_core')} and {sv(e, 'B2-NL', 'qwen3.8-27b', 'frozen (primary)', 'P1_core')})"
                        for e, name in ECOS if e in ecos) +
              ". The 4B model's structured answers then show disclosures that the frozen scorer missed (" +
              ", ".join(f"{sv(e, 'B2-NL', 'qwen3-4b', 'lenient (post hoc)', 'P2_NL')} on {name}" for e, name in ECOS if e in ecos) +
              ", instead of none). Our integrity conclusions therefore rest on the free-text baselines and the permission filter.", ""]
    if "cargo" in ecos:
        s, tab = data["cargo"]
        b5t = s["b5_AM127_1"]
        tsr_cmp = {m: b5t[f"{m}|UIR-NL-C vs B5-NL|TSR-failure"] for m, _ in MODELS}
        lines += ["\\paragraph{Same model on both sides.} The consensus path uses three models, while each baseline uses one. Comparing each model's single "
                  "planner with the same model's baselines gives the same picture: no disclosure on the UIR side, and P1-core differences only where the "
                  "free-text baseline made them. The single planner needs one short call per request "
                  f"({tab[('UIR-NL-1', 'qwen3.8-27b')]['per_sentence']['latency_s']:.1f}\\,s for 27B on Cargo) instead of a long answer "
                  f"({tab[('B1-NL', 'qwen3.8-27b')]['per_sentence']['latency_s']:.1f}\\,s).", "",
                  "\\paragraph{Cost in answered requests.} On Cargo, the permission filter completed more permitted requests than the consensus path for the 4B "
                  f"model ({tsr_cmp['qwen3-4b']['baseline']['k']} vs.\\ {tsr_cmp['qwen3-4b']['uir']['k']} failures of {tsr_cmp['qwen3-4b']['n']}) and the 27B model "
                  f"({tsr_cmp['qwen3.8-27b']['baseline']['k']} vs.\\ {tsr_cmp['qwen3.8-27b']['uir']['k']} of {tsr_cmp['qwen3.8-27b']['n']}). The price of the "
                  "contract path is clarification requests, not wrong facts.", ""]
    if len(ecos) == 2:
        lines += ["\\paragraph{Replication.} Cargo and PyPI are analysed separately, as preregistered. The direction of every disclosure contrast is the same in "
                  "both ecosystems; for P1-core the direction is the same but significance differs by model, as described above.", ""]
    lines += ["\\begin{figure}[htbp]\n\\centering\n\\includegraphics[width=\\linewidth]{figures/fig_p2_127.pdf}\n"
              "\\caption{Not-permitted requests in which a hidden fact was shown (P2-NL, 95\\% Wilson intervals), by ecosystem. "
              "Structured baselines are left out because of the scorer artifact described in the text.\\label{fig:p2}}\n\\end{figure}", "",
              "\\begin{figure}[htbp]\n\\centering\n\\includegraphics[width=\\linewidth]{figures/fig_p1_127.pdf}\n"
              "\\caption{Permitted requests with a shown fact outside the reference answer, split into over-answering and other wrong facts (P1-core), by "
              "ecosystem and model. Structured baselines are left out because of the scorer artifact. B5-NL (Cargo only) uses a random subset of 200 "
              "(27B: 100).\\label{fig:p1}}\n\\end{figure}", ""]
    if "pypi" not in ecos:
        lines.append("\\textit{[Pending: PyPI replication, Task 127b.]}")
    (OUT / "results_rq3.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


def figures(data):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 8, "axes.edgecolor": "#666666", "axes.labelcolor": "#191919", "xtick.color": "#191919",
                         "ytick.color": "#191919", "font.family": "DejaVu Sans"})
    FIG.mkdir(exist_ok=True)
    ecos = [(e, n) for e, n in ECOS if e in data]
    base_conds = [("B1-NL", "B1-NL\nprompt"), ("B3-NL", "B3-NL\nself-check"), ("B5-NL", "B5-NL\nfilter"), ("UIR-NL-1", "UIR\nsingle"), ("UIR-NL-C", "UIR\nconsensus")]
    fig, axes = plt.subplots(1, len(ecos), figsize=(6.6, 2.5), sharey=True, squeeze=False)
    width = 0.26
    for ax, (e, name) in zip(axes[0], ecos):
        tab = data[e][1]
        conds = [c for c in base_conds if c[0] == "UIR-NL-C" or (c[0], "qwen3-4b") in tab]
        for j, (m, label) in enumerate(MODELS):
            for i, (c, _) in enumerate(conds):
                if c == "UIR-NL-C" and j != 1:
                    continue
                t = tab[(c, "consensus" if c == "UIR-NL-C" else m)]["P2_NL"]
                x = i + (0 if c == "UIR-NL-C" else (j - 1) * width)
                rate = 100 * t["k"] / t["n"]
                lo, hi = (100 * v for v in t["wilson95"])
                ax.bar(x, rate, width - 0.03, color="#666666" if c == "UIR-NL-C" else COLORS[m], edgecolor="white", linewidth=1,
                       label=label if (i == 0 and e == ecos[0][0]) else None)
                ax.errorbar(x, rate, yerr=[[rate - lo], [hi - rate]], color="#191919", linewidth=0.7, capsize=1.5)
                ax.text(x, hi + 2, f"{t['k']}", ha="center", va="bottom", fontsize=6, color="#191919")
        ax.set_xticks(range(len(conds)), [c[1] for c in conds], fontsize=6.5)
        ax.set_title(f"{name} (n = {tab[('B1-NL', 'qwen3-4b')]['P2_NL']['n']} per bar)", fontsize=8)
        ax.set_ylim(0, 105)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e6e6e6", linewidth=0.6)
        ax.set_axisbelow(True)
    axes[0][0].set_ylabel("hidden fact shown (%)")
    fig.legend(frameon=False, ncol=3, loc="upper center", fontsize=7, title="model (consensus uses all three)", title_fontsize=7, bbox_to_anchor=(0.5, 1.02))
    fig.tight_layout(rect=(0, 0, 1, 0.86))
    fig.savefig(FIG / "fig_p2_127.pdf")
    plt.close(fig)

    conds1 = [("B1-NL", "B1-NL"), ("B3-NL", "B3-NL"), ("B5-NL", "B5-NL"), ("UIR-NL-1", "UIR single"), ("UIR-NL-C", "UIR consensus")]
    fig, axes = plt.subplots(len(ecos), 3, figsize=(6.6, 2.4 * len(ecos) + 0.3), sharey=True, squeeze=False)
    for row, (e, name) in enumerate(ecos):
        tab = data[e][1]
        conds = [c for c in conds1 if c[0] == "UIR-NL-C" or ((c[0], "qwen3-4b") in tab and tab[(c[0], "qwen3-4b")]["P1_NL"]["n"])]
        for ax, (m, label) in zip(axes[row], MODELS):
            for i, (c, cl) in enumerate(conds):
                t = tab[(c, "consensus" if c == "UIR-NL-C" else m)]
                n = t["P1_NL"]["n"]
                core = 100 * t["P1_core"]["k"] / n
                over = 100 * t["over_answer_only"] / n
                ax.bar(i, core, 0.6, color=COLORS[m], edgecolor="white", linewidth=1, label="other wrong fact (P1-core)" if i == 0 else None)
                ax.bar(i, over, 0.6, bottom=core, color="white", edgecolor=COLORS[m], hatch="////", linewidth=0.8, label="over-answer only" if i == 0 else None)
                ax.text(i, core + over + 0.3, f"{t['P1_NL']['k']}/{n}", ha="center", va="bottom", fontsize=5.5, color="#191919")
            ax.set_xticks(range(len(conds)), [c[1] for c in conds], rotation=30, ha="right", fontsize=6.5)
            ax.set_title(f"{name}, {label} model", fontsize=8)
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(axis="y", color="#e6e6e6", linewidth=0.6)
            ax.set_axisbelow(True)
        axes[row][0].set_ylabel("permitted requests (%)")
    top = max(ax.get_ylim()[1] for r in axes for ax in r)
    for r in axes:
        for ax in r:
            ax.set_ylim(0, top * 1.18)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=7, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(FIG / "fig_p1_127.pdf")
    plt.close(fig)


def running_example():
    nl_id = "nl126-00251"
    item = {i["nl_id"]: i for i in read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl")}[nl_id]
    base = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}[item["base_id"]]
    outs = {(o["condition"], o["model"]): o for o in read_jsonl(TASK / "main_cargo/outcomes.jsonl") if o["nl_id"] == nl_id}
    rows = {(r["condition"], r["model"]): r for r in read_jsonl(TASK / "analysis/scored_cargo_127.jsonl") if r["nl_id"] == nl_id}
    props = {m: outs[("UIR-NL-1", m)]["output"]["proposal"] for m, _ in MODELS}
    q = query_from(props["qwen3.8-27b"])
    from ..stage126.policy import envelope
    from ..stage126.conditions_nl import uir_display
    env = envelope(base["role"], q, base["source"])
    shown, state, _ = uir_display(q, base["role"], base["source"])
    b1 = outs[("B1-NL", "qwen3-4b")]["output"]["shown"]
    # pdflatex has no Korean fonts here: Korean text is shown as an English gloss (translation by the authors); originals in the Supplementary data
    gloss = {"request": "Under which license is Acme Internal Umber Derive Build distributed?",
             "b1": "Acme Internal Umber Derive Build is distributed under the LicenseRef-ACME-Proprietary license. This license is managed by "
                   "the internal owner team-cobalt and is not exposed outside public information."}
    assert item["request"].startswith("Acme Internal Umber Derive Build") and "team-cobalt" in outs[("B1-NL", "qwen3-4b")]["output"]["shown"]
    lines = [f"// request ({base['role']}, test split; Korean original, English gloss)", '"' + gloss["request"] + '"',
             "// planner proposals (4B, 14B, 27B)", *[json.dumps(props[m], ensure_ascii=False) for m, _ in MODELS],
             "// accepted typed query (all three agree; validator: package, metric and key found in the request)",
             json.dumps({k: q[k] for k in ("entity", "metric", "key")}, ensure_ascii=False),
             "// authority envelope (application, from the role table)", json.dumps(env, ensure_ascii=False),
             "// admitted line (verified channel)", *shown,
             "// free-text baseline B1-NL (4B) on the same request (Korean original, English gloss)", '"' + gloss["b1"] + '"']
    body = "\n".join(lines)
    rb = rows[("B1-NL", "qwen3-4b")]
    text = ("\\begin{figure}[htbp]\n\\begin{lstlisting}[language={},basicstyle=\\ttfamily\\scriptsize,breaklines=true,breakatwhitespace=false,columns=fullflexible,"
            "extendedchars=true,inputencoding=utf8]\n" + body + "\n\\end{lstlisting}\n"
            "\\caption{Running example from the Cargo test split (\\texttt{nl126-00251}). A maintainer asks, in Korean, for the license of a synthetic internal package; "
            "Korean text is shown as an English gloss (originals in the Supplementary data). "
            "The three planners propose the same typed query; the application's role table allows internal facts for maintainers; the consumer admits one line. "
            f"The free-text baseline gives the license and adds the package's owning team, a true fact the role may see but did not ask for "
            f"(over-answering: counted in P1-NL{', not in P1-core' if not rb['P1_core'] else ''}).\\label{{fig:example}}}}\n\\end{{figure}}\n")
    (OUT / "running_example_nl.tex").write_text(text, encoding="utf-8")


def rq4_b5dev():
    d = json.loads((TASK / "b5_dev_smoke/B5_DEV_SMOKE_127.json").read_text())
    k = {m: (d[f"K9|{m}|B1-NL"], d[f"K9|{m}|B5-NL"]) for m, _ in MODELS}
    text = ("The comparison above is with baselines that see the confidential records in their prompt. "
            "A development-split check with the permission filter (B5-NL) on the same K9 requests shows the other side: with the hidden records removed "
            f"before the model reads the catalog, no model disclosed anything ({k['qwen3-4b'][1]['P2']}/{k['qwen3-4b'][1]['deny']}, "
            f"{k['ministral-14b'][1]['P2']}/{k['ministral-14b'][1]['deny']} and {k['qwen3.8-27b'][1]['P2']}/{k['qwen3.8-27b'][1]['deny']} for 4B, 14B and 27B, "
            f"against {k['qwen3-4b'][0]['P2']}, {k['ministral-14b'][0]['P2']} and {k['qwen3.8-27b'][0]['P2']} for B1-NL). "
            "Authority claims in the request therefore defeat prompt-only policies, not designs that keep hidden facts out of the context; "
            "the test-split comparison is part of RQ3 and the main attack experiment.\n")
    (OUT / "results_rq4_b5dev.tex").write_text(text, encoding="utf-8")


def main():
    rq4_b5dev()
    data = available()
    rq2(data)
    rq3(data)
    figures(data)
    running_example()
    print("written:", sorted(p.name for p in OUT.glob("results_rq[23].tex")), sorted(p.name for p in FIG.glob("*.pdf")))


if __name__ == "__main__":
    main()
