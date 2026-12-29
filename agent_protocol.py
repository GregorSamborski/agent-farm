"""Translate model output into existing validated worker requests. No dispatch here."""
from collections import Counter
import json
import re


def native(stage,calls):
    if stage not in ("ws_read","ws_tool") or not isinstance(calls,list) or not 1<=len(calls)<=8:
        raise ValueError("Unexpected call batch")
    reads=[]
    for call in calls:
        fn=call.get("function") if isinstance(call,dict) else None
        if not isinstance(fn,dict) or not isinstance(fn.get("name"),str):
            raise ValueError("Missing function")
        name=fn["name"]
        args=fn.get("arguments")
        if isinstance(args,str):args=json.loads(args)
        if not isinstance(args,dict):raise ValueError("Expected object arguments")
        if name in ("read","read_file","ws_read"):
            if name=="ws_read" and set(args)=={"reads"}:
                items=args["reads"]
            else:
                items=[args]
            if not isinstance(items,list) or not 1<=len(items)<=8:
                raise ValueError("Invalid read count")
            for item in items:
                if not isinstance(item,dict) or set(item)-{"path","find","query"} or ("find" in item and "query" in item):
                    raise ValueError("Invalid read fields")
                path=item.get("path")
                query=item.get("find",item.get("query",""))
                if not isinstance(path,str) or not path.strip() or len(path)>512 or not isinstance(query,str) or len(query)>120:
                    raise ValueError("Invalid read arguments")
                if "\\" in path or any(not part or part.startswith(".") for part in path.split("/")):
                    raise ValueError("Invalid path")
                reads.append(dict(path=path,find=query))
            continue
        if stage!="ws_tool" or len(calls)!=1 or name not in ("ws_tool","search","definition","references","tests","ready"):
            raise ValueError("Unknown tool")
        if name!="ws_tool":
            if "action" in args:raise ValueError("Conflicting action")
            args=dict(args,action=name)
        if args.get("action")=="read":
            return native(stage,[dict(function=dict(name="read",arguments={k:v for k,v in args.items() if k!="action"}))])
        from agent_tools import Action
        if set(args)-{"action","query"}:raise ValueError("Unexpected tool arguments")
        action=Action.model_validate(args,strict=True)
        if action.action in ("search","definition","references") and not action.query.strip():
            raise ValueError("Missing query")
        if action.action in ("tests","ready") and action.query:raise ValueError("Unexpected query")
        return action.model_dump_json()
    if stage=="ws_read" and 1<=len(reads)<=8:
        return json.dumps(dict(reads=reads))
    if stage=="ws_tool" and len(reads)==1:
        return json.dumps(dict(action="read",path=reads[0]["path"],query=reads[0]["find"]))
    raise ValueError("Invalid number of reads")


def catalog(data):
    context=data.get("context") or {}
    blueprint=context.get("blueprint",{}) if isinstance(context,dict) else {}
    nodes=(data.get("elements") or data.get("visible_controls") or data.get("baseline_controls")
           or data.get("controls") or (blueprint or {}).get("visible") or [])
    if not isinstance(nodes,list):return {}
    items=[]
    for node in nodes[:32]:
        if not isinstance(node,dict):continue
        tag=str(node.get("tag","")).lower()
        ident=node.get("id","")
        label=node.get("label") or node.get("text") or ""
        if not isinstance(label,str) or not isinstance(ident,str):continue
        items.append((tag,ident,label.strip() if tag=="button" else ""))
    ids=Counter(i for _,i,_ in items)
    labels=Counter(l for t,_,l in items if t=="button")
    result={}
    for tag,i,label in items:
        if tag not in ("button","canvas","input","select","textarea","a"):continue
        if i and ids[i]==1 and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]{0,78}",i):
            selector="#"+i
        elif tag=="button" and label and len(label)<=120 and labels[label]==1:
            selector="button"
        else:continue
        result["@"+str(len(result)+1)]=dict(tag=tag,selector=selector,label=label[:120])
    return result


def resolve(raw,controls):
    if not controls or "@" not in raw:return raw
    try:obj=json.loads(raw)
    except ValueError:return raw
    if not isinstance(obj,dict):return raw
    cases=obj.get("cases",[obj])
    if not isinstance(cases,list):return raw
    for case in cases:
        if not isinstance(case,dict) or not isinstance(case.get("steps"),list):continue
        for step in case["steps"]:
            if not isinstance(step,dict):continue
            ref=step.get("selector")
            if not isinstance(ref,str) or not ref.startswith("@"):continue
            if ref not in controls:raise ValueError("Unknown control ID")
            node=controls[ref]
            step["selector"]=node["selector"]
            if node["tag"]=="button" and step.get("action") in ("click","hover"):
                if step.get("label") and step["label"]!=node["label"]:raise ValueError("Control label conflict")
                if node["label"]:step["label"]=node["label"]
                for key in ("x","y"):step.pop(key,None)
            elif node["selector"]=="button":
                raise ValueError("Button label requires click or hover")
    return json.dumps(obj,ensure_ascii=False)
