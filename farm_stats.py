"""One compact snapshot per workspace run. Never archive prompts, code or logs."""
import time, logging
from collections import defaultdict
import sqlalchemy as s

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
        roles=[fields(v,"model role calls ms valid tokens") for v in r.get("role_samples",[])],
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
    import jobs as j
    t=j.model_runs.c
    c=j.c
    names="workspace model alternate third dev_attempts experiments role_samples model_usage empty_writes".split()
    q=s.select(c.id,c.created,*[c.result[k] for k in names]).where(c.agent=="developer",
        c.status.in_(("paused","done","failed")),c.result["workspace"].as_string().is_not(None),
        ~s.exists().where(t.run_id==c.id))
    with engine.begin() as db:
        for key,created,*items in db.execute(q):
            save(db,key,created,{k:v for k,v in zip(names,items) if v is not None})

def runs(engine,days=0,exclude=""):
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
    return dict(count=len(records),board=board,trend=trend,suspensions=suspensions[::-1],
        roles=[dict(model=m,role=k,**v) for (m,k),v in sorted(roles.items())],
        split=[dict(model=m,kind=k,value=v,wins=sum(z["ok"] for z in a),tries=len(a),tps=rate(a),
            seconds=round(sum(z["seconds"] for z in a),1)) for (m,k,v),a in sorted(split.items())])
