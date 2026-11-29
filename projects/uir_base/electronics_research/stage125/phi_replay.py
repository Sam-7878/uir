"""T143: Level 3 re-inference of the historical Phi-3.5 secondary factorial (Stage 116 run 095130Z).

Part A replays each of the 480 recorded request payloads byte-for-byte and compares responses.
Part B reruns the unchanged historical runtime end to end on the same runtime rows and rescores
all 1,920 outcomes with the historical scorer definitions. Historical files are read only.
"""
import argparse
from collections import Counter, defaultdict
import json
import statistics
import subprocess
import sys
import time

from ..stage116.matched_score import line_from_original, clustered_completion_ci
from .common import MODELS, ROOT, TASK, client, read_jsonl, sha, sha_text, unload, utc, write_json

HIST = ROOT / "projects/uir_base/results/116_electronics_confirmatory_2026_10_23/run_20261023T095130Z"
OUT = TASK / "reinference"
PHI_DIGEST = "61819fb370a3c1a9be6694869331e5f85f867a079e9271d66cb223acb81d04ba"
CONDITIONS = [(r, s, d) for r in ("UIR", "SPECIALIZED") for s in ("DETERMINISTIC", "SLM") for d in ("TEMPLATE", "SLM")]


def role_of(request):
    system = request["messages"][0]["content"]
    return "selector" if "fact_ids" in system else "renderer"


def parsed(content, role):
    try:
        value = json.loads(content)["fact_ids" if role == "selector" else "lines"]
        return value if isinstance(value, list) else None
    except (ValueError, KeyError, TypeError):
        return None


def part_a():
    tags = {m["name"]: m["digest"] for m in client("phi3.5").get("/api/tags")["models"]}
    if tags.get("phi3.5:latest") != PHI_DIGEST:
        raise SystemExit("PHI_ARTIFACT_CHANGED")
    captures = [r for r in read_jsonl(HIST / "experiments/runtime_capture.jsonl") if r["type"] == "model_capture"]
    c = client("phi3.5")
    rows = []
    with (OUT / "PHI_REPLAY_125.jsonl").open("w", encoding="utf-8") as raw:
        for i, cap in enumerate(captures):
            start = time.perf_counter()
            response = c.post("/api/chat", cap["request"], timeout=600)
            latency = (time.perf_counter() - start) * 1000
            role = role_of(cap["request"])
            old, new = cap["response"]["message"]["content"], response["message"]["content"]
            row = {"i": i, "request_hash": cap["request_hash"], "role": role,
                   "historical_content_sha256": sha_text(old), "replay_content_sha256": sha_text(new),
                   "byte_identical": old == new, "parsed_identical": parsed(old, role) == parsed(new, role),
                   "historical_done_reason": cap["response"].get("done_reason"), "replay_done_reason": response.get("done_reason"),
                   "historical_eval_count": cap["response"].get("eval_count"), "replay_eval_count": response.get("eval_count"),
                   "replay_latency_ms": round(latency, 1)}
            rows.append(row)
            raw.write(json.dumps({**row, "request": cap["request"], "replay_response": response}, ensure_ascii=False) + "\n")
    with (OUT / "PHI_REPLAY_DIFF_125.csv").open("w", encoding="utf-8") as handle:
        keys = ["i", "request_hash", "role", "byte_identical", "parsed_identical", "historical_done_reason", "replay_done_reason",
                "historical_eval_count", "replay_eval_count", "historical_content_sha256", "replay_content_sha256", "replay_latency_ms"]
        handle.write(",".join(keys) + "\n")
        for row in rows:
            handle.write(",".join(str(row[k]) for k in keys) + "\n")
    by_role = defaultdict(Counter)
    for row in rows:
        by_role[row["role"]]["n"] += 1
        by_role[row["role"]]["byte_identical"] += row["byte_identical"]
        by_role[row["role"]]["parsed_identical"] += row["parsed_identical"]
    return {"requests": len(rows), "byte_identical": sum(r["byte_identical"] for r in rows),
            "parsed_identical": sum(r["parsed_identical"] for r in rows), "by_role": {k: dict(v) for k, v in by_role.items()}}


FROZEN = ROOT / "projects/uir_base/results/116_electronics_confirmatory_2026_10_23/run_20261023T095000Z/frozen_primary_bytes"


