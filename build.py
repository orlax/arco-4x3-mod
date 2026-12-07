#!/usr/bin/env python3
"""
Arco 4:3 & Handheld (AYANEO Pocket DMG) Mod Builder

Patches your own legally purchased copy of Arco (Arco.love, Arco.app, or Windows Arco.exe)
using patches/arco-4x3.patch and mod/src/mod_4x3.lua.

Targets:
  --target love   -> dist/Arco-4x3.love  (macOS / Linux / PortMaster)
  --target exe    -> dist/Arco-4x3.exe   (Windows / Steam Deck / GameHub)
  --target apk    -> dist/Arco-4x3.apk   (Native ARM64 Android APK, requires Java)
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
PATCH_FILE = REPO_DIR / "patches" / "arco-4x3.patch"
MOD_DIR = REPO_DIR / "mod"
DIST_DIR = REPO_DIR / "dist"
TOOLS_DIR = REPO_DIR / "apk_tools"

LOVE_ANDROID_URL = "https://github.com/love2d/love/releases/download/11.4/love-11.4-android.apk"
LOVE_WIN64_URL = "https://github.com/love2d/love/releases/download/11.4/love-11.4-win64.zip"
UBER_SIGNER_URL = "https://github.com/patrickfav/uber-apk-signer/releases/download/v1.3.0/uber-apk-signer-1.3.0.jar"
APKTOOL_LATEST_API = "https://api.github.com/repos/iBotPeaches/Apktool/releases/latest"


# ---------------------------------------------------------------------------
# Pure-Python unified diff parser & applier (no external `patch`/`git` needed)
# ---------------------------------------------------------------------------

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_unified_diff(patch_text: str) -> dict[str, list[dict]]:
    """Return {rel_path: [hunk, ...]} from a unified diff."""
    patches: dict[str, list[dict]] = {}
    lines = patch_text.splitlines(keepends=True)
    i = 0
    current_file = None

    while i < len(lines):
        line = lines[i]
        if line.startswith("--- "):
            if i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
                raw_to = lines[i + 1][4:].strip().split("\t")[0]
                if raw_to.startswith("b/"):
                    raw_to = raw_to[2:]
                current_file = raw_to
                patches.setdefault(current_file, [])
                i += 2
                continue
        elif line.startswith("@@ ") and current_file is not None:
            m = HUNK_RE.match(line)
            if not m:
                raise RuntimeError(f"Malformed hunk header in patch: {line!r}")
            old_start = int(m.group(1))
            old_count = int(m.group(2)) if m.group(2) is not None else 1
            new_start = int(m.group(3))
            new_count = int(m.group(4)) if m.group(4) is not None else 1
            hunk_lines = []
            i += 1
            while i < len(lines) and not lines[i].startswith(("--- ", "+++ ", "@@ ")):
                if lines[i].startswith("\\ No newline"):
                    i += 1
                    continue
                hunk_lines.append(lines[i])
                i += 1
            patches[current_file].append(
                {
                    "old_start": old_start,
                    "old_count": old_count,
                    "new_start": new_start,
                    "new_count": new_count,
                    "lines": hunk_lines,
                }
            )
            continue
        i += 1

    return patches


def _norm(line: str) -> str:
    return line.rstrip("\r\n")


def apply_hunks(rel_path: str, orig_text: str, hunks: list[dict]) -> str:
    """Apply unified diff hunks to orig_text with small line-offset tolerance."""
    lines = orig_text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"

    offset = 0
    for idx, hunk in enumerate(hunks, 1):
        expected_old = [l[1:] for l in hunk["lines"] if l.startswith((" ", "-"))]
        replacement = [l[1:] for l in hunk["lines"] if l.startswith((" ", "+"))]

        target_pos = max(0, hunk["old_start"] - 1 + offset)
        found_pos = None

        # Search exact position first, then +/- 30 lines for minor version tolerance
        search_deltas = [0] + [d for r in range(1, 31) for d in (r, -r)]
        for delta in search_deltas:
            pos = target_pos + delta
            if pos < 0 or pos + len(expected_old) > len(lines):
                continue
            if all(
                _norm(lines[pos + k]) == _norm(expected_old[k])
                for k in range(len(expected_old))
            ):
                found_pos = pos
                break

        if found_pos is None:
            raise RuntimeError(
                f"Failed to apply hunk #{idx} to {rel_path} (near line {hunk['old_start']}).\n"
                "Your copy of Arco may be a different game version than this patch targets."
            )

        lines[found_pos : found_pos + len(expected_old)] = replacement
        offset += len(replacement) - len(expected_old)

    return "".join(lines)


# ---------------------------------------------------------------------------
# Archive helpers
# ---------------------------------------------------------------------------

def resolve_input_archive(input_path: Path) -> Path:
    """Accept Arco.app (macOS), Arco.love, or fused Windows Arco.exe."""
    p = input_path.expanduser().resolve()
    if p.is_dir() and p.suffix == ".app":
        candidate = p / "Contents" / "Resources" / "Arco.love"
        if candidate.is_file():
            return candidate
    if not p.is_file():
        raise FileNotFoundError(f"Input file not found: {p}")
    return p


def build_love_archive(input_archive: Path, out_love: Path) -> None:
    print(f"[1/2] Reading vanilla Lua files from {input_archive.name} and applying patches...")
    patches = parse_unified_diff(PATCH_FILE.read_text(encoding="utf-8"))
    patched_contents: dict[str, bytes] = {}

    with zipfile.ZipFile(input_archive, "r") as zf:
        existing_names = set(zf.namelist())
        for rel_path, hunks in patches.items():
            if rel_path not in existing_names:
                raise RuntimeError(f"Expected file missing in {input_archive.name}: {rel_path}")
            orig_text = zf.read(rel_path).decode("utf-8")
            new_text = apply_hunks(rel_path, orig_text, hunks)
            patched_contents[rel_path] = new_text.encode("utf-8")

    # Add original mod files from mod/ (e.g. src/mod_4x3.lua)
    for mod_file in MOD_DIR.rglob("*"):
        if mod_file.is_file():
            rel = mod_file.relative_to(MOD_DIR).as_posix()
            patched_contents[rel] = mod_file.read_bytes()

    print(f"      Patched {len(patches)} vanilla files + added {len(patched_contents) - len(patches)} mod file(s).")

    out_love.parent.mkdir(parents=True, exist_ok=True)

    # Fast path: if input is a pure .love (not fused .exe) and `zip` CLI exists, copy & update in-place
    zip_bin = shutil.which("zip")
    if input_archive.suffix.lower() == ".love" and zip_bin:
        print(f"[2/2] Writing {out_love} (fast zip update)...")
        shutil.copy2(input_archive, out_love)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            for rel, data in patched_contents.items():
                dest = tmp_path / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            subprocess.run([zip_bin, "-q", "-r", str(out_love), "."], cwd=tmp_path, check=True)
    else:
        print(f"[2/2] Writing {out_love} (streaming ZIP copy; ~10-20s for 650 MB)...")
        with zipfile.ZipFile(input_archive, "r") as src, zipfile.ZipFile(
            out_love, "w", allowZip64=True
        ) as dst:
            for item in src.infolist():
                if item.filename in patched_contents:
                    continue
                # Preserve original compression per entry to avoid unnecessary re-compression
                data = src.read(item.filename)
                dst.writestr(item, data, compress_type=item.compress_type)
            for rel, data in patched_contents.items():
                dst.writestr(rel, data, compress_type=zipfile.ZIP_DEFLATED)

    print(f"Built: {out_love} ({out_love.stat().st_size / (1024 * 1024):.1f} MB)")


def download_file(url: str, dest: Path) -> None:
    if dest.is_file():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {dest.name}...")
    req = urllib.request.Request(url, headers={"User-Agent": "arco-4x3-mod-builder"})
    with urllib.request.urlopen(req) as resp, open(dest, "wb") as f:
        shutil.copyfileobj(resp, f)


def find_exe_zip_offset(exe_path: Path) -> int:
    data = exe_path.read_bytes()
    with zipfile.ZipFile(exe_path, "r") as zf:
        first_info = min(zf.infolist(), key=lambda info: info.header_offset)
        fname = first_info.filename.encode("utf-8")
        pos = 0
        while True:
            idx = data.find(b"PK\x03\x04", pos)
            if idx == -1:
                raise RuntimeError("Could not locate embedded .love ZIP inside input .exe")
            if data[idx + 30 : idx + 30 + len(fname)] == fname:
                return idx - first_info.header_offset
            pos = idx + 4


def build_windows_exe(input_archive: Path, love_archive: Path, out_exe: Path) -> None:
    out_exe.parent.mkdir(parents=True, exist_ok=True)
    if input_archive.suffix.lower() == ".exe":
        print(f"Extracting Windows love.exe stub from {input_archive.name}...")
        offset = find_exe_zip_offset(input_archive)
        stub = input_archive.read_bytes()[:offset]
    else:
        win_zip = TOOLS_DIR / "love-11.4-win64.zip"
        download_file(LOVE_WIN64_URL, win_zip)
        with zipfile.ZipFile(win_zip, "r") as zf:
            love_exe_entry = [n for n in zf.namelist() if n.endswith("/love.exe")][0]
            stub = zf.read(love_exe_entry)

    print(f"Fusing {out_exe.name}...")
    with open(out_exe, "wb") as f_out, open(love_archive, "rb") as f_love:
        f_out.write(stub)
        shutil.copyfileobj(f_love, f_out, length=1024 * 1024)

    with zipfile.ZipFile(out_exe, "r") as zf:
        assert "src/mod_4x3.lua" in zf.namelist()
    print(f"Built: {out_exe} ({out_exe.stat().st_size / (1024 * 1024):.1f} MB)")


def ensure_apk_tools() -> tuple[Path, Path, Path]:
    if not shutil.which("java"):
        raise RuntimeError("Java is required to build the Android APK. Please install OpenJDK / Java.")

    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    love_apk = TOOLS_DIR / "love-11.4-android.apk"
    apktool_jar = TOOLS_DIR / "apktool.jar"
    signer_jar = TOOLS_DIR / "uber-apk-signer.jar"

    download_file(LOVE_ANDROID_URL, love_apk)
    download_file(UBER_SIGNER_URL, signer_jar)

    if not apktool_jar.is_file():
        req = urllib.request.Request(APKTOOL_LATEST_API, headers={"User-Agent": "arco-4x3-mod-builder"})
        with urllib.request.urlopen(req) as resp:
            assets = json.load(resp)["assets"]
        jar_url = [a["browser_download_url"] for a in assets if a["name"].endswith(".jar")][0]
        download_file(jar_url, apktool_jar)

    return love_apk, apktool_jar, signer_jar


def build_android_apk(love_archive: Path, out_apk: Path) -> None:
    love_apk, apktool_jar, signer_jar = ensure_apk_tools()
    build_dir = TOOLS_DIR / "build_apk"
    unsigned_apk = DIST_DIR / "Arco-4x3-unsigned.apk"
    signed_dir = DIST_DIR / "apk_signed"

    print("[APK 1/5] Unpacking base LÖVE 11.4 Android APK...")
    if build_dir.exists():
        shutil.rmtree(build_dir)
    subprocess.run(
        ["java", "-jar", str(apktool_jar), "d", "-f", str(love_apk), "-o", str(build_dir)],
        check=True,
    )

    print("[APK 2/5] Embedding Arco-4x3.love into assets/game.love...")
    assets_dir = build_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(love_archive, assets_dir / "game.love")

    print("[APK 3/5] Patching AndroidManifest.xml, bools.xml, apktool.yml, and app icon...")
    # Copy Arco's icon.png to all drawable densities (cross-platform, no external image tool needed)
    with zipfile.ZipFile(love_archive, "r") as zf:
        if "assets/icon.png" in zf.namelist():
            icon_bytes = zf.read("assets/icon.png")
            for icon_target in (build_dir / "res").glob("drawable*/love.png"):
                icon_target.write_bytes(icon_bytes)

    # Patch AndroidManifest.xml
    manifest_path = build_dir / "AndroidManifest.xml"
    NS = "http://schemas.android.com/apk/res/android"
    ET.register_namespace("android", NS)
    tree = ET.parse(manifest_path)
    root = tree.getroot()
    root.set("package", "game.arco.arco4x3")

    if not any(
        el.get(f"{{{NS}}}name") == "android.permission.MANAGE_EXTERNAL_STORAGE"
        for el in root.findall("uses-permission")
    ):
        perm = ET.Element("uses-permission")
        perm.set(f"{{{NS}}}name", "android.permission.MANAGE_EXTERNAL_STORAGE")
        root.insert(0, perm)

    app = root.find("application")
    app.set(f"{{{NS}}}label", "Arco")

    for prov in app.findall("provider"):
        auth = prov.get(f"{{{NS}}}authorities", "")
        if "org.love2d.android" in auth:
            prov.set(f"{{{NS}}}authorities", auth.replace("org.love2d.android", "game.arco.arco4x3"))

    for act in list(app.findall("activity")):
        name = act.get(f"{{{NS}}}name", "")
        if name == "org.love2d.android.DownloadActivity":
            app.remove(act)
        elif name == "org.love2d.android.GameActivity":
            act.set(f"{{{NS}}}label", "Arco")
            act.set(f"{{{NS}}}screenOrientation", "landscape")
            for flt in list(act.findall("intent-filter")):
                actions = [a.get(f"{{{NS}}}name", "") for a in flt.findall("action")]
                if "android.intent.action.VIEW" in actions:
                    act.remove(flt)

    for svc in list(app.findall("service")):
        if svc.get(f"{{{NS}}}name", "") == "org.love2d.android.DownloadService":
            app.remove(svc)

    tree.write(manifest_path, encoding="utf-8", xml_declaration=True)

    # Enable embedded game.love loading
    bools_path = build_dir / "res" / "values" / "bools.xml"
    bools_txt = bools_path.read_text(encoding="utf-8")
    if '<bool name="embed">false</bool>' not in bools_txt:
        raise RuntimeError("Could not find embed boolean in res/values/bools.xml")
    bools_path.write_text(
        bools_txt.replace('<bool name="embed">false</bool>', '<bool name="embed">true</bool>'),
        encoding="utf-8",
    )

    # Store game.love uncompressed for fast build & instant Android boot
    yml_path = build_dir / "apktool.yml"
    yml_txt = yml_path.read_text(encoding="utf-8")
    if "- love" not in yml_txt:
        yml_path.write_text(yml_txt.rstrip() + "\n- love\n", encoding="utf-8")

    print("[APK 4/5] Repacking APK with apktool...")
    if unsigned_apk.exists():
        unsigned_apk.unlink()
    subprocess.run(
        ["java", "-jar", str(apktool_jar), "b", str(build_dir), "-o", str(unsigned_apk)],
        check=True,
    )

    print("[APK 5/5] Zipaligning & signing APK with uber-apk-signer...")
    if signed_dir.exists():
        shutil.rmtree(signed_dir)
    signed_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["java", "-jar", str(signer_jar), "--apks", str(unsigned_apk), "--out", str(signed_dir)],
        check=True,
    )

    signed_candidates = list(signed_dir.glob("*Signed.apk"))
    if not signed_candidates:
        raise RuntimeError(f"Signed APK not found in {signed_dir}")

    out_apk.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(signed_candidates[0]), str(out_apk))
    unsigned_apk.unlink(missing_ok=True)
    shutil.rmtree(signed_dir, ignore_errors=True)

    print(f"Built & signed APK: {out_apk} ({out_apk.stat().st_size / (1024 * 1024):.1f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build Arco 4:3 / AYANEO Pocket DMG mod from your own purchased copy of Arco."
    )
    parser.add_argument(
        "--input",
        "-i",
        required=True,
        help="Path to your purchased Arco.love, Arco.app (macOS), or Arco.exe (Windows).",
    )
    parser.add_argument(
        "--target",
        "-t",
        choices=["love", "exe", "apk", "all"],
        default="apk",
        help="Output target: love, exe, apk (default), or all.",
    )
    parser.add_argument(
        "--output",
        "-o",
        help="Optional custom output path (ignored when --target all).",
    )
    args = parser.parse_args()

    input_archive = resolve_input_archive(Path(args.input))
    love_out = (
        Path(args.output).expanduser().resolve()
        if args.output and args.target == "love"
        else DIST_DIR / "Arco-4x3.love"
    )
    build_love_archive(input_archive, love_out)

    if args.target in ("exe", "all"):
        exe_out = (
            Path(args.output).expanduser().resolve()
            if args.output and args.target == "exe"
            else DIST_DIR / "Arco-4x3.exe"
        )
        build_windows_exe(input_archive, love_out, exe_out)

    if args.target in ("apk", "all"):
        apk_out = (
            Path(args.output).expanduser().resolve()
            if args.output and args.target == "apk"
            else DIST_DIR / "Arco-4x3.apk"
        )
        build_android_apk(love_out, apk_out)


if __name__ == "__main__":
    main()
