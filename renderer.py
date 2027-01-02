"""Offline Chromium service. Only file messages cross the container boundary."""

import json, os, base64, time, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(os.getenv("RENDER_DIR", "/exchange"))


def send(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False))
    tmp.replace(path)


def three_lives(page):
    # This optional probe only applies to the Orbit fixture's global state contract.
    read = """() => {
      if(typeof ship!=='object'||typeof asteroids==='undefined'||!Array.isArray(asteroids)
         ||typeof running!=='boolean'||typeof gameOver!=='boolean'||typeof lives!=='number'||typeof score!=='number') return null;
      return {running,gameOver,lives,score}
    }"""
    state = page.evaluate(read)
    if not state:
        return "Three lives probe requires globals ship, asteroids, running, gameOver, lives, score"
    if not state["running"] or state["gameOver"] or state["lives"] != 3:
        return "Space should start play with three lives"
    for expected in [2, 1, 0]:
        page.evaluate("""() => {
          asteroids.length=0;
          asteroids.push({x:ship.x,y:ship.y,r:16,radius:16,size:16,width:32,height:32,speed:0,v:0,vy:0});
        }""")
        for _ in range(24):
            page.wait_for_timeout(100)
            state = page.evaluate(read)
            if state["lives"] <= expected:
                break
        if (
            state["lives"] != expected
            or state["gameOver"] != (expected == 0)
            or (expected and not state["running"])
        ):
            return f"Expected {expected} lives after collision, got {state}"
    page.keyboard.press("Space")
    page.wait_for_timeout(150)
    state = page.evaluate(read)
    if (
        not state["running"]
        or state["gameOver"]
        or state["lives"] != 3
        or state["score"] != 0
    ):
        return f"Space restart should restore 3 lives and score 0, got {state}"
    return ""


def collection_assertion(loc, action, value, matched, event, deadline, operator="equals"):
    """All matching elements must satisfy a read-only visibility/style check."""
    from qa_decision import TestError, EvidenceGap
    from qa_css import style_assertion,compare_style,class_expectation
    event.pop("failed_match",None)
    event["checked"]=0
    if not matched:
        return False,"missing"
    if matched>64:
        raise EvidenceGap(f"Collection exceeds 64 elements ({matched}); use a narrower selector")
    if action=="css":
        try:prop,expected=style_assertion(value,operator)
        except ValueError as exc:raise TestError(str(exc)) from exc
        event.update(operator=operator,property=prop,expected=expected[:384])
    for i in range(matched):
        if time.monotonic()>=deadline:
            raise EvidenceGap("Browser time budget exceeded while checking collection")
        item=loc if matched==1 else loc.nth(i)
        visible=item.is_visible()
        actual="visible" if visible else "hidden"
        ok=visible if action!="hidden" else not visible
        if visible and action=="css":
            if prop=="class":
                token,wanted=class_expectation(expected,operator)
                present=item.evaluate("(el, token) => el.classList.contains(token)",token)
                event.update(source="classList",token=token,required=wanted)
                actual=token+(" present" if present else " absent")
                ok=present is wanted
            else:
                actual=item.evaluate("(el,p)=>getComputedStyle(el).getPropertyValue(p)",prop)
                if not actual:raise TestError("Unknown or empty computed property")
                ok=compare_style(actual,expected,operator)
        event["checked"]=i+1
        if not ok:
            event["failed_match"]=i+1
            if matched>1:actual=f"match {i+1}/{matched}: {actual}"
            return False,actual
    if loc.count()!=matched:
        raise EvidenceGap("Collection changed during observation")
    return True,actual if matched==1 else f"all {matched}: {actual}"


