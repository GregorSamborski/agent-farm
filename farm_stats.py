"""One compact snapshot per workspace run. Never archive prompts, code or logs."""
import time, logging, hashlib, json
from collections import defaultdict

def fields(row,names):
    return {k:row[k] for k in names.split() if k in row}

def snapshot(r):
    attempts=[]
    seen=set()
    previous={}
    for a in r.get("dev_attempts",[]):
        x=fields(a,"model ok step skill thinking seconds tokens measured eval_ns first rescue area load")
        x.setdefault("first",x.get("step") not in seen)
        last=previous.get(x.get("step"))
        x.setdefault("rescue",bool(last and x["ok"] and not last["ok"] and last["model"]!=x["model"]))
        previous[x.get("step")]=x
        seen.add(x.get("step"))
        attempts.append(x)
    ab=[]
    for e in r.get("experiments",[]):
        if not e.get("winner") and e.get("reason")!="Both candidates rejected":continue
        for v in e["variants"]:
            won=v["slot"]==e.get("winner")
            ab.append(dict(model=v["model"],won=won,accepted=won and bool(e.get("accepted_commit"))))
    return dict(attempts=attempts,ab=ab,
        roles=[fields(v,"model role calls ms valid tokens format_calls no_reply") for v in r.get("role_samples",[])],
        role_outcomes=role_outcomes(r),
        usage=[fields(v,"model measured eval_ns input output load_duration load_duration_samples requests errors limits") for v in r.get("model_usage",[])],
        suspended=[k for k,n in r.get("empty_writes",{}).items() if n>=2],
        team=list(dict.fromkeys(r[k] for k in ("model","alternate","third") if r.get(k))))

def save(db,key,created,r):
    import jobs as j
    if not r or not r.get("workspace"):return
    try:
        with db.begin_nested():
            table=j.model_runs
            db.execute(table.delete().where(table.c.run_id==key))
            db.execute(table.insert().values(run_id=key,created=created,data=snapshot(r)))
    except Exception:
        logging.exception("Could not archive model statistics for %s",key)

def backfill(engine):
    import sqlalchemy as s
    import jobs as j
    t=j.model_runs.c
    c=j.c
    names="workspace model alternate third dev_attempts experiments role_samples model_usage empty_writes tickets".split()
    q=s.select(c.id,c.created,*[c.result[k] for k in names]).where(c.agent=="developer",
        c.status.in_(("paused","done","failed")),c.result["workspace"].as_string().is_not(None),
        ~s.exists().where(t.run_id==c.id))
    with engine.begin() as db:
        for key,created,*items in db.execute(q):
            save(db,key,created,{k:v for k,v in zip(names,items) if v is not None})

def runs(engine,days=0,exclude=""):
    import sqlalchemy as s
    import jobs as j
    t=j.model_runs.c
    q=s.select(t.run_id,t.created,t.data).where(t.run_id!=exclude)
    if days:q=q.where(t.created>=int(time.time())-days*86400)
    with engine.connect() as db:return db.execute(q.order_by(t.created,t.run_id)).all()

def samples(records,models=None):
    rows=[]
    now=time.time()
    per=defaultdict(lambda:[0,0])
    for key,created,data in records:
        weight=2**(-max(0,now-created)/2592000)
        for a in data["attempts"]:
            if models is None or a["model"] in models:rows.append(dict(a,weight=weight))
        for x in data["ab"]:
            if models is not None and x["model"] not in models:continue
            rows.append(dict(model=x["model"],ab=True,won=x["won"],weight=weight))
        for u in data["usage"]:
            if u.get("eval_ns"):
                p=per[u["model"]]
                p[0]+=weight*u["measured"]
                p[1]+=weight*u["eval_ns"]
    return rows,{k:v*1e9/n for k,(v,n) in per.items() if n}

def rate(rows):
    ns=sum(a.get("eval_ns",0) for a in rows)
    return round(sum(a.get("measured",0) for a in rows)*1e9/ns,1) if ns else None

