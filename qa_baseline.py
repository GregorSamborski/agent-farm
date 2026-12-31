"""Before/after evidence for edit tickets. Cache lifetime is one worker pass."""
import hashlib
import json
from collections import Counter
import automatic_qa as auto
import recovery
from qa_decision import kind
from ticket_qa import Blocked


def fingerprint(case):
    data=json.dumps(case,sort_keys=True,separators=(",",":")).encode()
    return hashlib.sha256(data).hexdigest()


def compact(row):
    last=(row.get("trace") or [{}])[-1]
    return dict(status=row.get("status","UNVERIFIED"),
                detail=recovery.clean(row.get("detail",""))[:240],
                failure_kind=kind(row),
                step=last.get("step"),selector=last.get("selector"),action=last.get("action"))


def transition(old,new):
    a,b=old["status"],new["status"]
    if a not in ("PASS","FAIL") or b not in ("PASS","FAIL"):
        return "UNVERIFIED"
    if a==b=="FAIL" and (old!=new or not old.get("detail")):
        return "CHANGED_FAILURE"
    return a+"_TO_"+b


class Baseline:
    def __init__(self,head,game,snapshot,progress):
        self.head=head
        self.game=game
        self.snapshot=snapshot
        self.progress=progress
        self.source=None
        self.cache={}

    def before(self,cases):
        if not cases:return []
        if self.source is None:
            self.source=self.snapshot()
        entry,bundle=self.source
        if not entry:
            return [compact(dict(detail="No web entry at baseline")) for _ in cases]
        keys=[(self.head,entry,self.game,fingerprint(c)) for c in cases]
        missing={k:c for k,c in zip(keys,cases) if k not in self.cache}
        transient={}
        if missing:
            self.progress(f"QA baseline · {self.head[:10]} · {len(missing)} checks","Chromium","QA")
            try:
                result=auto.run_browser(bundle,self.game,entry,list(missing.values()),self.progress)
            except RuntimeError as exc:
                raise Blocked("QA baseline unavailable: "+recovery.clean(exc)[:220]) from exc
            rows=result.get("qa_results") or []
            if result.get("issues") or len(rows)!=len(missing):
                rows=[dict(detail="Baseline browser issues or incomplete batch")]*len(missing)
            for key,row in zip(missing,rows):
                value=compact(row)
                if value["status"] in ("PASS","FAIL"):
                    self.cache[key]=value
                else:transient[key]=value
        return [self.cache.get(k,transient.get(k)) for k in keys]

    def compare(self,state,t,cases,report,prior):
        if not cases:return
        # A healer may have replaced actions or timings since the first run.
        if prior[0]!=[fingerprint(c) for c in cases]:
            prior=self.prepare(cases)
        rows=report.get("qa_results") or []
        pairs=[]
        for i,(case,old) in enumerate(zip(cases,prior[1])):
            new=compact(rows[i] if i<len(rows) and not report.get("issues") else {})
            pairs.append(dict(name=case["name"],before=old["status"],after=new["status"],
                              baseline_detail=old["detail"],baseline_kind=old.get("failure_kind"),
                              failure_kind=new["failure_kind"],transition=transition(old,new)))
        evidence=dict(head=self.head,suite=fingerprint(cases),checks=pairs)
        state["qa_comparison"]=evidence
        t["qa_comparison"]=evidence
        report["qa_transitions"]=[p["transition"] for p in pairs]
        counts=Counter(report["qa_transitions"])
        state["log"].append("QA comparison · "+self.head[:10]+" · "+
                            ", ".join(f"{k}={n}" for k,n in counts.items()))
        for pair in pairs:
            if pair["after"]!="PASS":
                state["log"].append("QA · "+pair["transition"]+" · "+pair["name"])

    def prepare(self,cases):
        return [fingerprint(c) for c in cases],self.before(cases)
