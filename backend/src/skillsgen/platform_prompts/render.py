"""A tiny, logic-less template language for the platform prompts (a subset of Mustache).

`{{name}}` inserts a value; `{{#flag}}…{{/flag}}` keeps the text when the flag is true,
`{{^flag}}…{{/flag}}` when it is false. A tag alone on its line takes the line with it, and HTML
comments (notes for whoever edits the template) never reach the prompt.
"""

import re
from typing import Any

_COMMENT = re.compile(r"<!--.*?-->\s*", re.S)
_TAG_LINE = re.compile(r"^[ \t]*(\{\{[#^/]\w+\}\})[ \t]*\n", re.M)
_SECTION = re.compile(r"\{\{([#^])(\w+)\}\}(.*?)\{\{/\2\}\}", re.S)
_VAR = re.compile(r"\{\{(\w+)\}\}")


def render(template: str, values: dict[str, Any]) -> str:
    text = _TAG_LINE.sub(r"\1", _COMMENT.sub("", template))

    def section(m: re.Match[str]) -> str:
        keep = bool(values.get(m.group(2)))
        return m.group(3) if keep == (m.group(1) == "#") else ""

    previous = None
    while previous != text:  # inner sections first, until nothing changes
        previous = text
        text = _SECTION.sub(section, text)
    text = _VAR.sub(lambda m: str(values.get(m.group(1), "")), text)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
