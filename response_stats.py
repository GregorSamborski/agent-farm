"""Payload-free diagnostics for workspace Ollama replies."""
import json

def collect(counts,msg):
    counts["parts"]=counts.get("parts",0)+1
    if not isinstance(msg,dict):return
    for name in ("content","thinking","reasoning","reasoning_content","tool_calls","images"):
        if name not in msg:continue
        value=msg[name]
        kinds=counts.setdefault("types",{})
        kind=type(value).__name__
        if name not in kinds or kind not in kinds[name].split("/"):
            kinds[name]=kinds[name]+"/"+kind if name in kinds else kind
        if isinstance(value,(str,list)):counts[name]=counts.get(name,0)+len(value)

def record(state,model,plan,attempt,args,response,out):
    if state is None:return
    msg=out.get("message")
    stats=getattr(response,"extensions",{}).get("farm_counts")
    streamed=stats is not None
    if not streamed:
        stats={}
        collect(stats,msg)
    text=msg.get("content") if isinstance(msg,dict) else None
    reason=out.get("done_reason")
    if reason not in ("stop","length","load","unload","tool_calls",None):reason="other"
    shape="missing" if "content" not in stats.get("types",{}) else "non-text"
    if isinstance(text,str) and text.strip():
        shape="text"
        if args.get("format"):
            try:shape="json:"+type(json.loads(text)).__name__
            except (ValueError,RecursionError):shape="invalid-json"
    elif isinstance(text,str) and shape!="missing":shape="whitespace" if text else "empty"
    calls=msg.get("tool_calls") if isinstance(msg,dict) else None
    if (isinstance(calls,list) and calls and shape in ("missing","empty","whitespace","non-text")
            and all(isinstance(c,dict) and isinstance(c.get("function"),dict)
                    and c["function"].get("name") for c in calls)):
        shape="tool_calls"
    row=dict(model=model,stage=str(plan),attempt=attempt+1,stream=streamed,http=response.status_code,
             reason=reason,shape=shape,think=args.get("think","default"),limit=args["options"]["num_predict"],
             **stats)
    for k in ("eval_count","prompt_eval_count"):
        if type(out.get(k)) is int:row[k]=out[k]
    history=state.setdefault("response_diagnostics",[])
    history.append(row)
    del history[:-200]
    if attempt or reason=="length" or shape in ("missing","non-text","empty","whitespace","invalid-json","tool_calls"):
        state.setdefault("log",[]).append(
            f"Reply · {model} · {plan} #{attempt+1} · {shape} · content={stats.get('content',0)} chars"
            f" · thinking={stats.get('thinking',0)} chars · tools={stats.get('tool_calls',0)}"
            f" · finish={reason} · out={row.get('eval_count','?')}/{row['limit']} · think={row['think']}")
