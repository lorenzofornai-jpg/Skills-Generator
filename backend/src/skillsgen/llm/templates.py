"""Minimal {{placeholder}} rendering for methodology prompts (no logic in templates)."""

import re

PLACEHOLDER_RE = re.compile(r"{{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*}}")


def render_template(template: str, **values: object) -> str:
    def replace(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in values:
            raise KeyError(f"Missing template value: {key}")
        return str(values[key])

    return PLACEHOLDER_RE.sub(replace, template)
