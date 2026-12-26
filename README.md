# Agent Farm

**Your own local team of AI developers, reviewers and project managers.**

Agent Farm is a self-hosted platform for experimenting with autonomous
AI agents running on local language models through Ollama.

Give your agents a project, assign different models to different roles
and watch them plan, write code, test, review and repair their work.

Sometimes they even agree with each other.

No paid AI API is required for local inference.

## Features

- Multi-agent software development
- Project planning and task decomposition
- Up to three developers with automatic handover
- Independent multi-model code reviews
- Final review and automatic failure analysis
- Configurable repair budgets and automatic restarts
- Project versioning, checkpoints and continuation
- Live agent activity and execution logs
- Browser-based testing with Chromium
- Python CLI testing through Pyodide
- Local model management and benchmarking
- Scheduled agents and findings
- Local AI chat

## Meet the team

| Role | Responsibility |
|---|---|
| Project Manager (Sztygar) | Breaks down tasks and evaluates results |
| Developer | Implements changes |
| Second Developer | Takes over when the first developer gets stuck |
| Third Developer | Provides another attempt with a different model |
| Code Reviewer | Identifies bugs and implementation problems |
| Final Reviewer | Evaluates the result and investigates failures |

Sztygar is the Polish word for a mining foreman.
Considering how much work the GPU does, the name seemed appropriate.

## Supported projects

- Offline HTML, CSS and JavaScript applications
- Canvas games
- Python command-line programs

Agent Farm is experimental. Passing automated checks does not guarantee
that generated software works correctly. Inspect generated code before
running it outside the test environment.

## Technology stack

- Python 3.12
- FastAPI
- PostgreSQL
- Redis
- Celery
- Ollama
- Playwright and Chromium
- Pyodide
- Docker Compose

## Installation

### Requirements

- Linux
- Docker Engine with Docker Compose v2
- Bash
- Python 3
- curl and jq
- Sufficient disk space and memory for your selected models

### Quick start

Clone the repository and enter its directory.

```bash
bash setup.sh
```

The interactive installer lets you select an inference backend
and a default language model.

| Backend | Configuration |
|---|---|
| CPU | Default |
| AMD GPU | ROCm |
| NVIDIA GPU | NVIDIA Container Toolkit required |

GPU acceleration requires compatible hardware and host drivers.
The NVIDIA configuration has not yet been hardware-tested.

The installer generates a database password, downloads the selected
model, builds the containers and runs the unit tests.

The first installation requires internet access.

### Access the dashboard

- [Dashboard](http://127.0.0.1:8081/)
- [Developer](http://127.0.0.1:8081/developer)
- [API documentation](http://127.0.0.1:8081/docs)

Keep the dashboard on localhost or a trusted private network.
The application is intended for trusted users and should not be
exposed directly to the public internet.

### Download additional models

```bash
docker compose exec ollama ollama pull qwen3:8b
docker compose exec ollama ollama list
```

### Run your first project

Open Developer, select a model and try the following brief.

> Build a small offline counter with Increase and Reset buttons.
> Start at zero. Each click on Increase adds one.
> Reset returns the counter to zero.

For your first project, leave the manager, reviewers and additional
game-specific checks disabled.

Once the project completes, inspect the screenshot, source files
and execution log.

### Test model inference

```bash
bash demo.sh
```

This runs a structured data extraction example. Results depend on
the selected model.

## Working with a team

Select a project manager to enable additional developers. Choose a reviewer for code review and a final reviewer for failure analysis and final checks. Start with zero automatic restarts. Each restart gets its own time and repair budget.

- **Continue** resumes the saved plan.
- **Revise project** starts a new brief from the selected version.
- **Reset plan** keeps the files and creates a fresh plan from the brief.
- **Orbit QA** expects specific spaceship game state. Leave it off for other projects.
- **Export log** exports one build. Follow the restart link to inspect the next attempt.

## Project storage and deletion

The default stack stores project history in PostgreSQL. Download any ZIPs and logs you want to keep before deleting a project. A ZIP contains source files, not a restorable copy of the complete history.

In Developer, expand a project under Projects & versions. Delete project permanently removes all its versions, reviews, logs, restarts and checkpoints. Delete all projects requires typing `DELETE ALL`. Active or queued builds block removal. Paused builds can be deleted. Other agents, chat, benchmarks and model weights are outside this action.

## Troubleshooting

```bash
docker compose logs --tail=100 api worker scheduler browser ollama
docker compose exec -T ollama ollama ps
docker compose stop
docker compose start
```

If the dashboard is empty, check the model list and refresh the page. If a build appears stuck, check the current action and worker logs before starting another build. Keep the database volume and the local models directory when upgrading.

## Roadmap

- Multi-file project workspaces
- Larger software projects
- Asset generation
- Additional inference providers
- More advanced automated testing
- Improved long-running project coordination

## Project status

Experimental and under active development.

Contributions, bug reports and suggestions are welcome.

## Licence

MIT. See [LICENSE](LICENSE).

## Roadmap

- Multi-file project workspaces
- Larger software projects
- Asset generation
- Additional inference providers
- More advanced automated testing
- Improved long-running project coordination

## Project status

Experimental and under active development.

Contributions, bug reports and suggestions are welcome.

## Licence

MIT. See [LICENSE](LICENSE).

## Local build memory (0.29.3)

On Ubuntu, rebuild with `docker compose up -d --build`. The worker mounts
`~/.agent-farm/memory` at `/memory`. To relocate it, set
`AGENT_FARM_MEMORY_DIR` to an absolute host directory in your shell or
Compose .env. Use a dedicated directory outside your repositories.
Compose creates missing global and projects directories for UID 10001.
Existing directories must already be writable by that UID. On a standard
Docker installation use sudoedit for host edits if needed. Inspect with
`docker compose exec worker ls /memory/projects`.

- global/ contains PREFERENCES.md, RULES.md and LESSONS.md.
- projects/workspace-<id>/ or projects/build-<root-task-id>/ contains
  PROJECT.md, ARCHITECTURE.md and DECISIONS.md. Continuations and retries
  share their root when the parent records are available.
- Edit these six notes manually. At build start the team reads the first
  160 characters of each and up to 480 characters of the latest TASKS.md.
  These are advisory hints. Workspace context packing can omit them.
- Each returned build outcome replaces TASKS.md and writes logs/<task>-<attempt>.md
  with goal excerpt, status and ticket progress. Concurrent completions
  retain independent logs. A killed worker may leave no summary.

Notes go into model requests. Keep secrets out of them. Global notes are
shared across projects. Logs persist after database cleanup and can be
removed manually. Storage errors produce worker warnings. No Git sync or
extra model calls. This complements the existing in-workspace history.
