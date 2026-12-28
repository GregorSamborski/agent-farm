"""Per-pass, bounded Tree-sitter symbol index and local dependency ranking."""
import hashlib
import json
import posixpath
import re
from collections import Counter,defaultdict

GRAMMARS={".py":"python",".js":"javascript",".jsx":"javascript",".cjs":"javascript",
          ".mjs":"javascript",".ts":"typescript",".tsx":"tsx"}
DEFS={"function_definition","class_definition","class_declaration","function_declaration",
      "generator_function_declaration","method_definition","type_alias_declaration",
      "interface_declaration","enum_declaration"}
STOP=set("this self that from the and for add update change implement code with file project use".split())


def tokens(text):
    text=re.sub(r"([a-z0-9])([A-Z])",r"\1 \2",text)
    parts=re.findall(r"[^\W_]{2,}",text.lower())
    return {p[:-1] if len(p)>4 and p.endswith("s") and not p.endswith("ss") else p for p in parts}-STOP


def parsers():
    from tree_sitter import Language,Parser
    import tree_sitter_python as py,tree_sitter_javascript as js,tree_sitter_typescript as ts
    return {name:Parser(Language(factory())) for name,factory in
            [("python",py.language),("javascript",js.language),
             ("typescript",ts.language_typescript),("tsx",ts.language_tsx)]}


def extract(parser,src):
    root=parser.parse(src).root_node
    symbols=[]
    imports=set()
    calls=set()
    cursor=root.walk()
    def text(node):
        if node is None or node.end_byte-node.start_byte>240:return ""
        return src[node.start_byte:node.end_byte].decode("utf8","replace")
    for _ in range(50000):
        node=cursor.node
        typ=node.type
        field=node.child_by_field_name
        name=None
        if typ in DEFS:name=field("name")
        elif typ=="variable_declarator":
            value=field("value")
            if value and (value.type in ("arrow_function","function_expression") or
                          (node.parent and node.parent.parent and node.parent.parent.type=="export_statement")):
                name=field("name")
        elif typ=="assignment" and node.parent and node.parent.parent and node.parent.parent.type=="module":
            name=field("left")
        if name and len(symbols)<128 and re.fullmatch(r"[\w$]+",text(name)):
            symbols.append((text(name),name.start_point.row+1))
        if typ in ("import_statement","export_statement","import_from_statement") and len(imports)<128:
            module=field("source") or field("module_name")
            if module:
                spec=text(module).strip("'\"")
                if spec and not spec.strip("."):
                    for n in node.children_by_field_name("name")[:32]:
                        imports.add(spec+text(n.child_by_field_name("name") or n))
                elif spec:imports.add(spec)
            elif typ=="import_statement":
                for n in node.children_by_field_name("name")[:32]:
                    imports.add(text(n.child_by_field_name("name") or n))
        if typ in ("call","call_expression","new_expression","jsx_self_closing_element","jsx_opening_element") and len(calls)<512:
            fn=field("function") or field("constructor") or field("name")
            if fn:
                ident=text(fn.child_by_field_name("attribute") or fn.child_by_field_name("property") or fn)
                if re.fullmatch(r"[\w$]+",ident):calls.add(ident)
                if ident in ("require","import") and field("arguments"):
                    args=field("arguments").named_children
                    if args and args[0].type=="string":imports.add(text(args[0]).strip("'\""))
        if cursor.goto_first_child():continue
        while not cursor.goto_next_sibling():
            if not cursor.goto_parent():
                return symbols,imports,calls,root.has_error
    return symbols,imports,calls,True


def resolve(path,spec,known):
    if not spec:return
    folder=posixpath.dirname(path)
    if path.endswith(".py"):
        dots=len(spec)-len(spec.lstrip("."))
        name=spec[dots:].replace(".","/")
        base=posixpath.join(folder,"../"*(dots-1),name) if dots else name
        options=[base+".py",base+"/__init__.py"]
        if not dots:options.extend(["src/"+p for p in options[:]])
    elif spec.startswith("."):
        base=posixpath.normpath(posixpath.join(folder,spec))
        options=[base]+[base+s for s in (".ts",".tsx",".js",".jsx",".mjs",".cjs","/index.ts","/index.tsx","/index.js")]
        if base.endswith(".js"):options.extend([base[:-3]+s for s in (".ts",".tsx")])
    else:return
    for p in options:
        p=posixpath.normpath(p)
        if p in known and p!=path:return p


