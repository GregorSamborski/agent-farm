"""Per-ticket implementation instructions. Never execute model output."""
from typing import Literal, Annotated
from pydantic import BaseModel, Field, StringConstraints, field_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True,min_length=3,max_length=180)]


class Directive(BaseModel):
    priority: Literal["P0","P1","P2"]
    problem: Text
    required_changes: list[Text] = Field(min_length=1,max_length=12)

    @field_validator("required_changes",mode="before")
    @classmethod
    def unpack(cls,values):
        return split_changes(values)

    forbidden_approaches: list[Text] = Field(default_factory=list,max_length=3)
    forbidden_literals: list[Text] = Field(default_factory=list,max_length=3)
    acceptance_criteria: list[Text] = Field(min_length=1,max_length=3)


class Evidence(BaseModel):
    file: str = Field(min_length=1,max_length=128)
    quote: str = Field(min_length=3,max_length=240)


PLAN = """ For a pure scaffold use task "Create project scaffold", check "All required files exist", acceptance_criteria ["All required files exist"] and list each path as "Create relative/path.ext" in required_changes. Keep functionality in separate tasks. Use one array element per change. Never join multiple instructions inside a string. Attach a directive for a concrete diagnosed defect. P0 mandatory for blocking bugs, P1 recommended, P2 optional. Preserve the user's acceptance criteria. Give 1-3 specific implementation changes. forbidden_literals means exact obsolete code snippets only, never generic identifiers. Use forbidden_approaches for prose. Treat panel agreement as a reason to investigate, not proof."""
ASSESS = PLAN + """ For active ticket.directive P0, check every requirement and forbidden approach. Supply evidence in required_changes order, one exact verbatim code quote per change with file, even on retry if implemented. Set criteria_met true only when all acceptance criteria and restrictions are satisfied. If proof is missing retry with a specific correction. After one evidenced failed attempt propose a distinct replacement directive on the next failure. Keep the same goal. Do not retry retired approaches. P1/P2 alone never block acceptance."""
WRITER = """ Follow the active implementation_directive for this task. P0 is mandatory. Implement all required_changes, avoid forbidden_approaches and forbidden_literals, preserve acceptance_criteria. P1 is recommended. P2 is optional. Do not repeat retired strategies. The user's request and safety restrictions take precedence."""
REVIEW = """ Check implementation_directive against the actual code. Report missing P0 changes with evidence. P1/P2 are advisory only. Do not recommend a forbidden approach."""


def mandatory(ticket):
    return (ticket.get("directive") or {}).get("priority")=="P0"


def strategy(rule):
    return sorted(" ".join(x.casefold().split()).rstrip(".") for x in rule["required_changes"])


def verify(rule, evidence, files):
    if len(evidence)!=len(rule["required_changes"]):
        return "Provide one exact code quote per required change"
    for item in evidence:
        if len(item.quote.strip())<3 or item.quote not in files.get(item.file,""):
            return "Missing code evidence in "+item.file
    for literal in rule["forbidden_literals"]:
        if any(literal in data for data in files.values()):
            return "Forbidden code remains: "+literal
    return ""


def assess(ticket, decision, files, errors, *, workspace_diff=None):
    """Return a blocking reason, or an empty string. Preserve P0 across retries."""
    proposed=decision.directive.model_dump() if decision.directive else None
    if not mandatory(ticket):
        if proposed and (decision.action in ("retry","handoff") or errors):
            ticket.update(directive=proposed,proved_failures=0)
        return ""
    if files is None:
        return ""
    rule=ticket["directive"]
    if workspace_diff is not None:
        # Workspace candidates are reviewed directly. Never trust model quotes as proof.
        ticket["proof"]=[]
        reason=next(("Forbidden code remains: "+literal for literal in rule["forbidden_literals"]
                     if any(literal in data for data in files.values())), "")
        if not workspace_diff.strip():
            reason="Missing workspace diff"
        if not reason and decision.action=="accept" and decision.criteria_met is not False and not errors:
            ticket["verification"]="Manager accepted workspace diff and checks"
            return ""
    else:
        reason=verify(rule,decision.evidence,files)
    if workspace_diff is None:ticket["proof"]=[p.model_dump() for p in decision.evidence] if not reason else []
    if not reason and decision.criteria_met and not errors and decision.action=="accept":
        ticket["verification"]="Code quotes verified. Criteria confirmed by manager."
        return ""
    reason_text=reason or ("Checks rejected the implementation" if errors else "Acceptance criteria not confirmed")
    ticket["verification"]=reason_text
    if not reason and (errors or decision.criteria_met is False):
        ticket["proved_failures"]=ticket.get("proved_failures",0)+1
    if ticket.get("proved_failures",0)>=2 and decision.action!="pause":
        retired=ticket.setdefault("retired",[])
        if (not proposed or proposed["priority"]!="P0" or
                strategy(proposed) in [strategy(x) for x in retired+[rule]]):
            decision.action="pause"
            decision.reason="P0 failed twice with evidence. A different implementation strategy is required."
        else:
            retired.append(rule)
            proposed["acceptance_criteria"]=rule["acceptance_criteria"]
            ticket.update(directive=proposed,proved_failures=0,proof=[],verification="Strategy changed")
    return reason_text


def split_changes(values):
    """Repair only a quoted list of separate creation instructions."""
    import json
    import re
    if not isinstance(values,list):
        return values
    result=[]
    for value in values:
        if isinstance(value,str) and re.search(r'"\s*,\s*"',value):
            try:
                parts=json.loads('["'+value+'"]')
            except ValueError:
                parts=[]
            if parts and all(isinstance(x,str) and re.fullmatch(
                    r'(?i)(?:create|add) (?:file )?`?[\w./-]+`?',x.strip()) for x in parts):
                result.extend(parts)
                continue
        result.append(value)
    return result


def clean_defects(values):
    import re
    if not isinstance(values,list):
        return values
    # Match the entire field. Never discard an unrecognised trailing sentence.
    empty=r"(?:p[012]\s*:\s*)?(?:none|no (?:issues|defects|blockers)(?: found)?|brak(?: błędów)?)"
    positive=r"all (?:five |required )?files(?: specified in the implementation_directive)? (?:were created|are present(?: in the diff)?)"
    return [v for v in values if not isinstance(v,str) or (v.strip() and
            not re.fullmatch(empty+r"(?:\.\s+"+positive+r")?[.!]?",v.strip(),re.I))]


def feedback_key(message):
    import re
    text=" ".join(message.lower().split())
    if "provide one exact code quote per required change" in text:
        return "missing evidence"
    if "missing code evidence in " in text:
        return "missing evidence: "+text.split("missing code evidence in ")[1].split(" | ")[0]
    return re.sub(r"\b(?:attempt|round|try)\s*#?\d+\b","attempt",text).rstrip(".!")
