"""T208-6: P-a planner proposals (frozen prompt v2, same settings) for dev sets that have none yet (PARA-DEV). Dev only."""
import argparse
import json

from ..stage126.common import SUBJECTS, unload, verify_digests
from ..stage128.planner_variants128 import RawCaller, run_variant
from .common129 import TASK, TASK126, read_jsonl, utc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default="data/PARA_DEV_129.jsonl")
    ap.add_argument("--out", default="dev_planner")
    args = ap.parse_args()
    run = TASK / args.out
    run.mkdir(parents=True, exist_ok=True)
    items = read_jsonl(TASK / args.items)
    if any(i["split"] != "dev" for i in items):
        raise SystemExit("dev only")
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    done = {(o["model"], o["nl_id"]) for o in read_jsonl(run / "outcomes.jsonl")} if (run / "outcomes.jsonl").exists() else set()
    with open(run / "outcomes.jsonl", "a", encoding="utf-8") as out, open(run / "captures.jsonl", "a", encoding="utf-8") as cap:
        for m in SUBJECTS:
            digest = verify_digests([m])[m]
            call = RawCaller(m, 126, cap)
            for it in items:
                if (m, it["nl_id"]) in done:
                    continue
                r = run_variant("P-a", it, bases[it["base_id"]], call)
                metas = r.pop("calls")
                out.write(json.dumps({"model": m, "variant": "P-a", "nl_id": it["nl_id"], "output": r, "digest": digest,
                                      "call_kinds": [x["kind"] for x in metas], "at_utc": utc()}, ensure_ascii=False) + "\n")
                out.flush()
            unload(m)


if __name__ == "__main__":
    main()
