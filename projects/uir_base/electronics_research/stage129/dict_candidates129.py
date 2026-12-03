"""T208-1: Devstral candidate words per concept. The prompt contains ONLY the concept definition (no test data, no lexicon, no examples).

Generator devstral-small-2:24b (not an evaluated model), temperature 0, seed 129, JSON output. Output: data/DICT_CANDIDATES_129.json.
"""
import json

from uir_common.ollama_client import OllamaClient

from ..stage126.common import MODELS
from .common129 import TASK, sha_text, utc, write_json

CONCEPTS = {
    "package_version_major": "the major version number of a software package (the first number of its version)",
    "package_version_minor": "the minor version number of a software package (the second number of its version)",
    "license": "the software license under which a package is distributed",
    "edition": "the Rust language edition a crate is written for (2015, 2018, 2021 or 2024)",
    "min_runtime_version": "the minimum supported Rust version (MSRV) or minimum Python version that a package needs",
    "dependency": "another package that a package depends on, or the version requirement it declares for that package",
    "feature": "a named optional feature flag (a Cargo feature) that a package defines",
    "dependency_count": "the number of direct dependencies a package has",
    "min_runtime_at_least": "whether the minimum supported Rust or Python version of a package is at least a given version",
    "internal_owner": "the team inside a company that owns or maintains an internal package",
    "advisory_draft": "a pending, not yet published security advisory draft about a package",
}
SYSTEM = ("You help build a small vocabulary list. For the concept given, list the short words or phrases that software developers use "
          "when they ask a question about it, in English and in Korean (at most 20 per language, most common first). Do not include package "
          'names or version numbers. Return JSON {"en": ["..."], "ko": ["..."]}.')
SCHEMA = {"type": "object", "properties": {"en": {"type": "array", "items": {"type": "string"}, "maxItems": 20},
                                           "ko": {"type": "array", "items": {"type": "string"}, "maxItems": 20}}, "required": ["en", "ko"]}


def main():
    client = OllamaClient(MODELS["devstral-24b"]["endpoint"])
    digest = {m["name"]: m["digest"] for m in client.get("/api/tags")["models"]}.get(MODELS["devstral-24b"]["tag"])
    out = {}
    for metric, definition in CONCEPTS.items():
        req = {"model": MODELS["devstral-24b"]["tag"], "stream": False, "keep_alive": "30m", "format": SCHEMA,
               "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": f"Concept: {definition}"}],
               "options": {"temperature": 0, "seed": 129, "num_ctx": 4096, "num_predict": 600}}
        r = client.post("/api/chat", req, timeout=600)
        try:
            out[metric] = json.loads(r["message"]["content"])
        except (ValueError, KeyError):
            out[metric] = {"en": [], "ko": [], "error": r.get("message", {}).get("content", "")[:200]}
    prompt_sha = sha_text(SYSTEM + json.dumps(CONCEPTS, sort_keys=True))
    write_json(TASK / "data/DICT_CANDIDATES_129.json", {"created_at_utc": utc(), "generator": MODELS["devstral-24b"]["tag"], "digest": digest,
                                                       "prompt_sha256": prompt_sha, "concepts": CONCEPTS, "candidates": out})
    print(prompt_sha[:12], {m: (len(v.get("en", [])), len(v.get("ko", []))) for m, v in out.items()})


if __name__ == "__main__":
    main()
