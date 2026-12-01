# Module development

A module is a folder `modules/<id>/` with a manifest `module.json` and an implementation `module.py`. The registry discovers it automatically; modules are imported lazily and only for the events and tools they declare.

## 1. Create the folder and the manifest

`modules/my-module/module.json`:

```json
{
  "id": "my-module",
  "number": 15,
  "name": "My Module",
  "version": "1.0.0",
  "priority": 35,
  "events": ["PostToolUse"],
  "tools": {"PostToolUse": ["Bash"]},
  "description": "One line shown by `tm modules`."
}
```

| Field | Meaning |
|---|---|
| `id` | module identifier; defaults to the folder name |
| `number` | display order in `tm modules` |
| `priority` | dispatch order, lowest first; defaults to 50 |
| `events` | hook events the module subscribes to; defaults to none |
| `tools` | optional map event -> tool names; the module is not imported for other tools |
| `name`, `version`, `description` | shown in listings |

A new event or tool must also be covered by the matchers in `hooks/hooks.json`, otherwise Claude Code never calls the hook for it.

## 2. Write the handlers

Handler names come from `engine.HANDLERS`:

| Event | Function in `module.py` |
|---|---|
| SessionStart | `on_session_start(ctx)` |
| UserPromptSubmit | `on_prompt(ctx)` |
| PreToolUse | `pre_tool(ctx)` |
| PostToolUse | `post_tool(ctx)` |
| PostToolUseFailure | `post_tool_failure(ctx)` |
| PreCompact | `pre_compact(ctx)` |
| Stop | `on_stop(ctx)` |
| SessionEnd | `on_session_end(ctx)` |

`modules/my-module/module.py`:

```python
"""Module 15 - My Module. One paragraph describing the behaviour."""
from core import tokens

ID = "my-module"


def post_tool(ctx) -> None:
    if ctx.tool != "Bash" or ctx.veto("terminal"):
        return
    text = ctx.output_text()
    if not text:
        return
    new = text  # ... transform ...
    if new != text and ctx.replace_output(new, ID):
        ctx.event_log(ID, "optimize", "my-family", tokens.estimate(text), tokens.estimate(new))


def cli(args, ctx) -> int:
    print("my-module: nothing to show")
    return 0
```

## 3. Context API

| Member | Use |
|---|---|
| `ctx.event`, `ctx.payload`, `ctx.tool`, `ctx.tool_input` | the hook input |
| `ctx.cfg`, `ctx.profile` | merged configuration and effective mode profile |
| `ctx.state` | per-session dictionary, persisted when it changes |
| `ctx.con`, `ctx.root`, `ctx.session` | project SQLite connection, project root, session id |
| `ctx.add_context(text, module)` | add text to `additionalContext` (subject to the event's character budget) |
| `ctx.deny_once(reason, module)` | refuse this PreToolUse call with an explanation; the first caller wins |
| `ctx.output_text()` | text of the tool output, or `None` |
| `ctx.replace_output(text, module)` | replace the tool output; returns `False` if another module already did |
| `ctx.veto(optimization)` | ask the guardian; a non-empty answer means do not optimize |
| `ctx.guardian()` | the guardian module (`redact`, `scan_secrets`, `is_sensitive_path`, `IMPORTANT`) |
| `ctx.event_log(module, kind, family, orig, opt, ms, meta)` | record an event for analytics |
| `ctx.compact_instructions` | list of strings emitted at PreCompact |
| `ctx.elapsed_ms()` | time spent in this hook call |

## 4. Rules a module must respect

- Advise once, never block twice. If you call `deny_once()`, you must record that you advised (for example in `tool_calls` with `warned=1`) and let the identical call through next time.
- Call `ctx.veto()` before optimizing and respect the answer.
- Redact with `ctx.guardian().redact()` before persisting text; skip sensitive paths.
- Never drop lines that match `guardian.IMPORTANT`; leave a visible marker with a count for every omission.
- Do not call the network or a model. Use only the standard library.
- Exceptions are caught by the engine and mean "no optimization", but do not rely on that for control flow.
- Log savings with the kinds analytics understands: `optimize`, `duplicate-avoided`, `reread-avoided`, `outline-first` (savings), `retry`, `recovery` (tokens that came back), `inject`, `resume` (tokens added).
- To take part in adaptation, call `registry.load("adaptive-engine").decide(ctx, ID, family)` before acting and `.record(ctx, ID, family, orig, opt, ms)` after.

## 5. Register the enable flag

Add the module to `config/defaults.json` so that `tm modules enable|disable` and `tm config set` accept it:

```json
"modules": {
  "my-module": {"enabled": true}
}
```

## 6. Add a command (optional)

Define `cli(args, ctx) -> int` and map a command name to the module id in `MODULE_COMMANDS` in `scripts/tm.py`. Return 0 on success, 1 on failure, 2 on usage errors.

## 7. Write tests

`tests/helpers.py` provides `TMTestCase`, which creates a temporary data directory and project, sets the mode (class attribute `mode`, default `balanced`) and sends a SessionStart.

```python
from helpers import TMTestCase


class MyModule(TMTestCase):
    mode = "balanced"

    def test_large_output_is_replaced(self):
        out = "\n".join("line %d" % i for i in range(2000))
        res = self.hook("PostToolUse", tool_name="Bash", tool_input={"command": "mytool run"},
                        tool_response={"stdout": out, "stderr": ""})
        new = self.hso(res).get("updatedToolOutput")
        self.assertIsNotNone(new)
```

Helpers: `self.hook(event, **payload)`, `self.hso(result)`, `self.ctx()`, `self.write(rel, text)`, `self.read_tool(path, offset, limit)`, `self.tm(*args)`.

Run the suite:

```
python3 -m unittest discover -s tests
```

## 8. Things that will fail the existing tests

- `tm doctor` expects exactly 14 modules (the installer prints `n/14`), and `tests/test_install.py` expects module numbers 1 to 14. Adding a module means updating those checks.
- Every event listed in `events` must have its handler function.
- `import socket`, `urllib.request`, `eval(`, `exec(`, `os.system(` or `shell=True` in runtime code fails the local-first test.
- After changing shipped files, regenerate checksums: `python3 scripts/package.py checksums`.
