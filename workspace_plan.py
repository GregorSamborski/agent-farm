"""One parser for the workspace preview, assignment and split guard."""
import re

MARKER=re.compile(r"^( *)([1-9]\d*)[.)]\s+(.+)$")


def parse(prompt):
    lines=prompt.expandtabs(4).splitlines()
    markers=[(i,m) for i,line in enumerate(lines) if (m:=MARKER.match(line.rstrip()))]
    if not markers:return None
    depth=min(len(m[1]) for _,m in markers)
    top=[(i,m) for i,m in markers if len(m[1])==depth]
    if len(top)<2:return None
    if len(top)>12:raise ValueError("Workspace lists support up to 12 items. Split this brief.")
    result=[]
    for n,(start,m) in enumerate(top,1):
        if int(m[2])!=n:raise ValueError("Number workspace tasks consecutively from 1.")
        end=top[n][0] if n<len(top) else len(lines)
        parts=[m[3].strip()]
        for index in range(start+1,end):
            line=lines[index]
            text=line.strip()
            if not text:continue
            if n==len(top) and len(line)-len(line.lstrip())<=depth and not re.match(r"[-*•]\s",text):
                # Unindented closing instructions remain in the full brief.
                if not lines[index-1].strip():break
            parts.append(text)
        task=" ".join(parts)
        if len(task)>450:raise ValueError(f"Workspace item {n} exceeds 450 characters. Split it into smaller tasks.")
        if task in result:raise ValueError(f"Duplicate workspace item {n}. Give each task a distinct title.")
        result.append(task)
    return result
