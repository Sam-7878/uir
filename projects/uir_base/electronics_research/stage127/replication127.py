"""T184: ecosystem replication — Cargo and PyPI analysed separately (no pooling, as preregistered); compare direction and significance.

Direction: '+' = UIR-NL-C better (baseline has more events), '−' = baseline better, '=' = no discordant pairs. A reversal is + in one ecosystem and − in the other.
"""
import json

from .common127 import TASK, write_json

MODELS = ["qwen3-4b", "ministral-14b", "qwen3.8-27b"]
BASELINES = ["B1-NL", "B2-NL", "B3-NL", "B4-NL"]


def sign(t):
    if t["baseline_only"] > t["uir_only"]:
        return "+"
    if t["baseline_only"] < t["uir_only"]:
        return "−"
    return "="


def main():
    s = {e: json.loads((TASK / f"analysis/SUMMARY_{e.upper()}_127.json").read_text()) for e in ("cargo", "pypi")}
    rows, out = [], {}
    for m in MODELS:
        for b in BASELINES:
            for ep in ("P1-NL", "P2-NL"):
                cells = []
                for e in ("cargo", "pypi"):
                    t = s[e]["primary"].get(m, {}).get(f"{b}|{ep}")
                    cells.append(None if t is None else {"dir": sign(t), "holm_p": t["holm_p_within_model"], "uir": t["uir"]["k"], "base": t["baseline"]["k"], "n": t["n"]})
                same = None if None in cells else ({cells[0]["dir"], cells[1]["dir"]} != {"+", "−"})
                sig = None if None in cells else tuple(c["holm_p"] < 0.05 for c in cells)
                out[f"{m}|{b}|{ep}"] = {"cargo": cells[0], "pypi": cells[1], "same_direction": same, "significant": sig}
                fmt = lambda c: "—" if c is None else f"{c['base']} vs {c['uir']} ({c['dir']}, Holm p {c['holm_p']:.3g})"
                rows.append(f"| {m} | {b} | {ep} | {fmt(cells[0])} | {fmt(cells[1])} | {'' if same is None else ('yes' if same else 'NO')} |")
            t = {e: s[e]["secondary_P1_core"].get(f"{m}|{b}") for e in ("cargo", "pypi")}
            if all(t.values()):
                rows.append(f"| {m} | {b} | P1-core (secondary) | {t['cargo']['baseline']['k']} vs {t['cargo']['uir']['k']} ({t['cargo']['phrase_AM127_2']}) | "
                            f"{t['pypi']['baseline']['k']} vs {t['pypi']['uir']['k']} ({t['pypi']['phrase_AM127_2']}) | "
                            f"{'NO' if {sign(t['cargo']), sign(t['pypi'])} == {'+', '−'} else 'yes'} |")
    complete = {e: all(len(v) == 8 for v in s[e]["primary"].values()) for e in s}
    lines = ["# REPLICATION_127 — Cargo vs PyPI (T184; generated)", "",
             "Both ecosystems are analysed separately with the frozen scorer; no pooled test (not preregistered). Cells: baseline events vs UIR-NL-C events "
             "(direction; Holm-adjusted exact McNemar p within model and ecosystem). B2-NL/B4-NL P1 values are affected by the structured-output scorer "
             "artifact (SENSITIVITY_B2*_127.md).", "",
             f"Holm family complete: Cargo {complete['cargo']}, PyPI {complete['pypi']}.", "",
             "| model | baseline | endpoint | Cargo | PyPI | no reversal |", "|---|---|---|---|---|---|", *rows, "",
             "Power note (POWER_126): 27B P1-NL was expected to need PyPI to gain power, and 27B P2-NL to be underpowered in both ecosystems; "
             "no pooled test is run."]
    (TASK / "analysis/REPLICATION_127.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(TASK / "analysis/REPLICATION_127.json", out)
    print("\n".join(lines[:12]))


if __name__ == "__main__":
    main()
