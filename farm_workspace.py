"""Private project trees. Only the API mounts the writable volume."""
import hashlib
import io
import os
from pathlib import Path
import shutil
import stat
import tempfile
import time
import uuid
import zipfile

from fastapi import HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
import jobs as j
from workspace_git import Repo, Action
from jobs import s
from workspace_ui import PAGE

ROOT = Path(os.getenv("FARM_WORKSPACE", "/workspaces"))
LIMIT = 2 * 1024**2
TOTAL = 64 * 1024**2
COUNT = 5000
spaces = s.Table("farm_workspaces", j.meta,
    s.Column("id", s.String, primary_key=True),
    s.Column("name", s.String, nullable=False),
    s.Column("source", s.String),
    s.Column("created", s.BigInteger, nullable=False))


class New(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    source: str | None = None


class Edit(BaseModel):
    path: str
    content: str = Field(default="", max_length=LIMIT)
    revision: str | None = None
    directory: bool = False


def parts(path):
    names = path.split("/")
    if len(path.encode()) > 1024 or len(names) > 32:
        raise HTTPException(422, "Path too long")
    for name in names:
        key = name.lower()
        if (not name or name in (".", "..") or len(name.encode()) > 240
                or any(c in name for c in "\\:") or not name.isprintable()
                or name != name.strip() or name.endswith(".")
                or key in {".git", ".ssh", ".aws", ".gnupg", "id_rsa", "id_ed25519"}
                or key.startswith((".env", ".farm-")) or key.endswith((".key", ".pem"))):
            raise HTTPException(422, "Invalid or protected path")
    return names


def target(root, path):
    node = root
    for name in parts(path):
        node /= name
        if node.is_symlink():
            raise HTTPException(403, "Links blocked")
        if node.exists():
            info = node.stat()
            if not node.is_dir() and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
                raise HTTPException(403, "Special files blocked")
    return node


def tree(root):
    entries = []
    size = 0

    def walk(folder):
        nonlocal size
        for item in folder.iterdir():
            path = item.relative_to(root).as_posix()
            target(root, path)
            directory = item.is_dir()
            length = 0 if directory else item.stat().st_size
            size += length
            if len(entries) >= COUNT or size > TOTAL or length > LIMIT:
                raise HTTPException(413, "Workspace limit exceeded")
            entries.append(dict(path=path, directory=directory, size=length))
            if directory:
                walk(item)
    walk(root)
    return dict(entries=sorted(entries, key=lambda x: x["path"]), size=size)


def revision(data):
    return hashlib.sha256(data).hexdigest()


def write(root, edit, usage):
    node = target(root, edit.path)
    if node.exists() and (edit.directory or node.is_dir() or edit.revision is None):
        raise HTTPException(409, "Path already exists")
    if any(p.is_file() for p in node.parents if p.is_relative_to(root)):
        raise HTTPException(409, "Parent is a file")
    old = node.read_bytes() if node.exists() else None
    if edit.revision != (revision(old) if old is not None else None):
        raise HTTPException(409, "File changed. Reload before saving.")
    data = edit.content.encode()
    added = sum(not p.exists() for p in [node, *node.parents] if p.is_relative_to(root))
    size = usage["size"] + len(data) - len(old or b"")
    if size > TOTAL or len(data) > LIMIT or usage["count"] + added > COUNT:
        raise HTTPException(413, "Workspace limit exceeded")
    if edit.directory:
        node.mkdir(parents=True)
    else:
        node.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=node.parent, prefix=".farm-", delete=False) as f:
            try:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
                os.replace(f.name, node)
            finally:
                Path(f.name).unlink(missing_ok=True)
    usage.update(size=size, count=usage["count"] + added)
    return {"revision": revision(data)}


def lock(db, key):
    row = db.execute(s.select(spaces).where(spaces.c.id == key).with_for_update()).first()
    if not row:
        raise HTTPException(404, "Unknown workspace")
    root = ROOT / key
    if root.is_symlink() or not root.is_dir():
        raise HTTPException(409, "Workspace volume unavailable")
    if not Repo(root).path.exists():
        tree(root)
        Repo(root).init()
    return root


