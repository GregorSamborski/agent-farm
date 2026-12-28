"""Local Git storage outside the editor's file tree."""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field

MAIN = "refs/heads/main"
WORK = "refs/heads/work"


class Action(BaseModel):
    action: Literal["status", "commit", "restore", "approve"] = "status"
    version: str = ""
    message: str = Field(default="", max_length=160)
    target: str = ""


class Repo:
    def __init__(self, root):
        self.root = root
        self.path = root.parent / (".history-" + root.name)
        if self.path.is_symlink():
            raise HTTPException(409, "Invalid history directory")

    def git(self, *args, cwd=None, limit=False):
        cmd = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.filemode=false",
               "-c", "user.name=Agent Farm", "-c", "user.email=farm@localhost",
               "--git-dir=" + str(self.path.absolute()),
               "--work-tree=" + str((cwd or self.root).absolute()), *args]
        try:
            with tempfile.TemporaryFile() as output:
                subprocess.run(cmd, cwd=cwd or self.root, timeout=45, check=True,
                    stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.PIPE,
                    env=dict(PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1",
                             GIT_CONFIG_GLOBAL="/dev/null", GIT_ATTR_NOSYSTEM="1",
                             GIT_TERMINAL_PROMPT="0", GIT_LITERAL_PATHSPECS="1"))
                output.seek(0)
                data = output.read(128001 if limit else -1)
        except (OSError, subprocess.SubprocessError) as exc:
            raise HTTPException(503, "Git operation failed: " + args[0]) from exc
        if limit and len(data) > 128000:
            data = data[:128000] + b"\n[Preview truncated]"
        return data.decode("utf-8", "replace").rstrip("\n")

    def snapshot(self, folder=None):
        self.git("read-tree", "--empty", cwd=folder)
        self.git("add", "-f", "-A", "--", ".", cwd=folder)
        return self.git("write-tree", cwd=folder)

    def init(self):
        if self.path.exists():
            return
        final = self.path
        self.path = Path(tempfile.mkdtemp(dir=self.root.parent, prefix=".init-"))
        try:
            self.git("init", "-q", "-b", "work", "--template=")
            info = self.path / "info"
            info.mkdir(exist_ok=True)
            (info / "attributes").write_text("* -text -filter -ident -working-tree-encoding -export-ignore -export-subst\n")
            first = self.git("commit-tree", self.snapshot(), "-m", "Initial workspace")
            for ref in (MAIN, WORK):
                self.git("update-ref", ref, first)
            self.path.rename(final)
        finally:
            shutil.rmtree(self.path, ignore_errors=True)
            self.path = final

    def restore(self, target, head, validate):
        if not re.fullmatch("[0-9a-f]{40}", target) or target == head:
            raise HTTPException(422, "Select a previous commit")
        if self.git("merge-base", target, head) != target:
            raise HTTPException(409, "Commit outside workspace history")
        with tempfile.TemporaryDirectory(dir=self.root.parent) as tmp:
            stage = Path(tmp) / "stage"
            stage.mkdir()
            self.git("read-tree", target)
            self.git("checkout-index", "-a", cwd=stage)
            validate(stage)
            if self.snapshot(stage) != self.git("rev-parse", target+"^{tree}"):
                raise HTTPException(409, "Restored tree did not verify")
            new = self.git("commit-tree", target+"^{tree}", "-p", head, "-m", "Restore "+target[:10])
            old = Path(tmp) / "old"
            self.root.rename(old)
            try:
                stage.rename(self.root)
                self.git("update-ref", WORK, new, head)
            except Exception:
                if self.root.exists():
                    self.root.rename(stage)
                old.rename(self.root)
                raise

    def apply(self, body, validate):
        self.init()
        head = self.git("rev-parse", WORK)
        main = self.git("rev-parse", MAIN)
        tree = self.snapshot()
        dirty = tree != self.git("rev-parse", WORK+"^{tree}")
        version = "/".join([head, main, tree])
        if body.action != "status":
            if version != body.version:
                raise HTTPException(409, "Workspace changed. Refresh Git before continuing.")
            if body.action == "commit":
                msg = body.message.strip()
                if not dirty or not msg or not msg.isprintable():
                    raise HTTPException(422, "Changes and a single-line message required")
                new = self.git("commit-tree", tree, "-p", head, "-m", msg)
                self.git("update-ref", WORK, new, head)
            elif dirty:
                raise HTTPException(409, "Commit your changes first")
            elif body.action == "approve":
                if self.git("merge-base", MAIN, WORK) != main:
                    raise HTTPException(409, "Branches diverged")
                self.git("update-ref", MAIN, head, main)
            else:
                self.restore(body.target, head, validate)
            return {"ok": True}
        def diff(a,b):
            return self.git("diff","--no-color","--no-ext-diff","--no-textconv","--no-renames",
                            a,b,"--",limit=True)
        return dict(version=version, head=head, main=main, dirty=dirty,
                    pending=diff(head,tree) if dirty else "",
                    review=diff(main,head) if head != main else "",
                    history=self.git("log","-50","--format=%H %as %s",WORK).splitlines())
