"""Opt-in Playwright clock. Shared validation on worker and browser."""
import re
import time

MAX_ADVANCE_MS = 1_800_000
CHUNK_MS = 1000


def duration(value):
    if type(value) is int:
        ms=value
    elif isinstance(value,str) and (m:=re.fullmatch(r"([0-9]{1,7})\s*(ms|s)?",value.strip(),re.I)):
        ms=int(m[1])*(1000 if (m[2] or "").lower()=="s" else 1)
    else:
        raise ValueError("advance needs integer milliseconds or whole seconds with s")
    if not 1<=ms<=MAX_ADVANCE_MS:
        raise ValueError("advance outside 1..1800000 ms")
    return ms


def budget(steps):
    total=0
    for step in steps:
        if step.get("action")!="advance":continue
        if (step.get("selector") or step.get("timeout_ms") or step.get("label") or
            step.get("x",-1)!=-1 or step.get("y",-1)!=-1):
            raise ValueError("advance accepts only value")
        total+=duration(step.get("value"))
        if total>MAX_ADVANCE_MS:raise ValueError("Virtual time budget exceeded")
    return total


class Simulation:
    def __init__(self,page,steps,deadline):
        self.page=page
        self.deadline=deadline
        self.elapsed=0
        self.planned=budget(steps)
        if self.planned:
            # Pause the blank context before any app scripts register timers.
            # Both versions start with identical wall time. No game state is set.
            page.clock.install(time="2024-01-01T00:00:00Z")
            page.clock.pause_at("2024-01-01T00:01:00Z")

    def check(self):
        if time.monotonic()>=self.deadline:
            raise TimeoutError("Virtual clock reached browser wall-time limit")

    def advance(self,ms):
        if not self.planned:
            self.page.wait_for_timeout(ms)
            return
        while ms:
            self.check()
            part=min(CHUNK_MS,ms)
            self.page.clock.run_for(part)
            self.elapsed+=part
            ms-=part
            self.check()

    def stamp(self):
        return {"virtual_ms":self.elapsed} if self.planned else {}


def observe_loss(page,sim,limit,event,sample):
    """Bounded observation of the visible Lives HUD. Never modify application state."""
    from qa_decision import EvidenceGap
    hud=page.locator("#status")
    overlay=page.locator("#overlay")
    elapsed=0
    while True:
        sim.check()
        if hud.count()!=1 or overlay.count()!=1 or not hud.is_visible():
            raise EvidenceGap("Loss needs a unique visible #status and unique #overlay")
        values=re.findall(r"(?:^|[|\n])\s*Lives\s*:\s*(\d+)\s*(?=\||$)",hud.inner_text(),re.I)
        if len(values)!=1:raise EvidenceGap("Cannot measure Lives in #status")
        lives=int(values[0])
        event.setdefault("initial_lives",lives)
        event.update(lives=lives,loss_elapsed_ms=elapsed)
        if not event["initial_lives"]:raise EvidenceGap("No positive Lives observation before loss")
        if lives==0:return
        if overlay.is_visible():raise AssertionError(f"Overlay visible early with {lives} lives")
        if elapsed>=limit:raise EvidenceGap(f"Loss not reached within virtual budget, Lives: {lives}")
        delta=min(1000,limit-elapsed)
        sim.advance(delta)
        elapsed+=delta
        sample()
