"""Deterministic prompt classification (no model call).

Used by the core to pick the AUTO profile for the current task and by the
model router to recommend a model tier. Keyword scoring, English + Italian.
"""
from __future__ import annotations

import re

_KW = {
    "debug": r"\b(bug|debug\w*|traceback|stack ?trace|crash\w*|exception|segfault|not working|doesn'?t work|fail(s|ed|ing|ure)?|"
             r"broken|regression|root cause|why (is|does|did)|errore|errori|non funziona|fallisc\w+|rotto|malfunzion\w+|"
             r"diagnos\w+|troubleshoot\w*)\b",
    "security": r"\b(security|vulnerab\w+|cve-?\d*|exploit\w*|injection|xss|csrf|ssrf|pentest\w*|pen-test|threat model\w*|"
                r"hardening|secrets?|credential\w*|sicurezza|vulnerabilit\w+|credenzial\w+|audit di sicurezza|owasp)\b",
    "documentation": r"\b(document\w*|readme|docs?|manual\w*|guide|changelog|tutorial|write[- ]?up|docstrings?|"
                     r"documentazione|manuale|guida|relazione|spiega(mi)? in dettaglio|explain in detail)\b",
    "research": r"\b(research|compare|comparison|investigate|survey|evaluate|benchmark\w*|pros and cons|alternatives|"
                r"state of the art|ricerca|confront\w+|valuta\w*|studia|analizza le opzioni|alternative)\b",
    "architect": r"\b(architect\w*|system design|design (a|the) (system|service|api|schema)|data model|trade-?offs?|"
                 r"scalab\w+|migration plan|architettur\w+|progett\w+|modello dati|roadmap|high[- ]level design)\b",
    "development": r"\b(implement\w*|add|create|build|refactor\w*|rename|extract|port|migrate|upgrade|"
                   r"fix|patch|test\w*|implementa\w*|aggiung\w+|crea\w*|sviluppa\w*|correggi|modifica\w*)\b",
}
_RX = {k: re.compile(v, re.I) for k, v in _KW.items()}
_SIMPLE = re.compile(r"^\s*(what|where|which|who|when|list|show|print|find|is there|does|do we|how many|rename|typo|"
                     r"cosa|dove|quale|quali|chi|quando|elenca|mostra|trova|quanti|c'è|esiste)\b", re.I)
_HARD = re.compile(r"\b(entire|whole|across the (code ?base|repo)|all (files|modules|services)|concurren\w+|race condition|"
                   r"distributed|performance[- ]critical|redesign|rewrite|from scratch|end[- ]to[- ]end|"
                   r"intero|tutto il (progetto|codice|repository)|da zero|riprogett\w+|riscriv\w+)\b", re.I)
_PRIORITY = ["security", "debug", "architect", "research", "documentation", "development"]


def classify(prompt: str) -> dict:
    """{'task': str|None, 'complexity': 1..3, 'model': 'haiku'|'sonnet'|'opus', 'scores': {...}}"""
    text = (prompt or "")[:6000]
    scores = {k: len(rx.findall(text)) for k, rx in _RX.items()}
    best, top = None, 0
    for k in _PRIORITY:
        if scores[k] > top:
            best, top = k, scores[k]
    # "add an endpoint that exports the docs" is development: writing/researching
    # only win when they clearly outweigh the action verbs
    if best in ("documentation", "research") and scores["development"] >= top:
        best = "development"
    n = len(text.strip())
    if best is None and n < 40:
        task = None                      # "ok", "continue", "yes": keep the current task
    else:
        task = best or "development"
    hard = len(_HARD.findall(text))
    if task in ("architect",) or hard >= 1 or n > 1500 or (task == "security" and n > 200):
        complexity = 3
    elif n < 160 and _SIMPLE.search(text) and task in (None, "development", "research", "documentation") and top <= 1:
        complexity = 1
    else:
        complexity = 2
    return {"task": task, "complexity": complexity, "model": {1: "haiku", 2: "sonnet", 3: "opus"}[complexity],
            "scores": scores}
