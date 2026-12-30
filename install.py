from pathlib import Path
import tempfile, hashlib, os, sys, shutil
versions = {'recovery.py': ['2707b16e7a7c14f2280651837c7ebe66aa2001ff0cd470a43ca4985f3d335411', '2707b16e7a7c14f2280651837c7ebe66aa2001ff0cd470a43ca4985f3d335411', '00a653a0dee142a4dbdfa23676171a95740c8ba18d2453624880018f8ab98be3'], 'visual_qa.py': ['6f01e0e73aefc9aeb69f8087a8a458006824fa1a286c60bb7342068ce324af7f', '71e80bcc6d56ba4dcfe7fe85d28670aff9855a01ccf17f76b7832363b759659d', '13066c8bd628157ebd0cbb616c5f4cd0160ee7eee4e37c9bc6823d12ae1d275a'], 'review_guard.py': ['f53918a05ec4300d542931f4ab59e5c7c9ee4cea9dd09ad0f84d8c273024b53c', 'f53918a05ec4300d542931f4ab59e5c7c9ee4cea9dd09ad0f84d8c273024b53c', 'd5da56947ff9949c3689c7fb433b6388130bb9db1f505d7aae6cd385bd3ae87b']}
root = Path(sys.argv[1]).resolve()
payload = Path(__file__).resolve().parent / "payload"
def digest(data):
    return hashlib.sha256(data).hexdigest()

def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as temp:
        tmp=Path(temp.name)
        try:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
            shutil.copymode(path,tmp)
            os.replace(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)

if not (root/"ticket_qa.py").is_file():
    sys.exit("Run bash apply-patch.sh /path/to/agent-farm")
old={}
new={}
for name, hashes in versions.items():
    path=root/name
    if not path.is_file() or path.is_symlink():
        sys.exit("Missing or linked file: "+name)
    old[name]=path.read_bytes()
    new[name]=(payload/name).read_bytes()
    if digest(new[name])!=hashes[-1]:
        sys.exit("Damaged package: "+name)
    compile(new[name],name,"exec")
if old==new:
    print("QA fix 03 already installed")
    sys.exit(0)
for name in old:
    if digest(old[name]) not in versions[name][:-1]:
        sys.exit("Expected QA fix 01 or 02. Unexpected "+name+". No files changed.")
backup=Path(tempfile.mkdtemp(prefix="agent-farm-qa03-backup.",dir=Path.home()))
for name in old:
    (backup/name).write_bytes(old[name])
import shlex
undo=backup/"rollback.sh"
undo.write_text("#!/usr/bin/env bash\nset -euo pipefail\ncd "+shlex.quote(str(root))+"\n"+
                "sha256sum -c - <<'HASHES'\n"+"".join(digest(new[n])+"  "+n+"\n" for n in new)+
                "HASHES\n"+"".join("cp -- "+shlex.quote(str(backup/n))+" "+n+"\n" for n in old))
print("Rollback: bash "+shlex.quote(str(undo)),flush=True)
changed=[]
try:
    for name in new:
        if (root/name).read_bytes()!=old[name]:
            raise RuntimeError("Concurrent edit: "+name)
        changed.append(name)
        replace(root/name,new[name])
except BaseException:
    for name in reversed(changed):
        replace(root/name,old[name])
    raise
print("QA fix 03 installed in",root)
print("Rebuild from the checkout: docker compose up -d --build")
