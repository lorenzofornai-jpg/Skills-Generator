<!-- Template of a skill's prompt for an agentic platform. Same variables and blocks as skill.it.md. -->
### {{title}} ({{code}})
When to use it: {{trigger}}
Process: {{process}}
{{#execute}}

To carry out the task:
1. Call get_skill with code="{{code}}" and follow the procedure in the given order. Read the exceptions if the case is not standard.
{{#has_rules}}
2. For every decision call get_applicable_rules with skill_code="{{code}}" and the facts of the case{{#has_facts}} ({{facts}}){{/has_facts}}. Apply the rules returned, not thresholds you remember or assume.
{{/has_rules}}
{{/execute}}
{{#validate_action}}

Before carrying out the action call get_applicable_rules with skill_code="{{code}}" and the facts of the action{{#has_facts}} ({{facts}}){{/has_facts}}.
- Go ahead only if no applicable rule forbids or suspends the action.
- If the answer reports missing facts, ask the user for them: do not assume values.
- If a rule requires an approval, stop and say who must approve.
{{/validate_action}}
{{#validate_output}}

Before delivering the result call get_applicable_rules with skill_code="{{code}}", passing the values of the result as facts{{#has_facts}} ({{facts}}){{/has_facts}}. If an applicable rule is not met, fix the result or tell the user why you cannot deliver it.
{{/validate_output}}

At the end call report_skill_outcome with skill_code="{{code}}", the version used and the outcome; if information was missing, list it in missing_info.
{{#copilot_studio}}
The tools mentioned are those of the Skills Generator MCP server added to the agent.
{{/copilot_studio}}
{{#n8n}}
The tools mentioned are exposed by the MCP Client Tool node connected to this agent.
{{/n8n}}
{{#claude}}
The tools mentioned are those of the Skills Generator MCP connector.
{{/claude}}
