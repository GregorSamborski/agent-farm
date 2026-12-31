"""Common browser evidence categories. An assertion mismatch is not a diagnosis."""

COLLECTION_ACTIONS = frozenset(("visible", "hidden", "css"))
INTERACTIONS = frozenset(("click", "hover", "fill", "select"))


class TestError(ValueError):
    """The browser cannot execute this assertion as specified."""


class EvidenceGap(RuntimeError):
    """A bounded observation could not be completed."""


def interaction_timeout(row):
    last = (row.get("trace") or [{}])[-1]
    msg = row.get("detail", "").lower()
    return row.get("status") == "UNVERIFIED" and "timeout" in msg and any(
        "locator." + op + ":" in msg and last.get("action", op) ==
        ("select" if op == "select_option" else op)
        for op in ("click", "hover", "fill", "select_option"))


def kind(row):
    """Also understand reports from older workers. Never reinterpret FAIL as PASS."""
    status = row.get("status")
    if status == "PASS":
        return "pass"
    if status == "FAIL":
        return "assertion"
    if status in ("CAPTURED", "OBSERVED"):
        return "observation"
    if row.get("failure_kind") in ("test", "interaction", "infrastructure", "inconclusive", "inconsistent", "coverage"):
        return row["failure_kind"]
    msg = str(row.get("detail", "")).lower()
    if interaction_timeout(row):
        return "interaction"
    if any(s in msg for s in ("strict mode violation", "invalid selector", "invalid css selector", "unsupported css",
                              "error while parsing selector", "unexpected token while parsing selector",
                              "not a checkbox or radio button", "not a <select>",
                              "element is not an", "unknown or empty computed property")):
        return "test"
    if any(s in msg for s in ("target page, context or browser has been closed",
                              "browser has been closed", "browser disconnected",
                              "browsertype.launch")):
        return "infrastructure"
    return "inconclusive"


def repairable(row):
    """Only actionable interactions go to the interaction healer."""
    if interaction_timeout(row):
        return True
    if kind(row) != "test":
        return False
    last = (row.get("trace") or [{}])[-1]
    msg = str(row.get("detail", "")).lower()
    return (last.get("action") in ("click", "hover") and "strict mode violation" in msg
            or last.get("action") == "fill" and "element is not an" in msg)


def repeatable(rows, expected):
    return len(rows) <= expected and all(kind(r) in ("pass", "inconclusive", "infrastructure", "interaction")
                                         for r in rows) and (
        len(rows) < expected or any(kind(r) != "pass" for r in rows))