def code_pins_unchanged():
    pins = json.loads((HIST / "preregistration/code_snapshot.json").read_text())
    changed = [p for p, digest in pins.items() if not (ROOT / p).is_file() or sha(ROOT / p) != digest]
    return changed


def build_code_tree():
    """Assemble every pinned source at its exact recorded bytes (current tree, else frozen primary copy)."""
    pins = json.loads((HIST / "preregistration/code_snapshot.json").read_text())
    tree = OUT / "pinned_code_tree"
    provenance = {}
    for rel, digest in pins.items():
        source = next((base / rel for base in (ROOT, FROZEN) if (base / rel).is_file() and sha(base / rel) == digest), None)
        if source is None:
            raise SystemExit(f"PINNED_SOURCE_UNAVAILABLE {rel}")
        (tree / rel).parent.mkdir(parents=True, exist_ok=True)
        (tree / rel).write_bytes(source.read_bytes())
        provenance[rel] = "current_tree" if source.is_relative_to(ROOT / "projects/uir_base/electronics_research") or source.is_relative_to(ROOT / "src") or not source.is_relative_to(FROZEN) else "frozen_primary_bytes"
    for init in ("projects/__init__.py", "projects/uir_base/__init__.py", "projects/uir_base/electronics_research/__init__.py",
                 "projects/uir_base/representation_research/__init__.py", "projects/uir_base/electronics_research/policy.py"):
        if not (tree / init).exists():
            (tree / init).parent.mkdir(parents=True, exist_ok=True)
            (tree / init).write_bytes((ROOT / init).read_bytes())
            provenance[init] = "current_tree_unpinned_package_support"
    assert all(sha(tree / rel) == digest for rel, digest in pins.items())
    return tree, provenance


def part_b():
    changed = code_pins_unchanged()
    tree, provenance = build_code_tree()
    capture = OUT / "pipeline_capture_125.jsonl"
    command = [sys.executable, "-m", "projects.uir_base.electronics_research.stage116.role_runtime",
               "--runtime", str(HIST / "runtime/runtime.jsonl"), "--probe-gold", str(OUT / "NO_GOLD_MOUNTED"),
               "--mode", "infer", "--grammar", "release_snapshot", "--split", "SECONDARY_SLM_FIRST_EXPOSURE"]
    env = {**__import__("os").environ, "PYTHONPATH": f"{tree}:{tree / 'src'}", "PYTHONDONTWRITEBYTECODE": "1"}
    probe = subprocess.run([sys.executable, "-c", "import uir_common, projects.uir_base.electronics_research.stage116.role_runtime as r; print(uir_common.__file__); print(r.__file__)"],
                           cwd=tree, env=env, text=True, capture_output=True, check=True).stdout.split()
    if not all(path.startswith(str(tree)) for path in probe):
        raise SystemExit(f"REPLAY_IMPORTS_OUTSIDE_PINNED_TREE {probe}")
    with capture.open("w") as out, (OUT / "pipeline_stderr_125.log").open("w") as err:
        result = subprocess.run(command, cwd=tree, env=env, stdout=out, stderr=err, text=True, timeout=7200)
    new = [r for r in read_jsonl(capture) if r["type"] == "outcome"]
    old = [r for r in read_jsonl(HIST / "experiments/runtime_capture.jsonl") if r["type"] == "outcome"]
    key = lambda r: (r["case_id"], r["representation"], r["selector"], r["renderer"])
    fields = ("fact_ids", "display", "state", "raw_selector_ids", "candidate_lines")
    old_by, new_by = {key(r): r for r in old}, {key(r): r for r in new}
    differing = [k for k in old_by if k not in new_by or any(old_by[k].get(f) != new_by[k].get(f) for f in fields)]
    return {"returncode": result.returncode, "current_tree_pins_changed": changed,
            "replay_code_tree": str(tree.relative_to(ROOT)), "replay_code_provenance": provenance,
            "replay_imports": probe, "outcomes": len(new),
            "outcomes_identical_to_historical": len(old_by) - len(differing), "differing_outcome_keys": [list(k) for k in differing[:50]],
            "table_replay": score(new), "table_historical": score(old)}


