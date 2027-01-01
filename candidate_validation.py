"""Parse generated JavaScript without executing workspace code."""
import os
import subprocess
import qa_baseline
import qa_semantics
import workspace_checkpoint as checkpoint


class ParserUnavailable(RuntimeError):
    pass


class InvalidJavaScript(ValueError):
    pass


def check_scripts(outputs):
    for path,source in outputs.items():
        ext=path.lower().rsplit(".",1)[-1]
        if ext not in ("js","mjs","cjs"):continue
        modes={"mjs":["module"],"cjs":["commonjs"],"js":["module","commonjs"]}[ext]
        reasons=[]
        for mode in modes:
            try:
                result=subprocess.run(["node","--check","--input-type="+mode,"-"],
                    input=source.encode(),stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                    cwd="/",env={"PATH":os.environ.get("PATH",os.defpath)},timeout=8)
            except (OSError,subprocess.TimeoutExpired) as exc:
                raise ParserUnavailable("JavaScript parser unavailable or timed out. Check Node.js in the worker.") from exc
            if result.returncode==0:break
            lines=result.stderr.decode(errors="replace").splitlines()
            error=next((x for x in lines if x.startswith("SyntaxError:")),None)
            if not error:raise ParserUnavailable("Node.js syntax check failed to run")
            reasons.append((lines[0][:40]+" "+error[:160]).replace("[stdin]",path))
        else:
            raise InvalidJavaScript("JavaScript syntax error in "+path+": "+reasons[0])


def rollback(state,t,head,reason):
    checkpoint.discard(state)
    for field in ("repair_pending","qa_strategy","final_recheck","restart_strategy"):
        t.pop(field,None)
    prior=t.get("syntax_rejections",{})
    count=1+(prior.get("count",0) if prior.get("head")==head else 0)
    t["syntax_rejections"]=dict(head=head,count=count)
    state["log"].append(f"JS syntax rejected · {count} · discarded staged changes · base {head[:10]} · {reason}")
    return count


def probe(state,t,head,cases,baseline):
    """Reuse an existing complete generated plan once per accepted head and suite."""
    if (not cases or not t.get("qa_candidate_plan") or t.get("operator_qa") or t.get("invalid_browser")
            or t.get("qa_gap") or t.get("module_test") or t.get("runtime_contract")
            or qa_semantics.suite_problem(cases,t)):return False
    key=qa_baseline.fingerprint([head,cases])
    if t.get("pre_edit_probe")==key:return False
    rows=baseline.before(cases)
    t["pre_edit_probe"]=key
    passed=len(rows)==len(cases) and all(r.get("status")=="PASS" for r in rows)
    state["log"].append("QA before edit · "+head[:10]+(" · baseline passed, rerunning acceptance unchanged" if passed else " · baseline incomplete or failing, continue development"))
    return passed
