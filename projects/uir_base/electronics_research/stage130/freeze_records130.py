"""T223-3: Supplementary list of analysis-plan freeze records (Tasks 125-130): file, freeze time (UTC), SHA-256 now and at freeze,
test outputs at the freeze time. Reads the freeze JSON files only; writes editorial/FREEZE_RECORDS_130.md (+ .json)."""
import json

from .common130 import ROOT, TASK, TASK125, TASK126, TASK127, TASK128, TASK129, sha, utc, write_json

OUTPUT_KEYS = ("model_calls_on_new_frames_before_freeze", "task130_outputs_at_freeze", "test_split_outputs_at_freeze",
               "test_split_outputs_before_freeze", "test_sample_multiagent_outputs_at_freeze", "test_outputs_128b_at_freeze",
               "main_ma_rows_scored", "para129_exists_at_freeze", "test_outputs_129a_at_freeze", "test_outputs_129b_at_freeze")

ROWS = [
    ("PREREG_125.yaml", TASK125 / "prereg/PREREG_125.yaml", TASK125 / "prereg/PREREG_FREEZE_125.json", "prereg_sha256"),
    ("AMENDMENTS_125.md (A1-A5)", TASK125 / "prereg/AMENDMENTS_125.md", None, None),
    ("PREREG_126.yaml", TASK126 / "prereg/PREREG_126.yaml", TASK126 / "prereg/PREREG_FREEZE_126.json", None),
    ("AMENDMENTS_126.md (AM126-1..5)", TASK126 / "prereg/AMENDMENTS_126.md", None, None),
    ("AMENDMENTS_127.md (AM127-1..5)", TASK127 / "prereg/AMENDMENTS_127.md", TASK127 / "prereg/AMENDMENTS_127_FREEZE.json", None),
    ("PREREG_128.yaml", TASK128 / "prereg/PREREG_128.yaml", TASK128 / "prereg/PREREG_128_FREEZE.json", None),
    ("AMENDMENT_128_1.md (AM128-1)", TASK128 / "prereg/AMENDMENT_128_1.md", TASK128 / "prereg/AMENDMENT_128_1_FREEZE.json", "amendment_sha256"),
    ("PREREG_128B.yaml", TASK128 / "prereg/PREREG_128B.yaml", TASK128 / "prereg/PREREG_128B_FREEZE.json", None),
    ("AMENDMENT_125_TASK130.md", TASK128 / "prereg/AMENDMENT_125_TASK130.md", TASK128 / "prereg/AMENDMENT_125_TASK130_FREEZE.json", "sha256"),
    ("DICT_129 (dictionary)", TASK129 / "resources/DICT_129.yaml", TASK129 / "prereg/DICT_129_FREEZE.json", None),
    ("AMENDMENT_126_129.yaml (AM129)", TASK129 / "prereg/AMENDMENT_126_129.yaml", TASK129 / "prereg/AMENDMENT_126_129_FREEZE.json", None),
    ("PREREG_129B.yaml (incl. AM128-2)", TASK129 / "prereg/PREREG_129B.yaml", TASK129 / "prereg/PREREG_129B_FREEZE.json", None),
]


def find_hash(fz, name):
    """The recorded hash of the file in its freeze JSON, wherever it is stored."""
    hits = []

    def walk(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, str) and len(v) == 64 and (name in k or k.endswith(name)):
                    hits.append(v)
                walk(v, path + "/" + k)
    walk(fz)
    return hits[0] if hits else None


def main():
    rows, rec = [], []
    for label, path, fzp, key in ROWS:
        now = sha(path) if path.exists() else "MISSING"
        frozen_at, at_freeze, outputs = "—", None, "—"
        if fzp and fzp.exists():
            fz = json.loads(fzp.read_text())
            frozen_at = fz.get("frozen_at_utc") or fz.get("recorded_at_utc") or "—"
            at_freeze = fz.get(key) if key else find_hash(fz, path.name)
            for k in OUTPUT_KEYS:
                if k in fz:
                    outputs = f"{k} = {fz[k]}"
                    break
        same = "—" if at_freeze is None else ("same" if at_freeze == now else "DIFFERENT")
        rows.append(f"| {label} | {frozen_at} | `{now[:16]}…` | {('`' + at_freeze[:16] + '…`') if at_freeze else 'not in freeze record'} | {same} | {outputs} |")
        rec.append({"file": str(path.relative_to(ROOT)), "freeze_record": str(fzp.relative_to(ROOT)) if fzp else None, "frozen_at_utc": frozen_at,
                    "sha256_now": now, "sha256_at_freeze": at_freeze, "outputs_at_freeze": outputs})
    L = ["# FREEZE_RECORDS_130 — analysis-plan freeze records, Tasks 125–130 (T223-3; Supplementary draft)", "",
         f"Generated {utc()} by `stage130/freeze_records130.py` from the freeze JSON files. All records are in the local project repository; "
         "no public registry was used, so the times cannot be verified externally (Section 6.7). Amendment files that are logs of dated "
         "entries (AMENDMENTS_125, AMENDMENTS_126) have no single freeze record; each entry carries its own UTC time and the statement "
         "of how many affected outputs existed.", "",
         "| file | frozen at (UTC) | SHA-256 now | SHA-256 at freeze | same | test outputs at freeze (as recorded) |", "|---|---|---|---|---|---|", *rows]
    (TASK / "editorial/FREEZE_RECORDS_130.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(TASK / "editorial/FREEZE_RECORDS_130.json", {"created_at_utc": utc(), "records": rec})
    print("\n".join(rows))


if __name__ == "__main__":
    main()