def rank(models,rows,speed):
    board=[]
    for model in models:
        own=[a for a in rows if a["model"]==model]
        ab=[a for a in own if a.get("ab")]
        attempts=[a for a in own if not a.get("ab")]
        wins=[a for a in attempts if a["ok"]]
        def total(data,k=None):
            return sum(a.get("weight",1)*(a.get(k,0) if k else 1) for a in data)
        n,w=total(attempts),total(wins)
        first=[a for a in attempts if a.get("first",True)]
        # Smooth sparse observations. Speed and efficiency earn credit only on success.
        quality=(w+1)/(n+2)
        opening=(total(first,"ok")+1)/(total(first)+2)
        pace=120*w/(120*w+total(attempts,"seconds")) if w else 0
        metered=[a for a in attempts if a.get("tokens")]
        mw=total(metered,"ok")
        efficiency=3000*mw/(3000*mw+total(metered,"tokens")) if mw else (0 if metered else 0.4)
        ns=total(wins,"eval_ns")
        tps=total(wins,"measured")*1e9/ns if ns else 0
        duel=(total(ab,"won")+1)/(total(ab)+2)
        raw=40*quality+20*opening+20*pace+10*efficiency+5*duel+5*tps/(50+tps)
        raw+=min(3,3*total(wins,"rescue")/(w+1))
        score=(80+n*raw)/(n+2)
        board.append(dict(model=model,score=round(min(score,100),2),wins=len(wins),tries=len(attempts),
            seconds=round(sum(x["seconds"] for x in wins)/len(wins),1) if wins else None,
            speed=round(speed.get(model,0),2)))
    return sorted(board,key=lambda x:(-x["score"],-x["speed"]))

# JSON archive extension: no separate score store or database migration.
ROLE_GROUPS={
    "Planning":"manager","Acceptance":"manager","Arbitration":"manager","Delegation":"manager",
    "QA planning":"qa_model","QA coverage":"qa_model","QA program":"qa_model",
    "Test review":"reviewer","Test audit":"reviewer","Review":"reviewer","Appeal":"reviewer",
    "Diagnosis":"diagnostician","Final review":"diagnostician","Final panel review":"reviewer",
    "Architecture":"architect","Decomposition":"architect","Visual QA":"vision_model",
    "Coding":"model","Code reading":"model","Tools":"model",
}


def role_outcomes(state):
    """Read settled worker evidence, not model self-assessments. No source or prose archived."""
    out=[]
    def add(identity,model,role,outcome):
        if not model:return
        key=hashlib.sha256(json.dumps([state.get("workspace"),identity,role,model],sort_keys=True,default=str).encode()).hexdigest()
        out.append(dict(id=key,model=model,role=role,outcome=outcome))
    for t in state.get("tickets",[]):
        for i,row in enumerate(t.get("foreman_decisions",[])):
            outcome=row.get("outcome")
            if outcome in ("accepted","verified","product_failure","source_concern","ineffective","unverified","changed_evidence"):
                add([t.get("task"),t.get("check"),row.get("scope"),row.get("incident"),i],
                    row.get("manager"),"manager",outcome)
        for case in [t,*t.get("module_suite",{}).get("cases",[])]:
            ledger=case.get("module_queue",{})
            for row in ledger.get("tests",[]):
                status=row.get("status")
                key=[ledger.get("key"),row.get("id"),row.get("revision")]
                # A correct test finding a real product bug is a QA success.
                # A diagnosed proof pending re-review is not yet a QA success.
                valid=(status in ("VERIFIED_PASS","VERIFIED_FAIL") and row.get("protected")
                       and row.get("baseline") and row.get("candidate")
                       and (status=="VERIFIED_FAIL" or case.get("status")=="VERIFIED_PASS"
                            or t.get("status")=="done"))
                if valid:
                    add(key,row.get("author"),"qa_model","verified")
                    add([key,"approval"],row.get("approval",{}).get("reviewer"),"reviewer","verified")
                    add([key,"audit"],row.get("reviewer"),"reviewer","verified")
                elif status=="REJECTED" and row.get("failure_phase") in ("draft_review","comparison","audit"):
                    add(key,row.get("author"),"qa_model","rejected")
                elif status in ("DISPUTED","SUPERSEDED"):
                    # Dispute overturns an earlier provisional success. Do not
                    # treat every observation as incorrect or score a timeout.
                    add(key,row.get("author"),"qa_model","unverified")
                    add([key,"approval"],row.get("approval",{}).get("reviewer"),"reviewer","unverified")
                    add([key,"audit"],row.get("reviewer"),"reviewer","unverified")
                elif status=="UNVERIFIED":
                    add(key,row.get("author"),"qa_model","unverified")
            gap=case.get("source_gap",{})
            if gap.get("revision") and len(set(gap.get("reviewers",[])))>=2:
                for m in gap["reviewers"]:add([ledger.get("key"),gap["revision"],"source"],m,"reviewer","source_concern")
    return out


