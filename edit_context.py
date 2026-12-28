"""Static references are advisory and never extend writable read ranges."""
import re
from pathlib import Path

SOURCE={".py",".js",".jsx",".ts",".tsx",".mjs",".cjs",".html"}
NAME=r"[A-Za-z_$][\w$]*"
DEF=re.compile(rf"^\s*(?:(?:export|default|async|static|public|private|protected)\s+)*(?:(?:function\s*\*?|def)\s+({NAME})\s*\(|(?:const|var|let)\s+({NAME})\s*=\s*(?:async\s+)?(?:function|[^;]*=>)|({NAME})\s*\([^;]*\)\s*\{{)")
CALL=re.compile(rf"(?<![\w$])({NAME})\s*(?:\?\.)?\s*\(")
SKIP={"for","while","if","switch","catch","with","return","super","constructor"}


def definition(line):
    m=DEF.match(line)
    name=next((x for x in m.groups() if x),None) if m else None
    return None if name in SKIP else name


def sources(root,paths,target):
    for path in paths:
        if Path(path).suffix.lower() not in SOURCE:continue
        node=target(root,path)
        if node.is_symlink() or not node.is_file():continue
        yield path,node.read_bytes().decode("utf8",errors="replace").splitlines()


def changed(diff):
    # Both sides of a deletion matter. Resolve affected hunks in the edited source.
    path=None
    for line in diff.splitlines():
        if line.startswith("+++ new/"):path=line[8:]
        elif line.startswith("@@ ") and path:
            m=re.search(r"\+(\d+)(?:,(\d+))?",line)
            if m:yield path,int(m[1]),int(m[2] or 1)


def impact(root,paths,target,reads=(),diff=""):
    files=dict(sources(root,paths,target))
    names=set()
    if diff:
        for path,start,n in changed(diff):
            lines=files.get(path,[])
            for text in reversed(lines[:max(0,start-1)]):
                if name:=definition(text):
                    names.add(name)
                    break
            for text in lines[max(0,start-1):start+n]:
                if name:=definition(text):names.add(name)
        for text in diff.splitlines():
            if text.startswith("-") and (name:=definition(text[1:])):names.add(name)
    else:
        for read in reads:
            for line in read["text"].splitlines():
                if name:=definition(line):names.add(name)
    if not names:return {}
    refs={}
    for path,lines in files.items():
        parent=""
        for no,line in enumerate(lines,1):
            decl=definition(line)
            if decl:parent=decl
            for m in CALL.finditer(line):
                name=m[1]
                if name not in names:continue
                if decl==name:
                    decl=None
                    continue
                refs.setdefault(name,[]).append((path,no,parent,line.strip()[:120]))
    # Include sibling render paths (draw/drawTowers) even without a direct call.
    if any(n.lower().startswith(("draw","render")) for n in names):
        for path,lines in files.items():
            for i,line in enumerate(lines,1):
                name=definition(line)
                if name and name.lower().startswith(("draw","render")) and name not in names:
                    refs.setdefault("related rendering",[]).append((path,i,name,line.strip()[:120]))
    entries=[(key,*ref) for key,items in refs.items() for ref in items]
    seen={r["path"] for r in reads}
    entries.sort(key=lambda x:(x[1] in seen,x[1],x[2]))
    return dict(total=len(entries),omitted=max(0,len(entries)-20),references=entries[:20],
                note="Static hints: symbol, file, line, nearest definition, source. Verify callers and related rendering. Read before editing.")


def range_reason(edit,windows):
    visible=", ".join(f"{r['first']}-{r['last']}" for r in windows) or "none; read this file first"
    return f"{edit.path} requires a valid visible interval. Rejected {edit.first}-{edit.last}. Allowed: {visible}. Use one interval only."


def range_failure(t,reason):
    if not any(s in reason for s in ("Invalid line edit:","Invalid or unread line range",
            "requires a valid visible interval","Range correction failed","Overlapping line edits")):
        return 0
    t["range_failures"]=t.get("range_failures",0)+1
    return t["range_failures"]