def run_cases(browser,route,url,cases):
    import re,qa_clock,qa_decision
    rows=[]
    captures=0
    deadline=time.monotonic()+75
    for case in cases[:12]:
        row=dict(status="UNVERIFIED",detail="Browser time budget exceeded",failure_kind="inconclusive")
        rows.append(row)
        row["trace"]=[]
        event=None
        page=None
        sim=None
        begin=time.monotonic()
        if time.monotonic()>=deadline:continue
        context=None
        try:
            row.pop("failure_kind",None)
            layout=case.get("layout") if case.get("visual") is True else None
            width,height={"desktop":(1280,800),"phone":(390,844)}.get(layout,(960,600))
            context=browser.new_context(service_workers="block",accept_downloads=False,
                viewport={"width":width,"height":height},is_mobile=layout=="phone",has_touch=layout=="phone")
            context.route("**/*",route)
            page=context.new_page()
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)[:160]))
            page.set_default_timeout(1200)
            sim=qa_clock.Simulation(page,case["steps"],deadline)
            if sim.planned and not case.get("visual") and case["steps"][-1]["action"] in ("advance","wait","click","key","select","hover","fill"):
                raise ValueError("Missing assertion after simulation")
            page.goto(url,wait_until="load",timeout=2500)
            sim.advance(150)
            if case.get("lab_worker"):
                # Module runs in a disposable browser worker. No host interpreter or DOM bridge.
                target=case["lab_worker"]
                if not re.fullmatch(r"farm_[0-9a-f]{24}\.mjs",target):raise ValueError("Invalid probe module")
                # Preserve the offline route and output limits; report the actual failure category.
                payload=page.evaluate("""({path,timeout})=>new Promise(resolve=>{
                    let w,timer,done=false;
                    const finish=v=>{if(done)return;done=true;clearTimeout(timer);if(w)w.terminate();resolve(v)};
                    try{w=new Worker('./'+path,{type:'module'})}
                    catch(e){finish({error:'Worker creation failed: '+String(e).slice(0,160)});return}
                    timer=setTimeout(()=>finish({error:'Worker execution timed out'}),timeout);
                    w.onerror=e=>{e.preventDefault();finish({error:'Worker error: '+(e.message||'module load failed').slice(0,160)})};
                    w.onmessageerror=()=>finish({error:'Worker message could not be decoded'});
                    w.onmessage=e=>{
                        try {
                            let data=e.data;
                            if(typeof data!=='string'){
                                if(!data || typeof data!=='object')throw new Error('Expected observations or JSON text');
                                data=JSON.stringify(data,(_,v)=>{
                                    if(typeof v==='number'&&!Number.isFinite(v))throw new Error('Non-finite observation');
                                    return v;
                                });
                            }
                            if(typeof data!=='string')throw new Error('Missing observation data');
                            finish(data.length>12000?{error:'Worker returned oversized output'}:{sample:data});
                        }catch(e){finish({error:'Invalid worker output: '+String(e).slice(0,160)})}
                    }
                })""",dict(path=target,timeout=max(1,min(6000,int((deadline-time.monotonic())*1000)))))
                if "sample" in payload and not errors:row.update(status="OBSERVED",sample=payload["sample"],detail="Module observation returned")
                else:row.update(detail=str(payload.get("error") or (errors[0] if errors else "Worker did not return observations"))[:220])
                continue
            validated_selectors=set()
            def locate(s):
                from qa_css import normalize
                try:sel=normalize(s["selector"])
                except ValueError as exc:raise qa_decision.TestError(str(exc)) from exc
                if sel not in validated_selectors:
                    # Use native CSS parsing, not the Playwright selector DSL.
                    # The selector is data, never interpolated into JavaScript.
                    error=page.evaluate("""selector=>{
                        try { document.querySelector(selector); return null; }
                        catch(e) { if(e.name==="SyntaxError")return String(e.message); throw e; }
                    }""",sel)
                    if isinstance(error,str):
                        row["error_code"]="selector_syntax"
                        row["rejected_selector"]=sel
                        raise qa_decision.TestError("Invalid CSS selector: "+error[:180])
                    validated_selectors.add(sel)
                loc=page.locator("css="+sel)
                if s.get("label"):
                    if s["action"] not in ("click","hover"):raise ValueError("Invalid label")
                    loc=loc.filter(has_text=re.compile("^"+re.escape(s["label"])+"$"))
                return loc
            def sample(s):
                loc=locate(s)
                if s["action"]=="unchanged_text" and s.get("include_hidden"):
                    if loc.count()!=1:
                        raise qa_decision.TestError("Stable DOM text requires one match: "+s["selector"])
                    visible=loc.is_visible()
                    text=loc.inner_text() if visible else loc.text_content()
                    if not visible and not (text or "").strip():
                        raise qa_decision.TestError("Hidden DOM text is empty; choose an observable status: "+s["selector"])
                    return (visible,text)
                if not loc.is_visible():raise ValueError("Element not visible: "+s["selector"])
                if s["action"] in ("changed_text","unchanged_text"):return loc.inner_text()
                return loc.evaluate("""el=>{
                  if(!(el instanceof HTMLCanvasElement)||el.width*el.height>4000000)throw Error('Unsupported canvas');
                  const c=el.getContext('2d');if(!c)throw Error('Requires 2D context');
                  const a=new Uint32Array(c.getImageData(0,0,el.width,el.height).data.buffer);
                  let h=0,drawn=false;for(let i=0;i<a.length;i++){h=(Math.imul(h,31)+a[i])|0;if(a[i]!=a[0])drawn=true}
                  return [h,drawn]}""")
            steps=case["steps"]
            visual=case.get("visual") is True
            frames=[]
            started=time.monotonic()
            # Observe every planned coordinate in every frame, including before placement.
            # Canvas coordinates are CSS-relative in the plan, backing-store pixels here.
            def measurements():
                out=[]
                for idx,step in enumerate(steps,2):
                    if step["action"]!="click" or step.get("x",-1)<0:continue
                    try:
                        loc=locate(step)
                        if loc.count()!=1 or not loc.is_visible():continue
                        reading=loc.evaluate("""(el,[x,y])=>{
                            if(!(el instanceof HTMLCanvasElement)||el.width*el.height>4000000)return null;
                            const style=getComputedStyle(el);
                            const l=parseFloat(style.paddingLeft)||0,t=parseFloat(style.paddingTop)||0;
                            const w=el.clientWidth-l-(parseFloat(style.paddingRight)||0);
                            const h=el.clientHeight-t-(parseFloat(style.paddingBottom)||0);
                            if(!w||!h||style.transform!=='none')return null;
                            const px=Math.floor((x-l)*el.width/w),py=Math.floor((y-t)*el.height/h);
                            if(px<2||py<2||px+2>=el.width||py+2>=el.height)return null;
                            const ctx=el.getContext('2d');if(!ctx)return null;
                            const data=ctx.getImageData(px-2,py-2,5,5).data;
                            const channels=[[],[],[]];
                            for(let i=0;i<data.length;i+=4){
                                if(data[i+3]!==255)return null;
                                for(let c=0;c<3;c++)channels[c].push(data[i+c]);
                            }
                            const rgb=channels.map(a=>a.sort((a,b)=>a-b)[12]);
                            let coherent=0;
                            for(let i=0;i<data.length;i+=4){
                                if(rgb.every((v,c)=>Math.abs(v-data[i+c])<=12))coherent++;
                            }
                            return {rgb,coherent,px,py,width:el.width,height:el.height};
                        }""",[step["x"],step["y"]],timeout=400)
                        if reading:out.append(dict(anchor=idx,selector=step["selector"],x=step["x"],y=step["y"],**reading))
                    except Exception:
                        # Unsupported/tainted canvas or absent dynamic control is not a product failure.
                        continue
                return out
            def dom_snapshot():
                """Bounded browser facts; no input values or model-generated JS."""
                try:
                    return page.evaluate("""() => Array.from(document.querySelectorAll(
                        'button,input,select,textarea,[role],canvas,[id],[aria-live],output')).slice(0,20).map((el,i)=>{
                        const r=el.getBoundingClientRect(),s=getComputedStyle(el);
                        return {key:el.tagName+':'+(el.id||i),tag:el.tagName,
                            label:el.tagName==='BUTTON'?(el.innerText||'').slice(0,70):'',
                            status_text:(!el.closest('input,textarea,select,[contenteditable]') &&
                              (el.matches('[role="status"],[role="alert"],[aria-live],output') ||
                               (el.id && el.children.length===0 && el.tagName!=='CANVAS')))
                              ?(el.innerText||'').trim().slice(0,240):'',
                            visible:!!el.getClientRects().length&&s.visibility!=='hidden'&&s.display!=='none',
                            rect:[r.x,r.y,r.width,r.height].map(n=>Math.round(n*10)/10),
                            color:s.color,background:s.backgroundColor,disabled:!!el.disabled};
                    })""")
                except Exception:return []
            def capture(action,pre_click=None):
                raw=page.screenshot(type="jpeg",quality=65,timeout=3000)
                if len(raw)>200000:raise ValueError("Frame too large")
                image=base64.b64encode(raw).decode()
                frames.append(dict(number=len(frames)+1,ms=round(1000*(time.monotonic()-started)),
                                   action=action,changed=bool(frames and frames[-1]["image"]!=image),image=image,
                                   pixel_samples=measurements(),dom_snapshot=dom_snapshot(),pre_click=pre_click,**sim.stamp()))
            if visual:
                if not 1<=len(steps)<=5:raise ValueError("Invalid visual sequence")
                capture("start")
            # Legacy scenarios compare to the fresh page. An explicit reference
            # is sampled immediately before the named, earlier action instead.
            before={}
            anchors={}
            diagnostic={}
            diagnostic_samples={}
            stable={}
            def observe_stability(index):
                for target,record in stable.items():
                    if target<=index or record["changed"]:continue
                    record["samples"]+=1
                    record["changed"]=sample(steps[target])!=before[target]
            actions=("click","key","fill","select","hover","advance","wait")
            for i,s in enumerate(steps):
                ref=s.get("before_step",0)
                if type(ref)!=int or ref<0 or (ref and (ref>i or s["action"] not in ("changed_canvas","changed_text","unchanged_canvas","unchanged_text")
                        or steps[ref-1]["action"] not in actions)):
                    raise qa_decision.TestError("Invalid change comparison reference")
                if s["action"] not in ("changed_canvas","changed_text","unchanged_canvas","unchanged_text"):continue
                if s["action"].startswith("unchanged_"):
                    if s.get("timeout_ms") or s.get("value") or not any(
                            x["action"] in actions and (x["action"]!="wait" or int(x["value"])>0)
                            for x in steps[max(0,ref-1):i]):
                        raise qa_decision.TestError("Stability needs an action or positive wait, no timeout or value")
                if ref:
                    anchors.setdefault(ref-1,[]).append(i)
                else:
                    before[i]=sample(s)
                    # Extra read-only evidence for old generated text checks.
                    # Never use this observation to pass the legacy assertion.
                    if s["action"]=="changed_text":
                        last=next((j for j in range(i-1,-1,-1) if steps[j]["action"] in actions[:-2]),None)
                        if last is not None:diagnostic.setdefault(last,[]).append(i)
            for i,s in enumerate(steps):
                if time.monotonic()>deadline:raise ValueError("Browser time budget exceeded")
                a=s["action"]; v=s.get("value","")
                step_start=time.monotonic()
                pre_click=None
                scroll_evidence=None
                event=dict(step=i+1,action=a,selector=s.get("selector",""),status="INCOMPLETE")
                row["trace"].append(event)
                for target in anchors.get(i,[]):
                    before[target]=sample(steps[target])
                for target in (list(before) if i==0 else anchors.get(i,[])):
                    if steps[target]["action"].startswith("unchanged_"):
                        stable[target]=dict(samples=1,changed=False)
                for target in diagnostic.get(i,[]):
                    try:
                        loc=locate(steps[target])
                        if loc.count()==1:
                            diagnostic_samples[target]=(i+1,sample(steps[target]))
                    except Exception:
                        # Diagnostics do not change the result of a legacy check.
                        pass
                if a=="manual":raise ValueError("Manual check required")
                if a in ("advance","wait"):
                    duration=qa_clock.duration(v) if a=="advance" else min(int(v),45000)
                    if a=="advance" and s.get("until_loss"):
                        qa_clock.observe_loss(page,sim,duration,event,lambda: observe_stability(i))
                    elif any(target>i for target in stable):
                        interval=max(100,(duration+19)//20)
                        while duration:
                            sim.check()
                            delta=min(interval,duration)
                            sim.advance(delta)
                            duration-=delta
                            observe_stability(i)
                    else:sim.advance(duration)
                elif a=="key":page.keyboard.press(v)
                elif a=="fill":locate(s).fill(v)
                elif a=="select":locate(s).select_option(value=v)
                elif a=="hover":locate(s).hover()
                elif a=="scroll":
                    if not visual or s.get("label") or s.get("value") or s.get("timeout_ms") or s.get("x",-1)!=-1 or s.get("y",-1)!=-1:
                        raise ValueError("Scroll requires a visual case and only a selector")
                    loc=locate(s)
                    if loc.count()!=1 or not loc.is_visible():
                        raise ValueError("Scroll target must be unique and visible")
                    loc.evaluate("el=>el.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'})")
                    sim.advance(80)
                    scroll_evidence=loc.evaluate("""el=>{
                        const r=el.getBoundingClientRect(),s=getComputedStyle(el);
                        const children=[];
                        let truncated=false;
                        const nodes=el.querySelectorAll('article,li,[class],div');
                        for(let i=0;i<nodes.length;i++){
                            if(i>=160){truncated=true;break}
                            const n=nodes[i], c=getComputedStyle(n);
                            if(!n.getClientRects().length || c.visibility!=='visible')continue;
                            const cls=(n.getAttribute('class')||'').slice(0,64);
                            if(!n.matches('article,li') && !/card|member|step|indicator|tile/i.test(cls)
                                && c.borderTopStyle==='none' && c.boxShadow==='none')continue;
                            if(children.length>=12){truncated=true;break}
                            children.push([i,n.localName,cls,c.borderTop.slice(0,80),c.boxShadow.slice(0,110)]);
                        }
                        return {section:el.matches('section'),children,truncated,
                            rect:[r.x,r.y,r.width,r.height].map(n=>Math.round(n*10)/10),
                            in_viewport:r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth,
                            border:['Top','Right','Bottom','Left'].map(side=>({
                                width:s['border'+side+'Width'],style:s['border'+side+'Style'],
                                color:s['border'+side+'Color']})),
                            box_shadow:s.boxShadow.slice(0,200)};
                    }""")
                    if not scroll_evidence["in_viewport"]:
                        raise ValueError("Scroll target did not enter viewport")
                    scroll_evidence["selector"]=s["selector"]
                elif a=="click":
                    pos=dict(x=s["x"],y=s["y"]) if s.get("x",-1)>=0 else None
                    loc=locate(s)
                    if visual and pos is not None:
                        # Normal pointer arrival is not the click's effect. Allow a frame
                        # to render the hover state before measuring the precondition.
                        loc.hover(position=pos)
                        sim.advance(80)
                        pre_click=dict(pixel_samples=measurements(),dom_snapshot=dom_snapshot())
                    loc.click(position=pos,timeout=3000 if not visual and pos is None else 1200)
                    if visual and pos is not None:sim.advance(80)
                else:
                    until=min(deadline,time.monotonic()+max(0,min(s.get("timeout_ms",0),45000))/1000)
                    remaining=max(0,min(s.get("timeout_ms",0),45000))
                    if not sim.planned:page.wait_for_timeout(100)
                    loc=locate(s)
                    while True:
                        matched=loc.count()
                        event["matched"]=matched
                        present=matched>0
                        if a in qa_decision.COLLECTION_ACTIONS:
                            ok,actual=collection_assertion(loc, a, v, matched, event, deadline, s.get("operator","equals"))
                            visible=False
                        else:
                            if matched>1:
                                raise qa_decision.TestError(f"{a} requires one match, found {matched}: {s['selector']}")
                            visible=present and loc.is_visible()
                            ok=visible
                            actual="visible" if visible else "hidden" if present else "missing"
                        if a not in qa_decision.COLLECTION_ACTIONS and (visible or (a=="unchanged_text" and s.get("include_hidden") and present)):
                            if a in ("text","exact_text"):
                                actual=loc.inner_text()
                                if a=="exact_text":ok=actual.strip()==v.strip()
                                else:
                                    pattern=(r"(?<!\d)" if v[:1].isdigit() else "")+re.escape(v)+(r"(?!\d)" if v[-1:].isdigit() else "")
                                    ok=bool(re.search(pattern,actual))
                            elif a=="value":
                                actual=loc.input_value() if loc.evaluate("e=>e.tagName")!="SELECT" else loc.evaluate("e=>e.value")
                                ok=v==actual
                            elif a in ("enabled","disabled","checked"):
                                actual=str(loc.is_checked() if a=="checked" else loc.is_enabled())
                                ok=actual==("False" if a=="disabled" else "True")
                            elif a=="rect":
                                import operator
                                match=re.fullmatch(r"(x|y|width|height)(>=|<=|=|>|<)(-?\d{1,5}(?:\.\d{1,3})?)",v)
                                if not match:raise qa_decision.TestError("Invalid geometry assertion")
                                field,op,expected=match.groups()
                                number=loc.evaluate("(el,p)=>el.getBoundingClientRect()[p]",field)
                                compare={">=":operator.ge,"<=":operator.le,">":operator.gt,"<":operator.lt,
                                         "=":lambda a,b:abs(a-b)<=0.5}
                                ok=compare[op](number,float(expected))
                                actual=f"{number:.3f}"
                            elif a=="drawn":
                                ok=sample(s)[1];actual="drawn" if ok else "uniform"
                            elif a in ("changed_canvas","changed_text","unchanged_canvas","unchanged_text"):
                                now=sample(s);ok=now!=before[i]
                                event["before_step"]=s.get("before_step",0)
                                if i in diagnostic_samples:
                                    anchor,previous=diagnostic_samples[i]
                                    event["action_comparison"]=dict(before_step=anchor,changed=now!=previous,
                                                                    fresh_page_changed=ok)
                                if i in stable:
                                    ok=not (ok or stable[i]["changed"])
                                    event.update(samples=stable[i]["samples"]+1,changed=not ok)
                                    if a=="unchanged_text":
                                        event["sampled_text"]=(now[1] if s.get("include_hidden") else now)[:240]
                                    if a=="unchanged_text" and s.get("include_hidden"):
                                        event.update(source="DOM text and visibility",visible=now[0])
                                    actual="unchanged" if ok else "changed"
                                else:actual=now if a=="changed_text" else ("changed" if ok else "unchanged")
                            elif a!="visible":raise ValueError("Unsupported assertion")
                        event["observed"]=actual[:160]
                        if ok:break
                        if sim.planned:sim.check()
                        if (remaining<=0 if sim.planned else time.monotonic()>=until):
                            raise AssertionError(f'{a} {s["selector"]} expected {v or a}, observed {actual[:100]}'
                                                 +(f' (operator={s["operator"]})' if a=="css" and s.get("operator") else ""))
                        if sim.planned:
                            delta=min(100,remaining)
                            sim.advance(delta)
                            remaining-=delta
                        else:page.wait_for_timeout(100)
                if a in actions[:-2]:observe_stability(i)
                event.update(status="OK",ms=round(1000*(time.monotonic()-step_start)),**sim.stamp())
                if visual:
                    capture(s,pre_click)
                    if scroll_evidence is not None:
                        frames[-1]["scroll_evidence"]=scroll_evidence
            if case.get("explore"):
                page.wait_for_timeout(120)
                row["controls"]=page.evaluate("""()=>Array.from(document.querySelectorAll('button,input,select,[role],canvas,[id]')).filter(e=>e.getClientRects().length).slice(0,30).map(e=>({tag:e.tagName,id:e.id.slice(0,64),type:e.type||'',caption:(e.innerText||'').slice(0,80),disabled:!!e.disabled,width:e.clientWidth,height:e.clientHeight}))""")
                if case.get("pixel"):
                    probe=case["pixel"]
                    row["pixel"]=locate(probe).evaluate("""(el,[x,y])=>{
                        if(!(el instanceof HTMLCanvasElement)||x>=el.width||y>=el.height)throw Error('Pixel out of bounds');
                        return Array.from(el.getContext('2d').getImageData(x,y,1,1).data)
                    }""",[probe["x"],probe["y"]])
                row.update(status="OBSERVED",detail="Exploration only",console=errors[:4])
                continue
            if errors or page.url!=url:raise AssertionError(str(errors[:1]) or "Navigation")
            if visual and layout in ("desktop","phone"):
                row["layout"]=page.evaluate("""() => ({
                    width:screen.width, viewport:innerWidth, height:innerHeight,
                    contentWidth:document.documentElement.scrollWidth,
                    missingAlt:document.querySelectorAll('img:not([alt])').length,
                    missingLang:!document.documentElement.lang,
                    unnamedControls:[...document.querySelectorAll('button,a[href],input:not([type=hidden]),select,textarea')]
                      .filter(e=>e.getClientRects().length && !((e.innerText||'').trim() || e.ariaLabel ||
                        e.getAttribute('aria-labelledby') || e.labels?.length || e.title ||
                        e.querySelector('img[alt]') || (e.type==='submit' && e.value))).length
                })""")
            if visual:row.update(status="CAPTURED",frames=frames,detail="Visual sequence")
            else:row.update(status="PASS",detail="Browser assertions passed")
        except AssertionError as exc:
            row.update(status="FAIL",detail=str(exc)[:220],failure_kind="assertion")
        except Exception as exc:
            detail=str(exc)
            if "Locator.click" in detail and len(detail)>220:
                lines=[line.strip() for line in detail.splitlines()
                       if "intercepts pointer" in line or "element is not" in line]
                detail=detail[:72]+" ... "+(lines[-1] if lines else detail[-140:])[:140]
            row.update(detail=detail[:220])
            row["failure_kind"]=("test" if isinstance(exc,qa_decision.TestError) else
                "inconclusive" if isinstance(exc,qa_decision.EvidenceGap) else
                "infrastructure" if context is None else qa_decision.kind(row))
        finally:
            try:
                if sim is not None:
                    row.update(sim.stamp())
                    if event:event.update(sim.stamp())
                row["elapsed_ms"]=round(1000*(time.monotonic()-begin))
                if event and event["status"]=="INCOMPLETE":
                    event.update(status=row["status"],ms=round(1000*(time.monotonic()-step_start)))
                if page and not case.get("visual") and row["status"] not in ("PASS","OBSERVED") and captures<2:
                    captures+=1
                    raw=page.screenshot(type="jpeg",quality=55,timeout=1400)
                    if len(raw)<=150000:row["failure_image"]=base64.b64encode(raw).decode()
                row["visible_text"]=page.locator("body").inner_text(timeout=500)[:360]
            except Exception:
                pass
            if context is not None:
                try:context.close()
                except Exception:pass
    return rows


def test_project(pw, files, game=False, entry=None, cases=None):
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM_BIN", "/usr/bin/chromium"),
        args=["--disable-dev-shm-usage", "--disable-background-networking"],
    )
    try:
        ctx = browser.new_context(
            service_workers="block",
            accept_downloads=False,
            viewport={"width": 960, "height": 600},
        )
        errors = []
        page = ctx.new_page()
        if not entry:
            # Parse a classic script with V8, without executing the project.
            session = ctx.new_cdp_session(page)
            session.send("Runtime.enable")
            failure = session.send(
                "Runtime.compileScript",
                {
                    "expression": files["app.js"],
                    "sourceURL": "app.js",
                    "persistScript": False,
                },
            ).get("exceptionDetails")
            session.detach()
            if failure:
                line = failure.get("lineNumber", 0)
                col = failure.get("columnNumber", 0)
                msg = (
                    failure.get("exception", {}).get("description")
                    or failure.get("text", "Syntax error")
                ).splitlines()[0][:180]
                lines = files["app.js"].split("\n")
                excerpt = (
                    lines[line][max(0, col - 85) : col + 85] if line < len(lines) else ""
                )
                return dict(
                    issues=[f"app.js:{line+1}:{col+1} {msg} near {excerpt}"],
                    syntax=msg,
                    image="",
                    after="",
                )
        page.set_default_timeout(3200)
        page.on(
            "pageerror",
            lambda e: errors.append(str(e)[:320]) if len(errors) < 6 else None,
        )
        page.on("dialog", lambda d: d.dismiss())

        def classic_route(r):
            for name, mime in [
                ("index.html", "text/html"),
                ("style.css", "text/css"),
                ("app.js", "application/javascript"),
            ]:
                if (
                    r.request.url == "https://preview.invalid/" + name
                    and r.request.method == "GET"
                ):
                    return r.fulfill(
                        content_type=mime + "; charset=utf-8", body=files[name]
                    )
            r.abort()

        entry_url = "https://preview.invalid/" + (entry or "index.html")
        if entry:
            from urllib.parse import unquote
            received = set()
            def issue(msg):
                if len(errors)<8 and msg not in errors:
                    errors.append(msg[:250])
            page.on("console",lambda msg:issue(msg.text) if msg.type=="error" else None)
            def route(r):
                req=r.request
                url=urlsplit(req.url)
                path=unquote(url.path[1:])
                if (url.scheme!="https" or url.netloc!="preview.invalid" or req.method!="GET"
                        or path not in files or any(p in ("",".","..") for p in path.split("/"))):
                    issue("Missing or blocked resource: "+req.url.split("?")[0])
                    return r.abort()
                item=files[path]
                received.add(path)
                return r.fulfill(content_type=item["mime"],body=base64.b64decode(item["data"],validate=True))
        else:
            route=classic_route
        ctx.route("**/*",route)
        page.goto(entry_url, wait_until="load")
        page.wait_for_timeout(650)
        if not page.evaluate(
            """() => !!(document.body.innerText.trim() || document.querySelector('canvas,svg,img,input'))"""
        ):
            errors.append("Empty page after startup")
        shot = page.screenshot(type="jpeg", quality=78)
        # Visual QA may run without a browser suite. Snapshot controls before
        # any startup probes can change the state depicted in the screenshot.
        controls = page.evaluate("""() => Array.from(document.querySelectorAll('button,canvas,input,select,textarea,a[id]'))
          .filter(e=>e.getClientRects().length && getComputedStyle(e).visibility==='visible')
          .slice(0,32).map(e=>({tag:e.tagName,id:e.id.slice(0,80),
            text:e.tagName==='BUTTON' ? e.innerText.slice(0,160) : ''}))""") if entry and not cases else []

        def overlaps():
            return page.evaluate("""() => {
              const nodes=[...document.body.querySelectorAll('*')].filter(e=>e.childElementCount===0&&e.innerText?.trim()&&getComputedStyle(e).visibility==='visible'&&getComputedStyle(e).opacity!=='0').slice(0,100);
              for(const [i,n] of nodes.entries())for(const m of nodes.slice(i+1)){
                let a=n.getBoundingClientRect(),b=m.getBoundingClientRect();
                if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>10 && Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>5)
                  return 'Overlapping labels: '+n.innerText.slice(0,40)+' / '+m.innerText.slice(0,40)
              }return ''
            }""")

        if game:
            issue = overlaps()
            if issue:
                errors.append(issue)
            page.keyboard.press("Space")
            page.wait_for_timeout(350)
            page.keyboard.down("ArrowRight")
            page.wait_for_timeout(280)
            page.keyboard.up("ArrowRight")
            page.wait_for_timeout(170)
            after = page.screenshot(type="jpeg", quality=78)
            if after == shot:
                errors.append("No visual change after Space and ArrowRight")
            if not page.locator("canvas").count():
                errors.append("Canvas missing")
            else:
                canvas = page.locator("canvas").first
                if not canvas.is_visible():
                    errors.append("Canvas hidden after Space")
                else:
                    first = canvas.screenshot()
                    page.wait_for_timeout(320)
                    if first == canvas.screenshot():
                        errors.append(
                            "Canvas stayed static after start. Check the game loop."
                        )
            issue = overlaps()
            if issue and issue not in errors:
                errors.append(issue)
            if game == "lives" and not errors:
                issue = three_lives(page)
                if issue:
                    errors.append(issue)
        else:
            for key in (() if cases else ("Enter", "ArrowRight", "ArrowDown", "Space")):
                page.keyboard.press(key)
                page.wait_for_timeout(120)
            page.wait_for_timeout(300)
            after = None
        if page.url != entry_url:
            errors.append("Unexpected navigation")
        return {
            "observed": page.evaluate("""() => Array.from(document.querySelectorAll('[id],button,canvas,[role]')).filter(e=>e.getClientRects().length).slice(0,32).map(e=>({tag:e.tagName,id:e.id.slice(0,80),text:(e.innerText||'').slice(0,160)}))""") if cases else controls,
            "qa_results": run_cases(browser,route,entry_url,cases) if cases and not errors else [],
            "after": base64.b64encode(after).decode() if after else "",
            "issues": errors[:6],
            "resources": sorted(received)[:64] if entry else [],
            "image": base64.b64encode(shot).decode(),
        }
    finally:
        browser.close()