def role_board(records, current=None):
    """Scores by actual role, with unresolved outcomes neutral and weak format-only evidence."""
    outcomes={}
    formats=defaultdict(lambda:[0,0])
    for _,_,data in records:
        for x in data.get("role_outcomes",[]):outcomes[x["id"]]=x
        for x in data.get("roles",[]):
            slot=ROLE_GROUPS.get(x["role"])
            if slot:
                p=formats[x["model"],slot];p[0]+=x.get("format_calls",x.get("calls",0));p[1]+=x.get("valid",0)
    if current:
        for x in role_outcomes(current):outcomes[x["id"]]=x
        for x in current.get("role_samples",[]):
            slot=ROLE_GROUPS.get(x["role"])
            if slot:
                p=formats[x["model"],slot];p[0]+=x.get("format_calls",x.get("calls",0));p[1]+=x.get("valid",0)
    counts=defaultdict(lambda:[0,0,0])
    for x in outcomes.values():
        p=counts[x["model"],x["role"]]
        outcome=x["outcome"]
        p[0 if outcome in ("verified","accepted","product_failure","source_concern") else
          1 if outcome in ("ineffective","rejected") else 2]+=1
    board=[]
    for model,role in sorted(set(counts)|set(formats)):
        good,bad,neutral=counts[model,role]
        calls,valid=formats[model,role]
        measured=good+bad
        # Format is not quality. Keep its weaker, provisional ranking separate.
        format_score=round(100*(valid+1)/(calls+2),2) if calls else None
        score=round(100*(good+1)/(measured+2),2) if measured else None
        board.append(dict(model=model,role=role,score=score,useful=good,rejected=bad,
                          unresolved=neutral,format_score=format_score,calls=calls))
    return board


def role_order(models,role,board):
    by_model={x["model"]:x for x in board if x["role"]==role}
    def quality(m):
        row=by_model.get(m,{})
        score=row.get("score")
        fmt=row.get("format_score")
        return (score if score is not None else (50+(fmt-50)*.2 if fmt is not None else 50),
                row.get("useful",0))
    return sorted(dict.fromkeys(models),key=quality,reverse=True)


