#!/usr/bin/env python3
"""Hook entry point: `hook.py <EventName>` with the hook JSON on stdin.

Contract: always exit 0. On any problem TokenMaster stays out of the way and
Claude Code behaves exactly as if the plugin were not installed.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def main() -> int:
    if os.environ.get("TOKENMASTER_DISABLE") == "1" or len(sys.argv) < 2:
        return 0
    try:
        raw = sys.stdin.buffer.read()
        payload = json.loads(raw.decode("utf-8", "replace")) if raw.strip() else {}
        if not isinstance(payload, dict):
            return 0
        from core import engine
        result = engine.handle(sys.argv[1], payload)
        if result is None:
            return 0
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        sys.stdout.buffer.write(text.encode("utf-8", "replace"))
        sys.stdout.buffer.flush()
    except Exception as exc:  # never break a tool call
        try:
            from core import log
            log.write("error", "hook %s crashed: %r" % (sys.argv[1:2], exc))
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