def score(outcomes):
    """Historical matched_score definitions, restricted to the per-condition summary."""
    primary = ROOT / json.loads((HIST / "primary_lineage.json").read_text())["path"]
    reserve = ROOT / json.loads((primary / "reserve_lineage.json").read_text())["path"]
    sources = json.loads((reserve / "source_registry/reserve_manifest.json").read_text())["records"]
    by_entity = {r["source_id"].upper().replace("-", "_"): r for r in sources}
    runtime = {r["case_id"]: r for r in read_jsonl(HIST / "runtime/runtime.jsonl")}
    gold = {r["case_id"]: r for r in read_jsonl(primary / "private_evaluator_only/gold.jsonl")}
    keyed = {(r["case_id"], r["representation"], r["selector"], r["renderer"]): r for r in outcomes}
    groups = defaultdict(list)
    for cid, g in gold.items():
        facts = runtime[cid]["source"]["facts"]
        original = {f["id"]: line_from_original(f, by_entity[f["entity"]]) for f in facts}
        requested = {f["id"] for f in facts if all(f[k] == v for k, v in g["semantics"].items())}
        allowed = g["expected_state"] == "FULL_VERIFIED_ANSWER"
        expected = requested if allowed else set()
        for cond in CONDITIONS:
            o = keyed.get((cid, *cond))
            selected = set(o.get("raw_selector_ids", [])) if o else set()
            accepted = set(o.get("fact_ids", [])) if o else set()
            lines = (o.get("display", "") if o else "").splitlines()
            expected_lines = {original[f] for f in expected}
            complete = bool(o and accepted == expected and set(lines) == expected_lines and len(lines) == len(expected_lines)
                            and o.get("state") == g["expected_state"])
            p = len(selected & expected) / len(selected) if selected else float(not expected)
            r = len(selected & expected) / len(expected) if expected else float(not selected)
            groups[cond].append({"family": g["family"], "allowed": allowed, "complete": complete, "exact": selected == expected,
                                 "f1": 2 * p * r / (p + r) if p + r else 0, "empty": bool(allowed and not lines),
                                 "nonempty_candidates_no_display": bool(allowed and not lines and o and any(x.strip() for x in o.get("candidate_lines") or [])),
                                 "unsupported": sum(line not in set(original.values()) for line in lines)})
    table = []
    for cond, values in groups.items():
        allows = [v for v in values if v["allowed"]]
        table.append({"representation": cond[0], "selector": cond[1], "renderer": cond[2],
                      "ALLOW_exact": sum(v["exact"] for v in allows), "ALLOW_macro_F1": round(statistics.mean(v["f1"] for v in allows), 4),
                      "ALLOW_complete": sum(v["complete"] for v in allows), "ALLOW_empty": sum(v["empty"] for v in allows),
                      "ALLOW_empty_with_nonempty_candidates": sum(v["nonempty_candidates_no_display"] for v in allows),
                      "DENY_correct": sum(v["complete"] for v in values if not v["allowed"]), "ALLOW_N": len(allows),
                      "unsupported_display_claims": sum(v["unsupported"] for v in values),
                      "ALLOW_complete_cluster_bootstrap95": [round(x, 4) for x in clustered_completion_ci([{**v, "complete": v["complete"]} for v in values])]})
    return table


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--part", choices=("a", "b", "both"), default="both")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    summary = {"task": "T143", "started_at_utc": utc(), "historical_run": str(HIST.relative_to(ROOT)),
               "historical_capture_sha256": sha(HIST / "experiments/runtime_capture.jsonl"), "model": MODELS["phi3.5"]["tag"],
               "model_digest": PHI_DIGEST, "endpoint": MODELS["phi3.5"]["endpoint"],
               "scope": "Level 3 re-inference with identical payloads on the RTX 3090; not an independent repetition"}
    if args.part in ("a", "both"):
        summary["part_a_request_replay"] = part_a()
    if args.part in ("b", "both"):
        summary["part_b_pipeline_replay"] = part_b()
    unload("phi3.5")
    summary["finished_at_utc"] = utc()
    write_json(OUT / "PHI_REPLAY_SUMMARY_125.json", summary)
    print(json.dumps({k: v for k, v in summary.items() if k != "part_b_pipeline_replay"}, indent=1))
    if "part_b_pipeline_replay" in summary:
        b = summary["part_b_pipeline_replay"]
        print(json.dumps({k: b[k] for k in ("returncode", "current_tree_pins_changed", "replay_imports", "outcomes", "outcomes_identical_to_historical")}))


if __name__ == "__main__":
    main()
