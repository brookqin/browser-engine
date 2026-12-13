#!/usr/bin/env python3
"""Install a pinned, signed upstream engine into a caller-owned directory."""
import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://anoma.ly/release/opencode-rune/files/"


def native_target():
    key = (platform.system(), platform.machine().lower())
    if key == ("Darwin", "arm64"):
        return "macos-arm64"
    if key[0] == "Windows" and key[1] in {"amd64", "x86_64"}:
        return "windows-x64"
    raise ValueError(f"Unsupported native target: {key}")


def url_for(asset):
    sha, name = asset["sha256"], asset["filename"]
    if not re.fullmatch(r"[a-f0-9]{64}", sha) or not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        raise ValueError("Invalid locked asset")
    return f"{BASE}{sha}/{urllib.parse.quote(name)}"


def download(asset, dest):
    digest = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(url_for(asset), timeout=60) as response, dest.open("xb") as out:
        if urllib.parse.urlsplit(response.geturl()).scheme != "https":
            raise ValueError("Unexpected insecure download URL")
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > asset["size"]:
                raise ValueError("Download exceeds locked size")
            digest.update(chunk)
            out.write(chunk)
    if total != asset["size"] or digest.hexdigest() != asset["sha256"]:
        raise ValueError("Downloaded bytes do not match locked size/SHA-256")


def run(*argv):
    return subprocess.run(argv, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace").stdout


def verify_mac(app, team):
    frameworks = app / "Contents" / "Frameworks"
    cef = frameworks / "Chromium Embedded Framework.framework"
    engine = app / "Contents" / "MacOS" / "opencode-browser-engine"
    for path in [app, cef]:
        run("codesign", "--verify", "--deep", "--strict", str(path))
        sig = run("codesign", "-dv", "--verbose=4", str(path))
        if f"TeamIdentifier={team}" not in sig.splitlines():
            raise ValueError(f"Unexpected Apple signing team for {path.name}")
    if run("lipo", "-archs", str(engine)).strip() != "arm64":
        raise ValueError("Unexpected macOS executable architecture")
    return engine


def verify_windows(app):
    # Pass the path as data, not as interpolated PowerShell source.
    script = r"""
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1')
$dir = $env:BROWSER_ENGINE_VERIFY_DIR
$leaves = @()
foreach ($name in @('opencode-browser-engine.exe','chrome_elf.dll','opencode-browser-engine.dll','libcef.dll')) {
  $p = Join-Path $dir $name
  $s = Get-AuthenticodeSignature -FilePath $p
  if ($s.Status -ne 'Valid' -or -not $s.SignerCertificate) {
    throw ("Invalid Authenticode status on " + $name + ": " + $s.Status)
  }
  if ($name -ne 'libcef.dll') { $leaves += $s.SignerCertificate.Thumbprint }
}
if (@($leaves | Select-Object -Unique).Count -ne 1) { throw 'CEF launcher/DLL signing identities differ' }
$f = [IO.File]::OpenRead((Join-Path $dir 'opencode-browser-engine.exe'))
try {
  $r = [IO.BinaryReader]::new($f)
  $f.Position = 0x3c
  $f.Position = $r.ReadUInt32()
  if ($r.ReadUInt32() -ne 0x4550 -or $r.ReadUInt16() -ne 0x8664) { throw 'Expected a Windows x64 PE' }
} finally { $f.Dispose() }
"""
    # A PowerShell 7 parent can pass its module directories to Windows PowerShell 5.1.
    # Let the Windows PowerShell process set its own built-in module search path.
    env = {key: value for key, value in os.environ.items() if key.casefold() != "psmodulepath"}
    env["BROWSER_ENGINE_VERIFY_DIR"] = str(app)
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   env=env, check=True)
    return app / "opencode-browser-engine.exe"


def install(lock, dest):
    target = native_target()
    asset = lock["targets"][target]
    dest = dest.absolute()
    if dest.exists() or dest.is_symlink():
        raise ValueError(f"Destination already exists: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".browser-engine-", dir=dest.parent) as tmp:
        tmp = Path(tmp)
        archive = tmp / asset["filename"]
        download(asset, archive)
        stage = tmp / "expanded"
        stage.mkdir()
        if target == "macos-arm64":
            run("ditto", "-x", "-k", str(archive), str(stage))
            app = stage / "OpenCode Browser Engine.app"
            engine = verify_mac(app, asset["publisher_team"])
        else:
            run("tar.exe", "-xf", str(archive), "-C", str(stage))
            app = stage / "OpenCode Browser Engine"
            engine = verify_windows(app)
        relative = engine.relative_to(stage)
        if dest.exists() or dest.is_symlink():
            raise ValueError(f"Destination already exists: {dest}")
        stage.rename(dest)
    return dest / relative


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path, help="New directory; existing installs are not overwritten")
    args = p.parse_args()
    lock = json.loads((ROOT / "engine.lock.json").read_text(encoding="utf-8"))
    try:
        print(install(lock, args.destination))
    except subprocess.CalledProcessError as exc:
        p.exit(1, f"Verification or extraction failed: {exc.output or exc}\n")
    except (OSError, ValueError) as exc:
        p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
