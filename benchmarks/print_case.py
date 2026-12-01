#!/usr/bin/env python3
"""Print one corpus case to stdout (used by the live benchmark as a stand-in
for a noisy command):  print_case.py <case function name>"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402

if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = getattr(corpus, name, None)
    if not callable(fn) or fn not in corpus.CASES:
        sys.exit("unknown case; choose one of: " + ", ".join(c.__name__ for c in corpus.CASES))
    # bytes, so the result does not depend on the console code page (cp1252 on Windows)
    sys.stdout.buffer.write((fn()["text"] + "\n").encode("utf-8"))