def mount(app):
    @app.get("/workspace", response_class=HTMLResponse)
    def panel():
        return PAGE

    @app.get("/workspaces")
    def listing():
        with j.engine.connect() as db:
            return [dict(r) for r in db.execute(s.select(spaces).order_by(
                spaces.c.created.desc())).mappings()]

    @app.post("/workspaces", status_code=201)
    def create(body: New):
        if not body.name.strip():
            raise HTTPException(422, "Name required")
        files = {}
        if body.source is not None:
            from developer import previous
            files = previous(body.source)["files"]
        key = str(uuid.uuid4())
        root = ROOT / key
        root.mkdir(mode=0o700, parents=True)
        try:
            usage = dict(count=0, size=0)
            for path, content in files.items():
                write(root, Edit(path=path, content=content), usage)
            Repo(root).init()
            with j.engine.begin() as db:
                db.execute(spaces.insert().values(id=key, name=body.name.strip(),
                    source=body.source, created=int(time.time())))
        except Exception:
            shutil.rmtree(root, ignore_errors=True)
            shutil.rmtree(Repo(root).path, ignore_errors=True)
            raise
        return {"id": key}

    @app.delete("/workspaces/{key}")
    def delete_workspace(key: uuid.UUID, confirm: str):
        import workspace_queue as queue
        key = str(key)
        if confirm != key[:8]:
            raise HTTPException(422, "Confirm the workspace ID")
        moved = []
        trash = None
        try:
            with j.engine.begin() as db:
                queue.lock(db, key)
                q = queue.read(db, key)
                if queue.active(db, key) or q["items"] or q["active"]:
                    raise HTTPException(409, "Finish active builds and clear the follow-up queue first.")
                root = ROOT / key
                history = Repo(root).path
                if root.is_symlink() or not root.is_dir() or not history.is_dir():
                    raise HTTPException(409, "Workspace or history unavailable")
                trash = Path(tempfile.mkdtemp(prefix=".deleting-", dir=ROOT))
                for path in (root, history):
                    dest = trash / path.name
                    path.rename(dest)
                    moved.append((path, dest))
                db.execute(queue.table.delete().where(queue.table.c.workspace == key))
                db.execute(spaces.delete().where(spaces.c.id == key))
        except Exception:
            for path, dest in reversed(moved):
                dest.rename(path)
            if trash is not None:
                trash.rmdir()
            raise
        try:
            shutil.rmtree(trash)
        except OSError:
            return dict(removed=key, warning="Workspace removed. Manual cleanup needed for " + trash.name)
        return dict(removed=key)

    @app.get("/workspaces/{key}")
    def browse(key: str):
        with j.engine.begin() as db:
            return tree(lock(db, key))

    @app.get("/workspaces/{key}/file")
    def read(key: str, path: str):
        with j.engine.begin() as db:
            node = target(lock(db, key), path)
            if not node.is_file():
                raise HTTPException(404, "Missing file")
            if node.stat().st_size > LIMIT:
                raise HTTPException(413, "File too large")
            data = node.read_bytes()
            try:
                return dict(content=data.decode(), revision=revision(data))
            except UnicodeError:
                raise HTTPException(415, "UTF-8 files only")

    @app.put("/workspaces/{key}/file")
    def save(key: str, body: Edit):
        with j.engine.begin() as db:
            root = lock(db, key)
            usage = tree(root)
            return write(root, body, dict(size=usage["size"], count=len(usage["entries"])))

    @app.delete("/workspaces/{key}/file")
    def remove(key: str, path: str, revision_id: str):
        with j.engine.begin() as db:
            root = lock(db, key)
            tree(root)
            node = target(root, path)
            if node.is_dir() and revision_id == "directory" and not any(node.iterdir()):
                node.rmdir()
            elif node.is_file() and revision(node.read_bytes()) == revision_id:
                node.unlink()
            else:
                raise HTTPException(409, "File changed or directory not empty")
            return {"removed": path}

    @app.get("/workspaces/{key}/zip")
    def export(key: str):
        with j.engine.begin() as db:
            root = lock(db, key)
            output = io.BytesIO()
            with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
                for entry in tree(root)["entries"]:
                    archive.write(root / entry["path"], entry["path"])
            return Response(output.getvalue(), media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{key}.zip"'})

    @app.post("/workspaces/{key}/git")
    def git_action(key: str, body: Action):
        with j.engine.begin() as db:
            root = lock(db, key)
            tree(root)
            return Repo(root).apply(body, tree)
