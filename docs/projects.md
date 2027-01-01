# Projects and testing

[Back to the README](../README.md)

## Choose a starting point

- For a small project, open **Developer**, choose Web or Python CLI and describe one observable result. Start with a single model.
- For existing files, choose the project type first. **Import version** saves a base. **Build with selected files** imports the base and starts a build.
- For a persistent multi-file project, open **Workspaces**, create or select a workspace, then choose it as the source in Developer. Review the accepted changes in Workspaces.

## Working with a team

Use [Models](external-models.md#models-panel) to enable providers before assigning roles. Zero Budget limits paid tokens. For a build that keeps inference on the host, select local Ollama models for every role, including backups and the review panel.

Select a model for **Foreman (Sztygar)**, the project manager, to enable additional developers. Choose a reviewer for code review and a final reviewer for failure analysis and final checks. Start with zero automatic restarts. Each restart gets its own time and repair budget.

### Working from a saved version

Select the last version you trust. Available actions depend on the project type and state.

| Action | Use it when… |
|---|---|
| Continue | You want to resume a saved plan. |
| Revise project | You have a new request for the selected version. |
| Reset plan | You want to keep the files and plan again. |
| Review only | You want feedback without changing the source. |

Keep revisions small. Check the actual diff and the build status before accepting an edit. A failed revision may display the parent files.

## Check the result

- **Web** — Inspect the screenshot and browser errors. Try the controls yourself. A page can load successfully while a required feature is broken. For web workspaces with automatic QA, inspect `tests.json` and `TESTS.md`.
- **Canvas** — Check collisions, controls and restart behavior manually. Orbit QA assumes a specific spaceship game with a global ship, asteroids, lives, score and Space restart. Leave it off for unrelated games.
- **Python CLI** — Review `main.py` and `test_main.py`. Tests use unittest with Pyodide in offline Chromium. Use compatible standard-library modules and check that generated tests exercise the requested behavior.
- **Diagnostics** — Export the log for the relevant build. Follow restart links for other attempts. Errors and patch excerpts can contain source code or model output. Inspect exports before sharing.

For internal JavaScript module checks, look for `QA module · PASS` and the
independent coverage review. A worker transport or observation schema failure
is inconclusive, and does not establish a product defect. The log identifies
the failed baseline or candidate probe. After updating the worker and browser,
use **Resume** to recheck a retained candidate. Use **Retry Step** only when
you intend to discard its pending edits.

Treat generated files as untrusted. Keep the offline browser isolated and never serve generated projects on the dashboard origin.

## Local build memory

On Ubuntu, rebuild with `docker compose up -d --build`. The worker mounts
`~/.agent-farm/memory` at `/memory`. To relocate it, set
`AGENT_FARM_MEMORY_DIR` to an absolute host directory in your shell or
Compose .env. Use a dedicated directory outside your repositories.
Compose creates missing global and projects directories for UID 10001.
Existing directories must already be writable by that UID. On a standard
Docker installation use sudoedit for host edits if needed. Inspect with
`docker compose exec worker ls /memory/projects`.

- global/ contains PREFERENCES.md, RULES.md and LESSONS.md.
- `projects/workspace-<id>/` or `projects/build-<root-task-id>/` contains
  PROJECT.md, ARCHITECTURE.md and DECISIONS.md. Continuations and retries
  share their root when the parent records are available.
- Edit these six notes manually. At build start the worker reads the first
  160 characters of each and up to 480 characters of the latest TASKS.md.
  These are advisory hints. Workspace context packing can omit them.
- Each returned build outcome replaces TASKS.md and writes ``logs/<task>-<attempt>.md``
  with goal excerpt, status and ticket progress. Concurrent completions
  retain independent logs. A killed worker may leave no summary.

The worker adds these notes to local model requests and skips automatic
`farm_history` injection for external roles. Project files, workspace notes
and earlier outputs may still carry information to an external provider.
Keep secrets out of all notes. Global notes are
shared across projects. Logs persist after database cleanup and can be
removed manually. Storage errors produce worker warnings. No Git sync or
extra model calls. This complements the existing in-workspace history.

## Project storage and deletion

The default stack stores project history in PostgreSQL. Download ZIPs and logs before deleting a project. A ZIP contains source files, not a backup of the full history.

In Developer, expand a project under **Projects & versions**. **Delete project** removes its stored versions, reviews, build logs, restarts and checkpoints. **Delete all projects** requires typing `DELETE ALL`. Active or queued builds block removal. Paused builds can be deleted.

Local Markdown memory survives database cleanup. Review it separately before removing any files. Other agents, chat and model weights are outside the project deletion action.
