"""T145: second ecosystem (PyPI, author decision D2) from public JSON metadata only.

Frame rule (fixed before model exposure): walk the hugovk top-pypi-packages 30-day list (ranks
1..N) in order, keep the first package of each GitHub owner found in project URLs. Only the
PyPI JSON response bytes for the latest release are kept; no distribution is downloaded.
"""
import argparse
import hashlib
import json
import re
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .common import ROOT, TASK, utc, write_json

HEADERS = {"User-Agent": "UIR125-SourceFrame/1 (https://github.com/Sam-7878/UIR)", "Accept": "application/json"}
RANKING_URL = "https://hugovk.dev/top-pypi-packages/top-pypi-packages-30-days.min.json"
HOSTS = {"pypi.org", "hugovk.dev"}
OUT = TASK / "data/sources/pypi"
_last = [0.0]


def get(url, limit, pause=0.5):
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in HOSTS:
        raise ValueError("UNAPPROVED_HOST")
    wait = pause - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.monotonic()
    with urlopen(Request(url, headers=HEADERS), timeout=30) as response:
        if urlsplit(response.url).hostname not in HOSTS:
            raise ValueError("UNAPPROVED_REDIRECT")
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("SIZE_LIMIT")
    return data


def github_owner(info):
    urls = list((info.get("project_urls") or {}).values()) + [info.get("home_page") or ""]
    for url in urls:
        match = re.match(r"https?://(?:www\.)?github\.com/([^/]+)/[^/]+", url or "", re.I)
        if match and match[1].lower() not in {"sponsors", "orgs"}:
            return match[1].lower()
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-rank", type=int, default=800)
    args = parser.parse_args()
    (OUT / "metadata").mkdir(parents=True, exist_ok=True)
    ranking_raw = get(RANKING_URL, 20 * 1024 * 1024)
    (OUT / "top-pypi-packages-30-days.min.json").write_bytes(ranking_raw)
    ranking = json.loads(ranking_raw)
    rows = ranking["rows"][: args.max_rank]
    plan = {"created_at_utc": utc(), "ranking_source": RANKING_URL, "ranking_last_update": ranking.get("last_update"),
            "ranking_sha256": hashlib.sha256(ranking_raw).hexdigest(),
            "frame_rule": f"ranks 1-{args.max_rank} of the 30-day download list; first package per GitHub owner from project URLs",
            "downloads_of_distributions": 0, "model_exposure_before_freeze": 0}
    write_json(OUT / "ACQUISITION_PLAN_125.json", plan)
    records, failures, owners = [], [], set()
    for rank, row in enumerate(rows, start=1):
        name = row["project"]
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            continue
        try:
            raw = get(f"https://pypi.org/pypi/{name}/json", 8 * 1024 * 1024)
            info = json.loads(raw)["info"]
        except Exception as exc:
            failures.append({"rank": rank, "name": name, "error": type(exc).__name__})
            continue
        owner = github_owner(info)
        if owner is None or owner in owners:
            continue
        owners.add(owner)
        info_bytes = json.dumps(info, sort_keys=True, ensure_ascii=False).encode("utf-8")
        path = OUT / "metadata" / f"{owner}__{name}.json"
        path.write_bytes(info_bytes)
        records.append({"rank": rank, "owner": owner, "name": name, "version": info.get("version"),
                        "info_sha256": hashlib.sha256(info_bytes).hexdigest(), "response_sha256": hashlib.sha256(raw).hexdigest(),
                        "metadata_ref": str(path.relative_to(ROOT)), "retrieved_at_utc": utc()})
        if rank % 100 == 0:
            print(json.dumps({"rank": rank, "frame_so_far": len(records)}), flush=True)
    write_json(OUT / "FRAME_PYPI_125.json", {"plan": plan, "records": records, "failures": failures})
    print(json.dumps({"frame": len(records), "failures": len(failures)}))


if __name__ == "__main__":
    main()
