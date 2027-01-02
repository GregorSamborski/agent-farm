"""One active module test per stage; approval and observed results are distinct.

The server owns this bounded ledger in the ticket checkpoint. Test programs are
only executed by qa_lab's offline harness. Changing the staged source invalidates
approval, not a previously verified test requirement.
"""
import json
from hashlib import sha256
import recovery

LIMIT=10
REJECTED_LIMIT=48
OPEN=("PENDING_REVIEW","APPROVED","RUNNING","MEASURED","UNVERIFIED","VERIFIED_FAIL")


def fingerprint(body):
    return sha256(body.encode()).hexdigest()


def scope_key(ticket,head):
    return fingerprint(json.dumps([head,ticket["task"],ticket["check"],ticket.get("user_contract"),ticket.get("directive")],ensure_ascii=False,sort_keys=True))


def outstanding(ticket,head):
    suite=ticket.get("module_suite")
    if isinstance(suite,dict) and suite.get("key")==scope_key(ticket,head) and not ticket.get("module_test"):
        return suite
    ledger=ticket.get("module_queue")
    if isinstance(ledger,dict) and ledger.get("key")==scope_key(ticket,head):
        return active(ledger)
    return None


def for_ticket(ticket,head):
    key=scope_key(ticket,head)
    queue=ticket.get("module_queue")
    if not isinstance(queue,dict) or queue.get("key")!=key:
        queue={"key":key,"tests":[],"rejected":[]}
        ticket["module_queue"]=queue
    return queue


def active(queue):
    return next((row for row in reversed(queue["tests"]) if row["status"] in OPEN),None)


def disputed(queue):
    return [r for r in queue["tests"] if r["status"]=="DISPUTED"]


def rejected(queue,body,revision):
    fid=fingerprint(body)
    old=next((r for r in queue["tests"] if r["status"] in ("DISPUTED","SUPERSEDED") and r["id"]==fid),None)
    if old:return dict(reason=old["dispute"]["reason"])
    return next((row for row in reversed(queue["rejected"])
                 if row["id"]==fid and row["revision"]==revision),None)


def submit(queue,body,purpose,author,revision):
    if active(queue):raise ValueError("An existing module test requires a decision")
    if rejected(queue,body,revision):raise ValueError("Identical rejected module test")
    row=dict(id=fingerprint(body),body=body,purpose=purpose,author=author,
             revision=revision,status="PENDING_REVIEW",required=False)
    queue["tests"].append(row)
    # Never evict a protected proof or dispute to make room for a new draft.
    removable=[r for r in queue["tests"] if r["status"]=="REJECTED" and not r.get("protected")]
    for old in removable[:max(0,len(queue["tests"])-LIMIT)]:queue["tests"].remove(old)
    return row


def prepare(row,revision,owner):
    review=row.get("approval",{})
    if row["revision"]!=revision:
        # Keep the last measured result from a different proposal for diagnosis.
        if "baseline" in row or "candidate" in row:
            row["previous_result"]={k:row[k] for k in ("revision","status","baseline","candidate","result_reason") if k in row}
        row["revision"]=revision
        for k in ("approval","baseline","candidate","result_reason","failure_phase"):
            row.pop(k,None)
        row["status"]="PENDING_REVIEW"
    elif review.get("reviewer") in (owner,row["author"]):
        row.pop("approval",None)
        row["status"]="PENDING_REVIEW"
    return row


def approve(row,reviewer,reason,owner):
    if reviewer in (row["author"],owner):raise ValueError("Test approval must be independent")
    row["approval"]=dict(reviewer=reviewer,reason=recovery.clean(reason)[:450],revision=row["revision"])
    row.update(status="APPROVED",required=True)


def approved(row,owner):
    review=row.get("approval",{})
    return (review.get("revision")==row["revision"] and bool(review.get("reviewer")) and
            review["reviewer"] not in (owner,row["author"]))


def begin(row):
    if "baseline" in row or "candidate" in row:
        row["previous_result"]={k:row[k] for k in ("revision","status","baseline","candidate","result_reason") if k in row}
    for k in ("baseline","candidate","failure_phase","result_reason"):
        row.pop(k,None)
    row["status"]="RUNNING"


def record_rows(row,side,rows):
    # parse_observations already bounds the JSON payload to 12000 chars, unique
    # primitive rows. Redact exported values; use the original rows for verdicts.
    row[side]=recovery.scrub(rows)


def reject(queue,row,phase,reason):
    row.update(status="REJECTED",required=False,failure_phase=phase,result_reason=reason)
    queue["rejected"].append(dict(id=row["id"],revision=row["revision"],phase=phase,reason=reason))
    del queue["rejected"][:-REJECTED_LIMIT]


def unverified(row,phase,reason):
    row.update(status="UNVERIFIED",failure_phase=phase,result_reason=reason)


def verified(row,status,reviewer,reason,contract):
    row.update(status=status,reviewer=reviewer,result_reason=recovery.clean(reason)[:450],
               contract=contract,required=True,protected=True)
    row.pop("failure_phase",None)

def dispute(queue,row,reviewer,owner,reason,proof=None):
    """Quarantine an independently challenged, unaccepted test; retain its evidence."""
    if row not in queue["tests"] or row["status"] not in ("VERIFIED_PASS","UNVERIFIED"):
        raise ValueError("Only an unfinished test proof may be disputed")
    if not reviewer or reviewer in (owner,row["author"],row.get("reviewer"),row.get("approval",{}).get("reviewer")):
        raise ValueError("Dispute requires independent review")
    if not row.get("required"):raise ValueError("Dispute requires a previously approved test")
    row["dispute"]=dict(reviewer=reviewer,reason=recovery.clean(reason),previous_status=row["status"],revision=row["revision"])
    if proof:row["dispute"]["proof"]=proof
    row["status"]="DISPUTED"
    queue["rejected"].append(dict(id=row["id"],revision=row["revision"],phase="dispute",reason=reason))
    del queue["rejected"][:-REJECTED_LIMIT]


def supersede(queue,replacement,decisions,reviewer):
    """Close disputes only with independent adjudication and measured replacement."""
    if replacement not in queue["tests"] or replacement["status"]!="VERIFIED_PASS" or not replacement.get("protected"):
        raise ValueError("Replacement must be independently measured and verified")
    old=disputed(queue)
    if not old:return
    if not reviewer or reviewer in (replacement["author"],replacement.get("reviewer"),replacement.get("approval",{}).get("reviewer")):
        raise ValueError("Replacement adjudication must be independent")
    contracts={(r["id"],name):value for r in old for name,value in r.get("contract",{}).items()}
    keys=[(d["test_id"],d["old_name"]) for d in decisions]
    if len(keys)!=len(set(keys)) or set(keys)!=set(contracts):
        raise ValueError("Every prior observation requires exactly one decision")
    from qa_lab import same
    new=replacement.get("contract",{})
    for d,key in zip(decisions,keys):
        if d["decision"]=="retain" and (d["new_name"] not in new or not same(new[d["new_name"]],contracts[key])):
            raise ValueError("A retained observation changed expectation or is missing")
    for row in old:
        row.update(status="SUPERSEDED",required=False,superseded_by=replacement["id"],
                   resolution=dict(reviewer=reviewer,rows=[d for d in decisions if d["test_id"]==row["id"]]))
