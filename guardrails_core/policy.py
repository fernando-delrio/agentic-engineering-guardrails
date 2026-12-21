"""Deterministic advisory policy engine. Host hooks/sandboxes must enforce its decisions."""
import fnmatch
import re
RISK_ORDER = {"low":0,"medium":1,"high":2,"critical":3}
PATTERNS = (re.compile(r"\\bgit\\s+(?:push|commit|reset\\s+--hard|clean\\s+-[fd])\\b",re.I),re.compile(r"\\b(?:rm\\s+-rf|del\\s+/s|format\\s+[a-z]:)\\b",re.I),re.compile(r"\\b(?:DROP\\s+DATABASE|TRUNCATE\\s+TABLE)\\b",re.I))
def classify_risk(tool_name, action="", declared_risk=""):
    if declared_risk in RISK_ORDER: return declared_risk
    value=f"{tool_name} {action}"
    if any(p.search(value) for p in PATTERNS): return "critical"
    if any(w in value.lower() for w in ("write","edit","delete","deploy","payment","send")): return "high"
    if any(w in value.lower() for w in ("search","read","list","inspect")): return "low"
    return "medium"
def evaluate_action(action,policy=None):
    policy=policy or {}; tool=str(action.get("tool_name","")); operation=str(action.get("action",""))
    risk=classify_risk(tool,operation,str(action.get("risk","")))
    if any(fnmatch.fnmatchcase(tool,p) for p in policy.get("deny",[])): decision,reason="deny","tool_matches_deny_rule"
    elif risk=="critical": decision,reason="require_approval","critical_risk"
    elif risk=="low" and any(fnmatch.fnmatchcase(tool,p) for p in policy.get("allow",[])): decision,reason="allow","explicit_low_risk_allow_rule"
    else: decision,reason="require_approval","default_safe_fallback"
    return {"decision":decision,"risk":risk,"reason":reason}
