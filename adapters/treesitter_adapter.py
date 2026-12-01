"""Optional Tree-sitter adapter for the code index.

STATUS: optional and EXPERIMENTAL. TokenMaster has no required dependencies;
its built-in parsers are Python's `ast` and line-anchored regular expressions.
If (and only if) one of the pre-built grammar bundles is importable
(`tree_sitter_language_pack` or `tree_sitter_languages`), this adapter is used
for non-Python languages and returns exact symbol ranges. On any error it
returns None and the built-in parser is used, so it can never break indexing.

This adapter was not exercised in the 1.0.0 release environment (the optional
packages were not installed there); treat it as unverified until
the `TreeSitterAdapter` test in `tests/test_install.py` runs (instead of being
skipped) and passes on your machine.

    parse(text, lang) -> (symbols, imports) | None
    symbols: (name, kind, line, end_line, signature, parent)
"""
from __future__ import annotations

_LANG = {"javascript": "javascript", "typescript": "typescript", "go": "go", "rust": "rust", "java": "java", "c": "c",
         "cpp": "cpp", "csharp": "c_sharp", "php": "php", "ruby": "ruby", "kotlin": "kotlin", "swift": "swift", "shell": "bash"}
_DEFS = {
    "function_declaration": "function", "function_definition": "function", "function_item": "function",
    "method_definition": "method", "method_declaration": "method", "method": "method",
    "class_declaration": "class", "class_definition": "class", "class": "class", "class_specifier": "class",
    "interface_declaration": "interface", "enum_declaration": "enum", "enum_item": "enum",
    "struct_item": "struct", "struct_specifier": "struct", "trait_item": "trait", "impl_item": "impl",
    "type_alias_declaration": "type", "type_spec": "type", "module": "module", "mod_item": "module",
    "object_declaration": "class", "protocol_declaration": "interface",
}
_CONTAINERS = {"class", "interface", "struct", "impl", "trait", "module"}
_parsers = {}
_unavailable = False


def _parser(lang: str):
    global _unavailable
    if _unavailable:
        return None
    if lang in _parsers:
        return _parsers[lang]
    getter = None
    try:
        from tree_sitter_language_pack import get_parser as getter      # type: ignore
    except Exception:
        try:
            from tree_sitter_languages import get_parser as getter      # type: ignore
        except Exception:
            _unavailable = True
            return None
    try:
        _parsers[lang] = getter(_LANG[lang])
    except Exception:
        _parsers[lang] = None
    return _parsers[lang]


def available() -> bool:
    return _parser("javascript") is not None


def parse(text: str, lang: str):
    if lang not in _LANG:
        return None
    parser = _parser(lang)
    if parser is None:
        return None
    try:
        data = text.encode("utf-8", "replace")
        tree = parser.parse(data)
        lines = text.split("\n")
        symbols = []
        stack = [(tree.root_node, "")]
        while stack:
            node, parent = stack.pop()
            kind = _DEFS.get(node.type)
            here = parent
            if kind:
                name_node = node.child_by_field_name("name")
                if name_node is not None:
                    name = data[name_node.start_byte:name_node.end_byte].decode("utf-8", "replace")
                    line = node.start_point[0] + 1
                    if kind == "function" and parent:
                        kind = "method"
                    symbols.append((name[:120], kind, line, node.end_point[0] + 1,
                                    lines[line - 1].strip()[:160] if line <= len(lines) else name, parent))
                    if kind in _CONTAINERS:
                        here = name
            for child in reversed(node.children):
                if child.child_count:
                    stack.append((child, here))
        symbols.sort(key=lambda s: s[2])
        return symbols, []          # imports stay with the regular-expression rules
    except Exception:
        return None
