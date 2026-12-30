"""Render trusted, local panel assets for the shell and standalone URLs."""
import json
import re
from pathlib import Path

_UI = Path(__file__).with_name("ui")


def _read(name):
    return (_UI / name).read_text(encoding="utf-8")


def standalone(name):
    return _read(f"views/{name}.html")


# Only static, repository-owned pages are compiled. No task or API data here.
_REENTER = {
    "developer": """id=>{
        if(id)selectBuild(id);
        reloadCatalog(); loadWorkspaces().catch(error); refreshVisibleDeveloper()
    }""",
    "workspaces": "()=>{if(!dirty&&!busy&&!$('subject').value)run(()=>init(list.value))}",
    "statistics": "load",
    "models": "refresh",
    "tasks": "refresh",
    "agents": "refresh",
    "findings": "loadFindings",
}


def _style(match):
    css = re.sub(r"(?<![#.\w-])body\b", ".panelBody", match[1])
    css = css.replace("@media", "@container")
    return "<style>" + css + "</style>"


def _panels():
    parts = ["const panelDefinitions={};", "const panelStyle=" + json.dumps(_read("panels.css")) + ";"]
    for name, reopen in _REENTER.items():
        html, script = standalone(name).split("<script>")
        script = script.split("</script>")[0]
        html = html[html.index("<style>"):]
        html = re.sub(r"<style>(.*?)</style>", _style, html, flags=re.S)
        markup = json.dumps(html).replace("<", r"\u003c")
        parts.append(f'panelDefinitions["{name}"]={{html:{markup},start(document,initialBuild){{')
        parts.append(script)
        parts.append(f'\n;return {reopen}\n}}}};')
    return "\n".join(parts)


PAGE = (_read("index.html")
        .replace("/*THEME*/", _read("theme.css"))
        .replace("/*SHELL*/", _read("shell.css"))
        .replace("/*APP*/", _read("app.js"))
        .replace("/*PANELS*/", _panels()))
