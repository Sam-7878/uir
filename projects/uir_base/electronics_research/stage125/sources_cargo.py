"""T145: new held-out Cargo frame from crates.io download ranks 501-1500 (never executes package code).

Frame rule (fixed before any model sees these sources): walk ranks 501-1500 in order, keep the first
eligible package of each GitHub owner, exclude every owner of the historical 142-source reserve and
the historical pilot publishers. Only the normalized Cargo.toml bytes and the archive SHA-256 are kept.
"""
import argparse
import gzip
import hashlib
from io import BytesIO
import json
import re
import tarfile
import time
import tomllib
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .common import ROOT, TASK, utc, write_json

HEADERS = {"User-Agent": "UIR125-SourceFrame/1 (https://github.com/Sam-7878/UIR)", "Accept": "application/json,application/octet-stream"}
HOSTS = {"crates.io", "static.crates.io"}
RESERVE = ROOT / "projects/uir_base/results/116_electronics_confirmatory_2026_10_23/run_20261023T093555Z/source_registry/reserve_manifest.json"
EXCLUDED_PUBLISHERS = {"rust-lang", "us-treasury"}
OUT = TASK / "data/sources/cargo"
_last = [0.0]


def get(url, limit):
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in HOSTS:
        raise ValueError("UNAPPROVED_HOST")
    pause = 1.05 - (time.monotonic() - _last[0])
    if pause > 0:
        time.sleep(pause)
    _last[0] = time.monotonic()
    with urlopen(Request(url, headers=HEADERS), timeout=30) as response:
        if urlsplit(response.url).hostname not in HOSTS:
            raise ValueError("UNAPPROVED_REDIRECT")
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("SIZE_LIMIT")
    return data


def cargo_toml(archive, name, version):
    """Extract only <name>-<version>/Cargo.toml from a bounded .crate tarball."""
    with tarfile.open(fileobj=BytesIO(gzip.decompress(archive)), mode="r:") as tar:
        member = tar.getmember(f"{name}-{version}/Cargo.toml")
        if not member.isfile() or member.size > 512 * 1024:
            raise ValueError("MANIFEST_MEMBER")
        return tar.extractfile(member).read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--first-page", type=int, default=6)
    parser.add_argument("--last-page", type=int, default=15)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    reserve = json.loads(RESERVE.read_text())["records"]
    excluded = {r["parent_family"].split(":", 1)[1].lower() for r in reserve} | EXCLUDED_PUBLISHERS
    plan = {"created_at_utc": utc(), "frame_rule": "crates.io downloads-ranked pages %d-%d (per_page 100); first eligible package per GitHub owner" % (args.first_page, args.last_page),
            "excluded_owner_count": len(excluded), "excluded_reason": "historical 142-source reserve owners and pilot publishers",
            "max_requests_per_second": 1, "package_code_executed": False, "model_exposure_before_freeze": 0}
    write_json(OUT / "ACQUISITION_PLAN_125.json", plan)
    records, failures, owners = [], [], set()
    for page in range(args.first_page, args.last_page + 1):
        raw = get(f"https://crates.io/api/v1/crates?page={page}&per_page=100&sort=downloads", 2 * 1024 * 1024)
        (OUT / f"catalog_page_{page}.json").write_bytes(raw)
        for rank_in_page, item in enumerate(json.loads(raw)["crates"]):
            match = re.match(r"https?://github\.com/([^/]+)/", item.get("repository") or "", re.I)
            if not match:
                continue
            owner = match[1].lower()
            if owner in excluded or owner in owners:
                continue
            name, version = item["id"], item.get("max_stable_version") or item.get("max_version")
            if not re.fullmatch(r"[A-Za-z0-9_-]+", name) or not version or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
                continue
            try:
                archive = get(f"https://static.crates.io/crates/{name}/{name}-{version}.crate", 30 * 1024 * 1024)
                manifest = cargo_toml(archive, name, version)
                package = tomllib.loads(manifest.decode("utf-8"))["package"]
                if package.get("name") != name or package.get("version") != version or not isinstance(package.get("license"), str):
                    raise ValueError("MANIFEST_IDENTITY_OR_LICENSE")
            except Exception as exc:  # retain the failure; the owner stays eligible for a later package
                failures.append({"owner": owner, "name": name, "version": version, "error": type(exc).__name__ + ":" + str(exc)[:120]})
                continue
            owners.add(owner)
            directory = OUT / "manifests" / f"{owner}__{name}"
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "Cargo.toml").write_bytes(manifest)
            records.append({"rank": (page - 1) * 100 + rank_in_page + 1, "owner": owner, "name": name, "version": version,
                            "license": package["license"], "repository": item.get("repository"),
                            "crate_sha256": hashlib.sha256(archive).hexdigest(), "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
                            "manifest_ref": str((directory / "Cargo.toml").relative_to(ROOT)), "retrieved_at_utc": utc()})
        print(json.dumps({"page": page, "frame_so_far": len(records), "failures": len(failures)}), flush=True)
    write_json(OUT / "FRAME_CARGO_125.json", {"plan": plan, "records": records, "failures": failures})


if __name__ == "__main__":
    main()
