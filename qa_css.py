"""Transport bounds only. Chromium is the CSS syntax authority."""

MAX_SELECTOR = 512


def normalize(selector):
    if not isinstance(selector,str) or len(selector)>MAX_SELECTOR:
        raise ValueError("Invalid selector length")
    s=selector.strip()
    if s.startswith("css="):
        s=s[4:].strip()
    if not s:
        raise ValueError("Empty selector")
    # Do not parse, rewrite or restrict CSS grammar in Python.
    return s


CSS_OPERATORS = ("equals", "contains", "starts_with", "ends_with")


def class_expectation(expected, operator="equals"):
    """Read one DOM token, never a selector or an executable expression."""
    import re
    match=re.fullmatch(r"(?:[.]?([a-zA-Z0-9_-]+)|:not\([.]([a-zA-Z0-9_-]+)\))",expected)
    if not match or operator!="equals":
        raise ValueError("Use class=token or class=:not(.token) with equals")
    return match[1] or match[2], bool(match[1])


def style_assertion(value, operator="equals"):
    """Parse only the assertion transport. Chromium resolves property names/values."""
    if operator not in CSS_OPERATORS:
        raise ValueError("Unsupported CSS comparison operator")
    if not isinstance(value,str) or len(value)>512:
        raise ValueError("Invalid computed style assertion length")
    prop,sep,expected=value.partition("=")
    prop=prop.strip()
    expected=expected.strip()
    if not sep or not prop or len(prop)>128 or not expected or any(c.isspace() for c in prop):
        raise ValueError("css requires property=expected computed value")
    if prop.lower() in ("textcontent","innertext"):
        raise ValueError("Use text, exact_text or unchanged_text instead of CSS for DOM text")
    if prop=="class":
        class_expectation(expected,operator)
    return prop,expected


def compare_style(actual, expected, operator="equals"):
    actual=actual.strip()
    if operator=="equals":return actual==expected
    if operator=="contains":return expected in actual
    if operator=="starts_with":return actual.startswith(expected)
    if operator=="ends_with":return actual.endswith(expected)
    raise ValueError("Unsupported CSS comparison operator")


def step(data):
    if not isinstance(data,dict) or data.get("action") in ("manual","key","wait"):
        return data
    sel = normalize(data.get("selector", ""))
    value = data.get("value")
    # Some planners put the visible button caption in the otherwise unused value.
    # Preserve exact matching and let the browser reject missing or duplicate labels.
    if (sel == "button" and data.get("action") in ("click", "hover")
            and not data.get("label") and isinstance(value, str) and value.strip()):
        return dict(data, selector=sel, label=value, value="")
    return dict(data, selector=sel)

def canonical_generated_step(data):
    """Repair a duplicated explicit operator in a generated, unfinished QA draft.

    Not a general CSS parser. Literal/custom values and implicit equality remain
    unchanged. Never call this on a saved regression or operator-supplied test.
    """
    if data.get("action") != "css" or data.get("operator") not in CSS_OPERATORS[1:]:
        return data
    operator = data["operator"]
    prop, sep, expected = data.get("value", "").partition("=")
    if not sep or prop.strip().startswith("--") or prop.strip().lower() in ("content", "font-family"):
        return data
    parts = expected.strip().split(None, 1)
    if len(parts) != 2 or parts[0] != operator or not parts[1].strip():
        return data
    # The explicit operator already carries the comparison verb.
    return dict(data, value=prop.strip()+"="+parts[1].strip())
