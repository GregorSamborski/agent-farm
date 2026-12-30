"""Local web console for Agent Farm."""
from fastapi.responses import HTMLResponse
from jobs import engine, tasks, c, s


def mount_panel(app):
    @app.get("/console", response_class=HTMLResponse, include_in_schema=False)
    def index():
        return HTMLResponse(PAGE, headers={"Cache-Control": "no-store"})

    @app.get("/panel/input/{key}")
    def task_input(key: str):
        with engine.connect() as db:
            return {"text": db.scalar(s.select(tasks.c.text).where(c.id == key))}


from cockpit_ui import standalone

PAGE = standalone("tasks")
