"""Offline Chromium service. Only file messages cross the container boundary."""

import json, os, base64, time, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(os.getenv("RENDER_DIR", "/exchange"))


def send(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False))
    tmp.replace(path)


def three_lives(page):
    # This optional probe only applies to the Orbit fixture's global state contract.
    read = """() => {
      if(typeof ship!=='object'||typeof asteroids==='undefined'||!Array.isArray(asteroids)
         ||typeof running!=='boolean'||typeof gameOver!=='boolean'||typeof lives!=='number'||typeof score!=='number') return null;
      return {running,gameOver,lives,score}
    }"""
    state = page.evaluate(read)
    if not state:
        return "Three lives probe requires globals ship, asteroids, running, gameOver, lives, score"
    if not state["running"] or state["gameOver"] or state["lives"] != 3:
        return "Space should start play with three lives"
    for expected in [2, 1, 0]:
        page.evaluate("""() => {
          asteroids.length=0;
          asteroids.push({x:ship.x,y:ship.y,r:16,radius:16,size:16,width:32,height:32,speed:0,v:0,vy:0});
        }""")
        for _ in range(24):
            page.wait_for_timeout(100)
            state = page.evaluate(read)
            if state["lives"] <= expected:
                break
        if (
            state["lives"] != expected
            or state["gameOver"] != (expected == 0)
            or (expected and not state["running"])
        ):
            return f"Expected {expected} lives after collision, got {state}"
    page.keyboard.press("Space")
    page.wait_for_timeout(150)
    state = page.evaluate(read)
    if (
        not state["running"]
        or state["gameOver"]
        or state["lives"] != 3
        or state["score"] != 0
    ):
        return f"Space restart should restore 3 lives and score 0, got {state}"
    return ""


def test_project(pw, files, game=False):
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM_BIN", "/usr/bin/chromium"),
        args=["--disable-dev-shm-usage", "--disable-background-networking"],
    )
    try:
        ctx = browser.new_context(
            service_workers="block",
            accept_downloads=False,
            viewport={"width": 960, "height": 600},
        )
        errors = []
        page = ctx.new_page()
        # Parse a classic script with V8, without executing the project.
        session = ctx.new_cdp_session(page)
        session.send("Runtime.enable")
        failure = session.send(
            "Runtime.compileScript",
            {
                "expression": files["app.js"],
                "sourceURL": "app.js",
                "persistScript": False,
            },
        ).get("exceptionDetails")
        session.detach()
        if failure:
            line = failure.get("lineNumber", 0)
            col = failure.get("columnNumber", 0)
            msg = (
                failure.get("exception", {}).get("description")
                or failure.get("text", "Syntax error")
            ).splitlines()[0][:180]
            lines = files["app.js"].split("\n")
            excerpt = (
                lines[line][max(0, col - 85) : col + 85] if line < len(lines) else ""
            )
            return dict(
                issues=[f"app.js:{line+1}:{col+1} {msg} near {excerpt}"],
                syntax=msg,
                image="",
                after="",
            )
        page.set_default_timeout(3200)
        page.on(
            "pageerror",
            lambda e: errors.append(str(e)[:320]) if len(errors) < 6 else None,
        )
        page.on("dialog", lambda d: d.dismiss())

        def route(r):
            for name, mime in [
                ("index.html", "text/html"),
                ("style.css", "text/css"),
                ("app.js", "application/javascript"),
            ]:
                if (
                    r.request.url == "https://preview.invalid/" + name
                    and r.request.method == "GET"
                ):
                    return r.fulfill(
                        content_type=mime + "; charset=utf-8", body=files[name]
                    )
            r.abort()

        ctx.route("**/*", route)
        page.goto("https://preview.invalid/index.html", wait_until="load")
        page.wait_for_timeout(650)
        if not page.evaluate(
            """() => !!(document.body.innerText.trim() || document.querySelector('canvas,svg,img,input'))"""
        ):
            errors.append("Empty page after startup")
        shot = page.screenshot(type="jpeg", quality=78)

        def overlaps():
            return page.evaluate("""() => {
              const nodes=[...document.body.querySelectorAll('*')].filter(e=>e.childElementCount===0&&e.innerText?.trim()&&getComputedStyle(e).visibility==='visible'&&getComputedStyle(e).opacity!=='0').slice(0,100);
              for(const [i,n] of nodes.entries())for(const m of nodes.slice(i+1)){
                let a=n.getBoundingClientRect(),b=m.getBoundingClientRect();
                if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>10 && Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>5)
                  return 'Overlapping labels: '+n.innerText.slice(0,40)+' / '+m.innerText.slice(0,40)
              }return ''
            }""")

        if game:
            issue = overlaps()
            if issue:
                errors.append(issue)
            page.keyboard.press("Space")
            page.wait_for_timeout(350)
            page.keyboard.down("ArrowRight")
            page.wait_for_timeout(280)
            page.keyboard.up("ArrowRight")
            page.wait_for_timeout(170)
            after = page.screenshot(type="jpeg", quality=78)
            if after == shot:
                errors.append("No visual change after Space and ArrowRight")
            if not page.locator("canvas").count():
                errors.append("Canvas missing")
            else:
                canvas = page.locator("canvas").first
                if not canvas.is_visible():
                    errors.append("Canvas hidden after Space")
                else:
                    first = canvas.screenshot()
                    page.wait_for_timeout(320)
                    if first == canvas.screenshot():
                        errors.append(
                            "Canvas stayed static after start. Check the game loop."
                        )
            issue = overlaps()
            if issue and issue not in errors:
                errors.append(issue)
            if game == "lives" and not errors:
                issue = three_lives(page)
                if issue:
                    errors.append(issue)
        else:
            for key in ("Enter", "ArrowRight", "ArrowDown", "Space"):
                page.keyboard.press(key)
                page.wait_for_timeout(120)
            page.wait_for_timeout(300)
            after = None
        if page.url != "https://preview.invalid/index.html":
            errors.append("Unexpected navigation")
        return {
            "after": base64.b64encode(after).decode() if after else "",
            "issues": errors[:6],
            "image": base64.b64encode(shot).decode(),
        }
    finally:
        browser.close()


