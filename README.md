# Agent Farm

![Foreman & The Miners — the foreman points at two mole developers beside a failed build](docs/assets/foreman-and-the-miners.webp)

**Your own local team of AI developers, reviewers and project managers.**

Agent Farm is a self-hosted platform for experimenting with autonomous
AI agents running on local language models through Ollama.

Give your agents a project, assign different models to different roles
and watch them plan, write code, test, review and repair their work.

Sometimes they even agree with each other.

No paid AI API is required for local inference.

## Documentation

Start with [installation](#installation) and [your first project](#run-your-first-project).

| I want to… | Read |
|---|---|
| Import code, continue a project, check results or manage memory | [Projects and testing](docs/projects.md) |
| Track feeds and verify a report | [Monitoring and findings](docs/monitoring.md) |
| Compare local models | [Benchmarks](docs/benchmarks.md) |
| Check what changed between releases | [Changelog](CHANGELOG.md) |
| Contribute to Agent Farm | [Contributor instructions](AGENTS.md) |

## Features

- Multi-agent software development
- Project planning and task decomposition
- Up to three developers with automatic handover
- Independent multi-model code reviews
- Final review and automatic failure analysis
- Configurable repair budgets and automatic restarts
- Multi-file workspaces and local build memory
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
| Foreman (Sztygar) | Acts as project manager, breaks down tasks and evaluates results |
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

- Ubuntu (primary platform). Other Linux distributions, macOS, WSL2 and native Windows are unverified.
- Docker Engine with Docker Compose v2
- Bash
- Python 3
- curl and jq
- Sufficient disk space and memory for your selected models

### Quick start

Clone the repository and enter its directory. Run the installer before
creating any configuration files. It stops if `.env` already exists.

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

After installation, use [.env.example](.env.example) as a reference.
Add optional settings to the generated `.env` and keep its database password.
See [external models and Zero Budget](docs/external-models.md) for provider setup.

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

## Troubleshooting

```bash
docker compose logs --tail=100 api worker scheduler browser ollama
docker compose exec -T ollama ollama ps
docker compose stop
docker compose start
```

If the dashboard is empty, check the model list and refresh the page. If a build appears stuck, check the current action and worker logs before starting another build. Before upgrading, back up PostgreSQL, workspaces, the models directory and [local build memory](docs/projects.md#local-build-memory).

## Roadmap

- Larger software projects
- Asset generation
- Additional inference providers
- More advanced automated testing
- Improved long-running project coordination

## Project status

Experimental and under active development. Contributions, bug reports and suggestions are welcome.

## Licence

MIT. See [LICENSE](LICENSE).