class Index:
    def __init__(self):
        self.cache={}
        self.loaded=None
        self.snapshot=None
        self.stats={}

    def refresh(self,root,paths,target,head):
        if self.snapshot==(head,tuple(paths)) and head:return
        if self.loaded is None:self.loaded=parsers()
        available=set(paths)
        files={}
        total=parsed=reused=skipped=0
        for path in sorted(available):
            lang=GRAMMARS.get(posixpath.splitext(path)[1].lower())
            if not lang:continue
            f=target(root,path)
            if f.is_symlink() or not f.is_file():continue
            size=f.stat().st_size
            if len(files)>=600 or size>300000 or total+size>8000000:
                skipped+=1
                continue
            src=f.read_bytes()
            if b"\0" in src:continue
            total+=len(src)
            key=hashlib.sha256(src).digest()
            if path in self.cache and self.cache[path][0]==key:
                files[path]=self.cache[path]
                reused+=1
            else:
                files[path]=(key,extract(self.loaded[lang],src))
                parsed+=1
        self.cache=files
        self.symbols={}
        self.edges=defaultdict(Counter)
        self.imports=defaultdict(set)
        self.callers=defaultdict(set)
        owners=defaultdict(set)
        for path,(_, (symbols,imports,calls,partial)) in files.items():
            self.symbols[path]=symbols
            for name,_ in symbols:owners[name].add(path)
            for spec in imports:
                dep=resolve(path,spec,available)
                if dep:
                    self.imports[path].add(dep)
                    self.edges[path][dep]+=4
                    self.edges[dep][path]+=3
        for path,(_,(_,_,calls,_)) in files.items():
            for name in calls:
                candidates=owners.get(name,set())
                if len(candidates)>12:continue
                targets=(candidates & self.imports[path]) or candidates
                if len(targets)==1 and path not in targets:
                    other=next(iter(targets))
                    self.callers[other].add(path)
                    self.edges[path][other]+=2
                    self.edges[other][path]+=1
        self.stats=dict(indexed=len(files),parsed=parsed,reused=reused,skipped=skipped,
                        partial=sum(1 for _,data in files.values() if data[3]),
                        imports=sum(map(len,self.imports.values())))
        self.snapshot=(head,tuple(paths))

    def rank(self,paths,task,limit=3200):
        terms=tokens(task)
        if terms & {"visual","draw","appearance","color","shape","wygląd","kolor","render"}:
            terms.update(("render","renderer","draw"))
        seed={}
        for p in paths:
            names=self.symbols.get(p,[])
            hits=sum(len(terms & tokens(n)) for n,_ in names)
            seed[p]=5*len(terms & tokens(posixpath.splitext(p)[0]))+min(12,hits)+(
                12 if p.lower() in task.lower() else 0)
        scores=seed.copy()
        for _ in range(4):
            new=seed.copy()
            for p,links in self.edges.items():
                weight=sum(links.values())
                if not weight:continue
                for other,w in links.items():new[other]+=0.55*scores[p]*w/weight
            scores=new
        ranked=sorted(paths,key=lambda p:-scores[p])
        result=[]
        for p in ranked:
            if len(result)>=14:break
            if p not in self.symbols:continue
            names=sorted(self.symbols[p],key=lambda item:-len(tokens(item[0]) & terms))
            deps=sorted(self.imports[p],key=lambda x:(-scores[x],x))
            row=dict(file=p,definitions=[f"{n}:{line}" for n,line in names[:8]],imports=deps[:5])
            if self.callers[p]:row["possible_callers"]=sorted(self.callers[p],key=lambda x:(-scores[x],x))[:4]
            if len(json.dumps(result+[row],ensure_ascii=False))<=limit:result.append(row)
        return ranked,result