def python_tests(pw, files):
    root = Path(os.environ.get("PYODIDE_ROOT", "/opt/pyodide"))
    origin = "https://runtime.invalid/"
    assets = {
        "pyodide.js": "text/javascript",
        "pyodide.asm.js": "text/javascript",
        "pyodide.asm.wasm": "application/wasm",
        "pyodide-lock.json": "application/json",
        "python_stdlib.zip": "application/zip",
    }

    def route(r):
        if r.request.url == origin:
            return r.fulfill(
                content_type="text/html", body='<script src="/pyodide.js"></script>'
            )
        for name, mime in assets.items():
            if r.request.url == origin + name:
                return r.fulfill(content_type=mime, path=str(root / name))
        r.abort()

    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM_BIN", "/usr/bin/chromium"),
        args=["--disable-dev-shm-usage", "--disable-background-networking"],
    )
    try:
        ctx = browser.new_context(service_workers="block", accept_downloads=False)
        ctx.route("**/*", route)
        page = ctx.new_page()
        page.goto(origin, timeout=5000)
        runner = """import unittest, io, contextlib, sys, json, traceback
sys.path.insert(0, '/work')
output=io.StringIO()
ok=False
count=0
with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output):
    try:
        for name in ('main.py','test_main.py'):
            with open('/work/'+name) as f: compile(f.read(),name,'exec')
        import test_main
        suite=unittest.defaultTestLoader.loadTestsFromModule(test_main)
        result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
        count=result.testsRun-len(result.skipped)
        ok=result.wasSuccessful() and count>0
        if not count:print('At least one runnable unittest is required')
    except BaseException:traceback.print_exc()
json.dumps(dict(ok=ok,count=count,text=output.getvalue()[-3000:]))"""
        raw = page.evaluate(
            """async ({files,runner})=>{
          const py=await loadPyodide({indexURL:location.origin+'/'});
          py.FS.mkdir('/work');
          for(const name of ['main.py','test_main.py'])py.FS.writeFile('/work/'+name,files[name]);
          return py.runPython(runner)
        }""",
            dict(files=files, runner=runner),
        )
        value = json.loads(raw)
        output = str(value["text"])[-3000:]
        return dict(
            issues=(
                []
                if value["ok"] is True and value["count"] > 0
                else ["Python tests failed: " + output[-1100:]]
            ),
            test_output=output,
            tests=int(value["count"]),
        )
    finally:
        browser.close()


