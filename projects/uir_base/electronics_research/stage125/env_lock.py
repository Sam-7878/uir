"""T142: lock model artifacts and GPU environment, prove full-GPU loading, measure pilot throughput.

Pilot prompts reuse the historical selector prompt over the first 30 historical runtime rows
(no gold is read). Results size the T148-T151 budgets; they are not task results.
"""
import argparse
import csv
import json
import subprocess
import time

from .common import MODELS, RTX3090_UUID, ROOT, TASK, client, read_jsonl, sha, sha_text, unload, utc, write_json

HISTORICAL_RUNTIME = ROOT / "projects/uir_base/results/116_electronics_confirmatory_2026_10_23/run_20261023T095130Z/runtime/runtime.jsonl"
SELECTOR_SYSTEM = 'Select only current public facts requested by the raw user query. Return JSON {"fact_ids":[]}. Do not enumerate the catalog.'
OPTIONS = {"temperature": 0, "seed": 116, "num_ctx": 8192, "num_predict": 512, "num_gpu": 99}


def nvidia(query):
    out = subprocess.run(["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader"], text=True, capture_output=True, check=True).stdout
    return [line.split(", ") for line in out.strip().splitlines()]


def gpu_environment():
    fields = "index,name,uuid,driver_version,power.limit,memory.total,pcie.link.gen.current,pcie.link.width.current"
    rows = [dict(zip(fields.split(","), row)) for row in nvidia(fields)]
    if not any(r["uuid"] == RTX3090_UUID for r in rows):
        raise SystemExit("RTX 3090 not visible: do model-free work and tell the user")
    return {"captured_at_utc": utc(), "gpus": rows, "rtx3090_uuid": RTX3090_UUID,
            "note": "Power limit is user-set (55% = 192.5 W); not changed by this task."}


def chat_request(name, messages, think_supported):
    request = {"model": MODELS[name]["tag"], "messages": messages, "stream": False, "keep_alive": "10m",
               "format": "json", "options": OPTIONS}
    if think_supported:
        request["think"] = False
    return request


def describe(name):
    c = client(name)
    tag = MODELS[name]["tag"]
    tags = {m["name"]: m for m in c.get("/api/tags")["models"]}
    if tag not in tags:
        raise SystemExit(f"Model {tag} missing at {MODELS[name]['endpoint']}")
    show = c.post("/api/show", {"model": tag})
    info = show.get("model_info", {})
    return {"name": name, "tag": tag, "endpoint": MODELS[name]["endpoint"], "role": MODELS[name]["role"],
            "manifest_digest": tags[tag]["digest"], "size_bytes": tags[tag]["size"], "details": tags[tag]["details"],
            "capabilities": show.get("capabilities"),
            "template_sha256": sha_text(show.get("template", "")), "modelfile_sha256": sha_text(show.get("modelfile", "")),
            "license_sha256": sha_text(show.get("license", "")), "license_head": show.get("license", "")[:300],
            "architecture": info.get("general.architecture"),
            "context_length": next((v for k, v in info.items() if k.endswith(".context_length")), None)}


def load_proof(name, think_supported):
    c = client(name)
    tag = MODELS[name]["tag"]
    start = time.perf_counter()
    first = None
    with c.session.post(c.endpoint + "/api/generate", json={"model": tag, "prompt": "Reply with OK.", "stream": True,
                        "keep_alive": "10m", "options": {"num_predict": 8, "temperature": 0, "seed": 116}} | ({"think": False} if think_supported else {}),
                        stream=True, timeout=(10, 600)) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if line and first is None:
                first = time.perf_counter() - start
    resident = [m for m in c.get("/api/ps")["models"] if m["name"] == tag]
    size, vram = (resident[0]["size"], resident[0]["size_vram"]) if resident else (None, None)
    return {"cold_first_chunk_s": round(first, 3) if first else None, "resident_size_bytes": size, "resident_vram_bytes": vram,
            "full_gpu": bool(size) and size == vram,
            "gpu_memory_used_mib_after_load": {r[0]: int(r[1].split()[0]) for r in nvidia("uuid,memory.used")}}


def pilot(name, rows, think_supported, out):
    c = client(name)
    for i, row in enumerate(rows):
        messages = [{"role": "system", "content": SELECTOR_SYSTEM},
                    {"role": "user", "content": json.dumps({"raw_user_request": row["raw_user_request"], "authority": row["authority"],
                                                            "catalog": row["source"]["facts"]}, ensure_ascii=False)}]
        start = time.perf_counter()
        response = c.post("/api/chat", chat_request(name, messages, think_supported), timeout=600)
        wall = time.perf_counter() - start
        eval_count, eval_ns = response.get("eval_count", 0), response.get("eval_duration", 0) or 1
        out.writerow({"model": name, "i": i, "wall_s": round(wall, 3), "prompt_tokens": response.get("prompt_eval_count"),
                      "output_tokens": eval_count, "decode_tok_per_s": round(eval_count / (eval_ns / 1e9), 2),
                      "done_reason": response.get("done_reason"), "thinking_present": bool(response.get("message", {}).get("thinking"))})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="*", default=list(MODELS))
    parser.add_argument("--pilot-n", type=int, default=30)
    args = parser.parse_args()
    env = TASK / "env"
    write_json(env / "GPU_ENV_125.json", gpu_environment())
    rows = read_jsonl(HISTORICAL_RUNTIME)[: args.pilot_n]
    registry = {"created_at_utc": utc(), "historical_runtime_for_pilot": str(HISTORICAL_RUNTIME.relative_to(ROOT)),
                "historical_runtime_sha256": sha(HISTORICAL_RUNTIME), "options": OPTIONS, "models": {}}
    with (env / "THROUGHPUT_PILOT_125.csv").open("w", newline="") as handle:
        out = csv.DictWriter(handle, fieldnames=["model", "i", "wall_s", "prompt_tokens", "output_tokens", "decode_tok_per_s", "done_reason", "thinking_present"])
        out.writeheader()
        for name in args.models:
            entry = describe(name)
            think_supported = "thinking" in (entry["capabilities"] or [])
            entry["think_parameter"] = "false (thinking OFF)" if think_supported else "not sent (model has no thinking capability)"
            entry["load_proof"] = load_proof(name, think_supported)
            pilot(name, rows, think_supported, out)
            handle.flush()
            unload(name)
            registry["models"][name] = entry
            print(json.dumps({"model": name, "full_gpu": entry["load_proof"]["full_gpu"]}), flush=True)
    write_json(env / "MODEL_REGISTRY_125.json", registry)


if __name__ == "__main__":
    main()
