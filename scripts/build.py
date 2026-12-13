#!/usr/bin/env python3
"""Build development packages using the exact upstream scripts and source tree."""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path

from engine import ROOT, native_target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True, help="New directory for upstream source")
    parser.add_argument("--output", type=Path, required=True, help="New directory for build output")
    args = parser.parse_args()
    src, out = args.checkout.resolve(), args.output.resolve()
    if src.exists() or out.exists() or src in out.parents or out in src.parents:
        parser.error("Use two separate, new directories")
    lock = json.loads((ROOT / "engine.lock.json").read_text(encoding="utf-8"))
    rev = lock["source_commit"]
    if lock["upstream"] != "https://github.com/anomalyco/opencode-rune" or not re.fullmatch(r"[a-f0-9]{40}", rev):
        parser.error("Invalid upstream pin")

    def git(*args):
        return subprocess.check_output(["git", "-C", str(src), *args], text=True).strip()

    native = native_target()
    src.mkdir(parents=True)
    git("init")
    git("remote", "add", "origin", lock["upstream"] + ".git")
    git("sparse-checkout", "init", "--cone")
    git("sparse-checkout", "set", "apps/browser-engine", "crates/browser-policy",
        "crates/browser-pane", "crates/opencode-i18n")
    git("fetch", "--depth=1", "--filter=blob:none", "origin", rev)
    git("checkout", "--detach", "FETCH_HEAD")
    if git("rev-parse", "HEAD") != rev:
        raise RuntimeError("Unexpected upstream HEAD")
    engine = src / "apps" / "browser-engine"
    out.mkdir(parents=True)
    env = dict(os.environ, CARGO_TARGET_DIR=str(src.parent / "target"))
    # Do not allow a caller's CEF download override to change where CI fetches input.
    env.pop("CEF_DIST_BASE_URL", None)
    if native == "macos-arm64":
        cmd = ["bash", str(engine / "scripts/package-release.sh"), "--arch", "arm64", "--component",
               "wrapper", "--assemble-only", str(out / "macos-arm64-wrapper-unsigned.zip")]
    else:
        cmd = ["pwsh", "-NoProfile", "-File", str(engine / "scripts/package-windows.ps1"),
               "-Arch", "x64", "-Component", "Wrapper", "-Out", str(out)]
    subprocess.run(cmd, cwd=src, check=True, env=env)
    print(f"Built an unsigned development wrapper from upstream {rev}: {out}")


if __name__ == "__main__":
    main()
