"""Normalize runtime lifecycle payloads to a privacy-conscious event envelope."""
from datetime import datetime, timezone
from hashlib import sha256
import json

SCHEMA_VERSION = "1.0"
EVENT_TYPES = {"session.start","session.end","turn.start","turn.end","tool.before","tool.after","tool.blocked","agent.start","agent.end","context.compact","model.request","model.response","unknown"}
SAFE_METADATA_KEYS = {"tool_kind","agent_role","exit_code","duration_ms","reason_code","source_event"}
ALIASES = {"SessionStart":"session.start","SessionEnd":"session.end","UserPromptSubmit":"turn.start","Stop":"turn.end","PreToolUse":"tool.before","PostToolUse":"tool.after","PermissionRequest":"tool.before","SubagentStart":"agent.start","SubagentStop":"agent.end","PreCompact":"context.compact","PreModelRequest":"model.request","PostModelRequest":"model.response","beforeShellExecution":"tool.before","afterShellExecution":"tool.after","beforeMCPExecution":"tool.before","afterMCPExecution":"tool.after","beforeReadFile":"tool.before","afterFileEdit":"tool.after","afterAgentResponse":"turn.end","beforeSubmitPrompt":"turn.start"}

def _first(data, *keys, default=""):
    for key in keys:
        value = data.get(key)
        if value not in (None, ""):
            return value
    return default

def _string(value, limit=160):
    return str(value)[:limit] if isinstance(value, (str,int,float,bool)) else ""

def normalize_event(provider, payload):
    if not isinstance(payload, dict):
        raise ValueError("Hook payload must be a JSON object")
    nested = payload.get("event") if isinstance(payload.get("event"), dict) else {}
    data = {**payload, **nested}
    raw = _first(data,"hook_event_name","event_type","eventName","type","event",default="unknown")
    if isinstance(raw,dict): raw = "unknown"
    kind = ALIASES.get(str(raw),str(raw).lower().replace("_","."))
    if kind not in EVENT_TYPES: kind = "unknown"
    tool = _first(data,"tool_name","toolName","tool","commandName")
    if isinstance(tool,dict): tool = _first(tool,"name","type")
    timestamp = _first(data,"timestamp","ts")
    if not isinstance(timestamp,str): timestamp = datetime.now(timezone.utc).isoformat()
    metadata = {k:data[k] for k in SAFE_METADATA_KEYS if k in data and isinstance(data[k],(str,int,float,bool))}
    session = _string(_first(data,"session_id","sessionId","conversation_id","conversationId"),96)
    actor = _string(_first(data,"agent_type","agentType","agent_name","agentName",default="main"),96)
    tool = _string(tool)
    identity = "|".join((provider,session,timestamp,kind,actor,tool))
    event = {"schema_version":SCHEMA_VERSION,"event_id":sha256(identity.encode()).hexdigest()[:24],"timestamp":timestamp,"provider":_string(provider,48),"session_id":session,"event_type":kind,"actor":actor,"tool_name":tool,"outcome":_string(_first(data,"outcome","decision","status"),32),"risk":_string(_first(data,"risk","risk_level"),24),"approval_id":_string(_first(data,"approval_id","approvalId"),96),"metadata":metadata}
    validate_event(event)
    return event

def validate_event(event):
    required = {"schema_version","event_id","timestamp","provider","session_id","event_type","actor","tool_name","outcome","risk","approval_id","metadata"}
    if not isinstance(event,dict) or set(event) != required: raise ValueError("Event does not match canonical field allowlist")
    if event["schema_version"] != SCHEMA_VERSION or event["event_type"] not in EVENT_TYPES: raise ValueError("Unsupported schema version or event type")
    if not isinstance(event["metadata"],dict) or set(event["metadata"]) - SAFE_METADATA_KEYS: raise ValueError("Unsupported metadata field")
    if any(not isinstance(event[k],str) for k in required-{"metadata"}): raise ValueError("Event scalar fields must be strings")

def write_event(event,destination):
    validate_event(event)
    with open(destination,"a",encoding="utf-8") as stream:
        stream.write(json.dumps(event,ensure_ascii=False)+"\\n")
