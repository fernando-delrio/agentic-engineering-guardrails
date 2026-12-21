import unittest
from guardrails_core.events import normalize_event, validate_event
from guardrails_core.policy import evaluate_action
class EventTests(unittest.TestCase):
 def test_claude_payload_maps_without_copying_tool_input(self):
  e=normalize_event("claude_code",{"hook_event_name":"PreToolUse","session_id":"s1","tool_name":"Bash","tool_input":{"command":"secret"}})
  self.assertEqual(e["event_type"],"tool.before"); self.assertNotIn("tool_input",e); validate_event(e)
 def test_codex_and_cursor_aliases(self):
  self.assertEqual(normalize_event("codex",{"event":"SessionStart"})["event_type"],"session.start")
  self.assertEqual(normalize_event("cursor",{"eventName":"beforeSubmitPrompt"})["event_type"],"turn.start")
 def test_unknown_events_are_not_guessed(self): self.assertEqual(normalize_event("x",{"event":"futureHook"})["event_type"],"unknown")
 def test_private_metadata_is_rejected(self):
  e=normalize_event("x",{"event":"Stop"}); e["metadata"]["prompt"]="private"
  with self.assertRaises(ValueError): validate_event(e)
class PolicyTests(unittest.TestCase):
 def test_critical_action_requires_approval(self):
  r=evaluate_action({"tool_name":"Bash","action":"git push origin main"}); self.assertEqual(r["decision"],"require_approval"); self.assertEqual(r["risk"],"critical")
 def test_deny_overrides_allow(self): self.assertEqual(evaluate_action({"tool_name":"Bash","action":"read"},{"allow":["Bash"],"deny":["Bash"]})["decision"],"deny")
 def test_unknown_action_does_not_pass(self): self.assertEqual(evaluate_action({"tool_name":"CustomTool"})["decision"],"require_approval")
 def test_explicit_read_allow(self): self.assertEqual(evaluate_action({"tool_name":"ReadFile","action":"read"},{"allow":["Read*"]})["decision"],"allow")
if __name__=="__main__": unittest.main()
