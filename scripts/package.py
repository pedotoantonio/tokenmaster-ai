#!/usr/bin/env python3
"""Packaging and integrity.

    package.py checksums   write marketplace/checksums.json (SHA-256 of every shipped file)
    package.py verify      compare the tree with marketplace/checksums.json
    package.py build       checksums + dist/tokenmaster-ai-<version>.zip (+ .sha256)
"""
import hashlib
import json
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXCLUDE_DIRS = {".git", "__pycache__", "dist", ".pytest_cache", ".idea", ".vscode", "node_modules"}
EXCLUDE_FILES = {"checksums.json", "REPORT.it.md"}
EXCLUDE_PREFIX = ("benchmarks/results/",)
CHECKSUMS = os.path.join("marketplace", "checksums.json")


def shipped_files(root: str = ROOT) -> list:
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS)
        for fn in sorted(filenames):
            rel = os.path.relpath(os.path.join(dirpath, fn), root).replace("\\", "/")
            if fn in EXCLUDE_FILES or fn.endswith((".pyc", ".tmp", ".log")) or rel.startswith(EXCLUDE_PREFIX):
                continue
            out.append(rel)
    return out


def _digest(path: str) -> str:
    """SHA-256 with line endings normalised for text files, so a checkout with
    CRLF conversion still verifies."""
    with open(path, "rb") as fh:
        data = fh.read()
    if b"\0" not in data[:8192]:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def checksums(root: str = ROOT) -> dict:
    return {rel: _digest(os.path.join(root, rel)) for rel in shipped_files(root)}


def write_checksums(root: str = ROOT) -> int:
    sys.path.insert(0, root)
    from core import __version__
    data = {"version": __version__, "algorithm": "sha256 (text files with LF line endings)", "files": checksums(root)}
    path = os.path.join(root, CHECKSUMS)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
        fh.write("\n")
    return len(data["files"])


def verify(root: str = ROOT) -> list:
    """List of problems; empty when the tree matches the recorded checksums."""
    path = os.path.join(root, CHECKSUMS)
    try:
        with open(path, encoding="utf-8") as fh:
            recorded = json.load(fh)["files"]
    except (OSError, ValueError, KeyError):
        return ["marketplace/checksums.json is missing or unreadable"]
    actual = checksums(root)
    problems = ["modified: %s" % f for f in sorted(recorded) if f in actual and actual[f] != recorded[f]]
    problems += ["missing: %s" % f for f in sorted(recorded) if f not in actual]
    problems += ["not in manifest: %s" % f for f in sorted(actual) if f not in recorded]
    return problems


def build(root: str = ROOT) -> str:
    sys.path.insert(0, root)
    from core import __version__
    n = write_checksums(root)
    dist = os.path.join(root, "dist")
    os.makedirs(dist, exist_ok=True)
    name = "tokenmaster-ai-%s.zip" % __version__
    target = os.path.join(dist, name)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in shipped_files(root) + [CHECKSUMS.replace("\\", "/")]:
            info = zipfile.ZipInfo("tokenmaster-ai/" + rel, date_time=(2026, 1, 1, 0, 0, 0))    # reproducible archive
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if rel.startswith(("bin/", "scripts/")) or rel.endswith(".sh") else 0o644) << 16
            with open(os.path.join(root, rel), "rb") as fh:
                z.writestr(info, fh.read())
    with open(target, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    with open(target + ".sha256", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("%s  %s\n" % (digest, name))
    print("packaged %d files -> %s\nsha256 %s" % (n, target, digest))
    return target


def main(argv) -> int:
    cmd = argv[0] if argv else "verify"
    if cmd == "checksums":
        print("wrote %s (%d files)" % (CHECKSUMS, write_checksums()))
        return 0
    if cmd == "build":
        build()
        return 0
    if cmd == "verify":
        problems = verify()
        print("\n".join(problems) if problems else "OK: all files match marketplace/checksums.json")
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