def python_tests(pw, files):
    root = Path(os.environ.get("PYODIDE_ROOT", "/opt/pyodide"))
    origin = "https://runtime.invalid/"
    assets = {
        "pyodide.js": "text/javascript",
        "pyodide.asm.js": "text/javascript",
        "pyodide.asm.wasm": "application/wasm",
        "pyodide-lock.json": "application/json",
        "python_stdlib.zip": "application/zip",
    }

    def route(r):
        if r.request.url == origin:
            return r.fulfill(
                content_type="text/html", body='<script src="/pyodide.js"></script>'
            )
        for name, mime in assets.items():
            if r.request.url == origin + name:
                return r.fulfill(content_type=mime, path=str(root / name))
        r.abort()

    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM_BIN", "/usr/bin/chromium"),
        args=["--disable-dev-shm-usage", "--disable-background-networking"],
    )
    try:
        ctx = browser.new_context(service_workers="block", accept_downloads=False)
        ctx.route("**/*", route)
        page = ctx.new_page()
        page.goto(origin, timeout=5000)
        runner = """import unittest, io, contextlib, sys, json, traceback
sys.path.insert(0, '/work')
output=io.StringIO()
ok=False
count=0
with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output):
    try:
        for name in ('main.py','test_main.py'):
            with open('/work/'+name) as f: compile(f.read(),name,'exec')
        import test_main
        suite=unittest.defaultTestLoader.loadTestsFromModule(test_main)
        result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
        count=result.testsRun-len(result.skipped)
        ok=result.wasSuccessful() and count>0
        if not count:print('At least one runnable unittest is required')
    except BaseException:traceback.print_exc()
json.dumps(dict(ok=ok,count=count,text=output.getvalue()[-3000:]))"""
        raw = page.evaluate(
            """async ({files,runner})=>{
          const py=await loadPyodide({indexURL:location.origin+'/'});
          py.FS.mkdir('/work');
          for(const name of ['main.py','test_main.py'])py.FS.writeFile('/work/'+name,files[name]);
          return py.runPython(runner)
        }""",
            dict(files=files, runner=runner),
        )
        value = json.loads(raw)
        output = str(value["text"])[-3000:]
        return dict(
            issues=(
                []
                if value["ok"] is True and value["count"] > 0
                else ["Python tests failed: " + output[-1100:]]
            ),
            test_output=output,
            tests=int(value["count"]),
        )
    finally:
        browser.close()


def render(job):
    from playwright.sync_api import sync_playwright

    info = json.loads((job / "input.json").read_text())
    if "project" in info:
        with sync_playwright() as pw:
            if "main.py" in info["project"]:
                return python_tests(pw, info["project"])
            return test_project(pw, info["project"], info.get("game", False))
    url = info["url"]
    origin = urlsplit(url)
    first = True
    count = 0
    deadline = time.monotonic() + 22
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_BIN", "/usr/bin/chromium"),
            args=["--disable-background-networking", "--disable-dev-shm-usage"],
        )
        ctx = browser.new_context(service_workers="block", accept_downloads=False)
        page = ctx.new_page()

        def route(r):
            nonlocal count, first
            q = r.request
            if first and q.resource_type == "document":
                first = False
                return r.fulfill(
                    status=200,
                    content_type="text/html; charset=utf-8",
                    body=info["html"],
                )
            u = urlsplit(q.url)
            if (
                q.method != "GET"
                or q.resource_type not in ("script", "xhr", "fetch")
                or (u.scheme, u.netloc) != (origin.scheme, origin.netloc)
                or count >= 16
                or time.monotonic() > deadline
            ):
                return r.abort()
            count += 1
            reply = job / f"{count}.reply"
            send(job / f"{count}.ask", dict(url=q.url, kind=q.resource_type))
            while not reply.exists() and time.monotonic() < deadline:
                time.sleep(0.03)
            if not reply.exists():
                return r.abort()
            data = json.loads(reply.read_text())
            if not data:
                return r.abort()
            return r.fulfill(
                status=200,
                content_type=data["type"],
                body=base64.b64decode(data["data"]),
            )

        ctx.route("**/*", route)
        page.goto(url, wait_until="domcontentloaded", timeout=22000)
        page.wait_for_timeout(1800)
        page.evaluate(
            "document.querySelectorAll('nav,footer,aside,form,script,style,#comments,.comments').forEach(e=>e.remove())"
        )
        text = page.evaluate(
            """() => (document.querySelector('[itemprop="articleBody"],.entry-content,article,main')||document.body).innerText.slice(0,100000)"""
        )
        browser.close()
        return text.strip()


def serve():
    while True:
        send(ROOT / "heartbeat.json", time.time())
        for path in ROOT.glob("*/input.json"):
            job = path.parent
            if job.is_symlink() or (job / "output.json").exists() or not path.exists():
                continue
            try:
                subprocess.run(
                    [sys.executable, __file__, str(job)], timeout=30, check=True
                )
            except Exception:
                if job.exists():
                    send(job / "output.json", {"error": "Renderer timed out or failed"})
        time.sleep(0.25)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        serve()
    else:
        job = Path(sys.argv[1])
        try:
            send(job / "output.json", dict(text=render(job)))
        except Exception as exc:
            send(
                job / "output.json",
                dict(error=type(exc).__name__ + ": " + str(exc)[:160]),
            )