def recommend_team(models,local,records,automatic_qa=True,vision=()):
    """Preview only, already filtered by the server's model and budget policy."""
    rows,speed=samples(records,models)
    board=role_board(records)
    models=list(dict.fromkeys(models))
    local=[m for m in models if m in local]
    if not models:return {},["No eligible model"]
    dev=rank(models,rows,speed)[0]["model"]
    team={"model":dev}
    if not local:return team,["No local model available for independent module QA"]
    used={dev}
    def pick(role,pool,distinct=True):
        candidates=role_order(pool,role,board)
        if distinct:
            fresh=[m for m in candidates if m not in used]
            if fresh:candidates=fresh
        model=next(iter(candidates),"")
        if model:used.add(model)
        return model
    # Reserve distinct local author and reviewer before optional roles.
    if automatic_qa:
        team["qa_model"]=pick("qa_model",local)
        team["reviewer"]=pick("reviewer",[m for m in local if m!=team["qa_model"] and m!=dev])
    team["manager"]=pick("manager",[m for m in models if m!=dev]) or dev
    if not team.get("reviewer"):
        team["reviewer"]=pick("reviewer",[m for m in local if m not in (dev,team.get("qa_model"))])
    team["manager_backup"]=pick("manager",[m for m in local if m not in (dev,team["manager"])])
    team["diagnostician"]=pick("diagnostician",[m for m in local if m!=dev])
    team["architect"]=pick("architect",[m for m in models if m!=dev])
    if vision:team["vision_model"]=pick("vision_model",[m for m in local if m in vision and m!=dev])
    remaining=[x["model"] for x in rank(models,rows,speed) if x["model"] not in used]
    if remaining:team["alternate"]=remaining[0]
    if len(remaining)>1:team["third"]=remaining[1]
    warnings=[]
    if automatic_qa and len(set([dev,*local]))<4:
        warnings.append("Few distinct local actors: additional independent proof may block.")
    if not any(x.get("score") is not None for x in board):warnings.append("Role quality history is sparse; format observations and neutral defaults used.")
    return team,warnings


def report(engine,days):
    records=runs(engine,days)
    rows,speed=samples(records)
    models=sorted({m for _,_,d in records for m in d["team"]+[x["model"] for x in d["usage"]+d["roles"]+d["attempts"]]})
    board=sorted(rank(models,rows,speed),key=lambda x:not x["tries"])
    roles=defaultdict(lambda:defaultdict(int))
    split=defaultdict(list)
    suspensions=[]
    for key,created,d in records:
        for m in d["suspended"]:suspensions.append(dict(model=m,run=key[:8],date=created))
        for a in d["attempts"]:
            for k in ("thinking","skill","area"):
                if a.get(k):split[a["model"],k,a[k]].append(a)
        for a in d["roles"]:
            for k in ("calls","valid","ms","tokens"):roles[a["model"],a["role"]][k]+=a.get(k,0)
    for x in board:
        m=x["model"]
        a=[z for z in rows if z["model"]==m and not z.get("ab")]
        u=[v for _,_,d in records for v in d["usage"] if v["model"]==m]
        ab=[v for _,_,d in records for v in d["ab"] if v["model"]==m]
        first=[z for z in a if z["first"]]
        tok=[z for z in a if z.get("tokens")]
        tw=sum(z["ok"] for z in tok)
        x.update(tps=rate(u),out=sum(v.get("output",0) for v in u),
            load=round(sum(v.get("load_duration",0) for v in u)/1e9,1) if any(v.get("load_duration_samples") for v in u) else None,
            wasted=round(sum(z["seconds"] for z in a if not z["ok"]),1),
            delivery=round(sum(z["seconds"] for z in a)/x["wins"],1) if x["wins"] else None,
            tokens=round(sum(z["tokens"] for z in tok)/tw) if tw else None,
            first=f'{sum(z["ok"] for z in first)}/{len(first)}',
            rescue=sum(z.get("rescue",False) and z["ok"] for z in a),
            duel=f'{sum(z["won"] for z in ab)}/{len(ab)}',merged=sum(z["accepted"] for z in ab))
    trend=[]
    for n in range(max(1,len(records)-29),len(records)+1):
        key,date,d=records[n-1]
        history,sp=samples(records[:n])
        trend.append(dict(run=key[:8],date=date,points={x["model"]:x["score"] for x in rank(models,history,sp) if x["tries"]}))
    return dict(count=len(records),board=board,role_board=role_board(records),trend=trend,suspensions=suspensions[::-1],
        roles=[dict(model=m,role=k,**v) for (m,k),v in sorted(roles.items())],
        split=[dict(model=m,kind=k,value=v,wins=sum(z["ok"] for z in a),tries=len(a),tps=rate(a),
            seconds=round(sum(z["seconds"] for z in a),1)) for (m,k,v),a in sorted(split.items())])
