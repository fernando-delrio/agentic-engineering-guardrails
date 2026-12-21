from guardrails_core.events import normalize_event
def adapt(payload): return normalize_event("cursor",payload)
