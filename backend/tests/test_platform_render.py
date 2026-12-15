from skillsgen.platform_prompts import render


def test_sections_variables_and_comments():
    template = "<!-- note for editors -->\nHello {{name}}\n{{#vip}}\nWelcome back.\n{{/vip}}\n{{^vip}}\nFirst time?\n{{/vip}}\nBye\n"
    assert render(template, {"name": "Ada", "vip": True}) == "Hello Ada\nWelcome back.\nBye\n"
    assert render(template, {"name": "Ada", "vip": False}) == "Hello Ada\nFirst time?\nBye\n"


def test_inline_and_nested_sections():
    template = "Call it{{#has}} ({{facts}}){{/has}}.\n{{#a}}A{{#b}}B{{/b}}{{/a}}\n"
    assert (
        render(template, {"has": True, "facts": "amount", "a": True, "b": False}) == "Call it (amount).\nA\n"
    )
    assert render(template, {"has": False}) == "Call it.\n"