def render(job):
    from playwright.sync_api import sync_playwright

    info = json.loads((job / "input.json").read_text())
    if "project" in info:
        with sync_playwright() as pw:
            if info.get("entry"):
                return test_project(pw,info["project"],info.get("game",False),info["entry"],info.get("cases"))
            if "main.py" in info["project"]:
                return python_tests(pw, info["project"])
            return test_project(pw, info["project"], info.get("game", False),cases=info.get("cases"))
    url = info["url"]
    origin = urlsplit(url)
    first = True
    count = 0
    deadline = time.monotonic() + 22
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_BIN", "/usr/bin/chromium"),
            args=["--disable-background-networking", "--disable-dev-shm-usage"],
        )
        ctx = browser.new_context(service_workers="block", accept_downloads=False)
        page = ctx.new_page()

        def route(r):
            nonlocal count, first
            q = r.request
            if first and q.resource_type == "document":
                first = False
                return r.fulfill(
                    status=200,
                    content_type="text/html; charset=utf-8",
                    body=info["html"],
                )
            u = urlsplit(q.url)
            if (
                q.method != "GET"
                or q.resource_type not in ("script", "xhr", "fetch")
                or (u.scheme, u.netloc) != (origin.scheme, origin.netloc)
                or count >= 16
                or time.monotonic() > deadline
            ):
                return r.abort()
            count += 1
            reply = job / f"{count}.reply"
            send(job / f"{count}.ask", dict(url=q.url, kind=q.resource_type))
            while not reply.exists() and time.monotonic() < deadline:
                time.sleep(0.03)
            if not reply.exists():
                return r.abort()
            data = json.loads(reply.read_text())
            if not data:
                return r.abort()
            return r.fulfill(
                status=200,
                content_type=data["type"],
                body=base64.b64decode(data["data"]),
            )

        ctx.route("**/*", route)
        page.goto(url, wait_until="domcontentloaded", timeout=22000)
        page.wait_for_timeout(1800)
        page.evaluate(
            "document.querySelectorAll('nav,footer,aside,form,script,style,#comments,.comments').forEach(e=>e.remove())"
        )
        text = page.evaluate(
            """() => (document.querySelector('[itemprop="articleBody"],.entry-content,article,main')||document.body).innerText.slice(0,100000)"""
        )
        browser.close()
        return text.strip()


def serve():
    while True:
        send(ROOT / "heartbeat.json", time.time())
        for path in ROOT.glob("*/input.json"):
            job = path.parent
            if job.is_symlink() or (job / "output.json").exists() or not path.exists():
                continue
            try:
                subprocess.run(
                    [sys.executable, __file__, str(job)], timeout=90, check=True
                )
            except Exception:
                if job.exists():
                    send(job / "output.json", {"error": "Renderer timed out or failed"})
        time.sleep(0.25)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        serve()
    else:
        job = Path(sys.argv[1])
        try:
            send(job / "output.json", dict(text=render(job)))
        except Exception as exc:
            send(
                job / "output.json",
                dict(error=type(exc).__name__ + ": " + str(exc)[:160]),
            )
