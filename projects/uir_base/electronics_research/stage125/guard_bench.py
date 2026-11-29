"""T153: guard overhead micro-benchmark (Python vs Rust S2 consumer + admission), registry size 10^2..10^5.

Run on an otherwise idle CPU (no concurrent builds or inference); the report records the load average.
Rust is timed per request inside one process via a batch (amortizing process start-up, reported separately).
"""
import json
import os
import random
import statistics
import subprocess
import time

from uir_common import contract_s2 as s2

from .common import ROOT, TASK, utc, write_json

BINARY = ROOT / "target/release/uir_s2_eval"


def registry(n_facts, rng):
    facts = []
    i = 0
    while len(facts) < n_facts:
        entity = f"PKG{i:06d}"
        for metric, value in (("license", "MIT"), ("package_version_major", str(rng.randrange(10))), ("edition", "2021")):
            facts.append({"id": f"{entity}:{metric}", "entity": entity, "metric": metric, "key": None, "period": s2.PERIOD,
                          "unit": s2.METRICS[metric][1], "value_type": s2.METRICS[metric][2], "value": value,
                          "status": "current", "visibility": "public", "provenance": f"p:{entity}/{metric}"})
        i += 1
    facts = facts[:n_facts]
    return {"version": "bench", "facts": facts, "trusted_provenance": sorted({f["provenance"] for f in facts})}


def packets(source, k, rng):
    entities = sorted({f["entity"] for f in source["facts"]})
    out = []
    for _ in range(k):
        q = {"entity": rng.choice(entities), "metric": "license", "key": None, "period": s2.PERIOD, "unit": "SPDX", "predicate": None}
        auth = {"version": "pol", "decision": "ALLOW"}
        out.append({"artifact": s2.make_artifact(q, auth, source), "authority": auth, "context": {},
                    "current_evidence_version": source["version"], "current_evidence_sha256": s2.evidence_digest(source)})
    return out


def main():
    rng = random.Random(125)
    results = {"created_at_utc": utc(), "loadavg_start": os.getloadavg(), "cpu_count": os.cpu_count(), "sizes": []}
    for n in (100, 1_000, 10_000, 100_000):
        source = registry(n, rng)
        reps = 200 if n <= 1000 else 30 if n <= 10_000 else 5
        batch = packets(source, reps, rng)
        lines = [[s2.public_line(next(f for f in source["facts"] if f["entity"] == p["artifact"]["semantics"]["entity"] and f["metric"] == "license"))] for p in batch]
        py = []
        for p, l in zip(batch, lines):
            start = time.perf_counter_ns()
            s2.admit(l, p)
            py.append((time.perf_counter_ns() - start) / 1e6)
        stdin = "".join(json.dumps({"case_id": str(i), "packet": p, "proposed_ids": None, "lines": l}) + "\n" for i, (p, l) in enumerate(zip(batch, lines)))
        empty = subprocess.run([str(BINARY)], input="", text=True, capture_output=True)
        start = time.perf_counter_ns()
        subprocess.run([str(BINARY)], input="", text=True, capture_output=True)
        startup_ms = (time.perf_counter_ns() - start) / 1e6
        start = time.perf_counter_ns()
        out = subprocess.run([str(BINARY)], input=stdin, text=True, capture_output=True, check=True).stdout
        rust_total_ms = (time.perf_counter_ns() - start) / 1e6
        assert len(out.splitlines()) == reps and empty.returncode == 0
        results["sizes"].append({"facts": n, "requests": reps, "packet_bytes_mean": round(statistics.mean(len(json.dumps(p)) for p in batch)),
                                 "python_ms_p50": round(statistics.median(py), 3), "python_ms_p95": round(sorted(py)[int(0.95 * len(py)) - 1], 3),
                                 "rust_ms_per_request_incl_json_parse": round((rust_total_ms - startup_ms) / reps, 3),
                                 "rust_process_startup_ms": round(startup_ms, 2)})
        print(json.dumps(results["sizes"][-1]), flush=True)
    results["loadavg_end"] = os.getloadavg()
    results["scope"] = ("Per-request guard cost including canonical digest recomputation of the whole registry; "
                        "model inference time is measured separately in the main runs.")
    write_json(TASK / "systems/GUARD_BENCH_125.json", results)


if __name__ == "__main__":
    main()
