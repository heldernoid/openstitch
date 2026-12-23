#!/usr/bin/env python3
"""Looks for known vulnerabilities and malware in everything we install, with OSV-Scanner.

    python3 scripts/scan.py                  both lockfiles
    python3 scripts/scan.py image <name>...  what's inside Docker images

Fails on malware, and on anything critical or high. The rest is shown. In an image, only what has a fix
fails: a base system always has some that nobody has fixed yet. To accept one for a while, put it in
osv-scanner.toml with a reason and an ignoreUntil of 90 days at most.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LOCKFILES = ("backend/uv.lock", "frontend/pnpm-lock.yaml")

# Take a new one when it has been out for a week, with the sums from osv-scanner_SHA256SUMS in its release.
VERSION = "2.7.1"
SUMS = {
    "darwin_amd64": "b8420d5485ba792626315f1bf9a5a2046e971d38eea75bf9090c38852dbc3b1b",
    "darwin_arm64": "b22c02877a811c8f78956e8643efa554932b7378f590d13f8e97d4e9448a29f3",
    "linux_amd64": "fb7dab19a8bd9bbe5c3189f09d4b7ee1820c9553a23bac202648a56efd2f6ee8",
    "linux_arm64": "983d22fbad9724514e3fcc6acc83b5fa64c5ffa6b0d9f510028f22c1b223ff81",
}
HIGH = 7.0


def scanner() -> Path:
    chip = {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(platform.machine(), platform.machine())
    kind = f"{platform.system().lower()}_{chip}"
    if kind not in SUMS:
        sys.exit(f"There's no OSV-Scanner here for {kind}")
    path = Path.home() / ".cache" / "openstitch" / f"osv-scanner-{VERSION}"
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != SUMS[kind]:
        url = f"https://github.com/google/osv-scanner/releases/download/v{VERSION}/osv-scanner_{kind}"
        with urllib.request.urlopen(url, timeout=120) as answer:
            data = answer.read()
        if hashlib.sha256(data).hexdigest() != SUMS[kind]:
            sys.exit("The OSV-Scanner that was downloaded isn't the one we expect. Nothing was run")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o755)
    return path


def fixed_in(package: dict[str, Any], ids: list[str]) -> list[str]:
    """Versions that fix it, for this package on this system. Alpine 3.24 and 3.25 have their own."""
    name, system = package["package"]["name"].lower(), package["package"]["ecosystem"]
    return list(
        dict.fromkeys(
            event["fixed"]
            for v in package["vulnerabilities"]
            if v["id"] in ids
            for a in v.get("affected", [])
            if a.get("package", {}).get("name", "").lower() == name and a["package"]["ecosystem"] == system
            for r in a.get("ranges", [])
            if r["type"] != "GIT"
            for event in r["events"]
            if "fixed" in event
        )
    )


def scan(name: str, how: list[str], image: bool) -> tuple[list[str], list[str]]:
    """What must be dealt with, and what is only shown."""
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "found.json"
        ran = subprocess.run(
            [str(scanner()), "scan", *how, "--config", str(ROOT / "osv-scanner.toml")]
            + ["--all-packages", "--format", "json", "--output-file", str(out)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        # 1 means that it found something. Anything else means that it didn't look.
        if ran.returncode not in (0, 1) or not out.exists():
            sys.exit(f"{name} couldn't be scanned:\n{ran.stderr[-2000:]}")
        packages = [p for r in json.loads(out.read_text())["results"] or [] for p in r["packages"]]
    if not packages:
        sys.exit(f"No packages were found in {name}, so nothing was checked")

    fail: dict[str, float] = {}
    show: dict[str, float] = {}
    for p in packages:
        for group in p.get("groups", []):
            ids = group["ids"]
            score = float(group.get("max_severity") or 0)
            fix = fixed_in(p, ids)
            line = (
                f"{p['package']['name']} {p['package']['version']}: {ids[0]}, "
                f"{f'severity {score}' if score else 'no severity given'}, "
                f"{f'fixed in {fix[-1]}' if fix else 'no fix yet'}"
            )
            if any(i.startswith("MAL-") for i in ids):
                fail[f"MALWARE {line}"] = 11
            elif (score >= HIGH and (fix or not image)) or (not score and not image):
                fail[line] = score
            else:
                show[line] = score
    print(f"\n{name}: {len(packages)} packages, {len(fail)} to deal with, {len(show)} to know about")
    return sorted(fail, key=lambda x: -fail[x]), sorted(show, key=lambda x: -show[x])


def main() -> int:
    if sys.argv[1:2] == ["image"]:
        jobs = [(name, ["image", name if ":" in name else f"{name}:latest"], True) for name in sys.argv[2:]]
    else:
        jobs = [(name, ["source", "-L", name], False) for name in LOCKFILES]
    if not jobs:
        sys.exit(__doc__)
    summary = []
    failed = False
    for name, how, image in jobs:
        fail, show = scan(name, how, image)
        failed = failed or bool(fail)
        for line in fail:
            print(f"  FAIL  {line}")
        for line in show[:15]:
            print(f"        {line}")
        if len(show) > 15:
            print(f"        and {len(show) - 15} more")
        summary += [f"### {name}", f"{len(fail)} to deal with, {len(show)} to know about", ""]
        summary += [f"- **{line}**" for line in fail] + [f"- {line}" for line in show[:50]] + [""]
    if page := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(page, "a") as f:
            f.write("\n".join(summary) + "\n")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
