# Agent Farm

![Foreman & The Miners, the foreman points at two mole developers beside a failed build](docs/assets/foreman-and-the-miners.webp)

**Your own self-hosted team of AI developers, reviewers and project managers.**

Agent Farm runs local models through Ollama. You can also assign external
models to individual roles in Developer, for example a local developer
and a remote code reviewer. External providers are disabled by default.

Give your agents a project, assign different models to different roles
and watch them plan, write code, test, review and repair their work.

Sometimes they even agree with each other.

No paid AI API is required for local inference.

[Support Agent Farm](#support-agent-farm) · [MIT license](LICENSE)

## Compare build performance

Open **Statistics → Builds by worker version** to compare Developer and Workspace
runs separately. Expand **Recent measurements** for the last 30 runs in the
selected period. Use the same task, starting revision, models and settings.
Each group shows medians for passed runs. Pauses and failures count toward runs.
Version means the Agent Farm release in the executing worker, not the project
revision. Rebuild API and worker together after upgrading.

Measurement is on by default. Set `FARM_MEASUREMENTS=0` in .env and recreate
the worker to stop recording. Existing measurements stay in PostgreSQL even
after project deletion. They contain task ID, attempt, timestamp, worker version,
build type, outcome and counters. No prompts, code or responses are archived
by this feature. Older builds are not relabeled.

Wall time covers one returned build attempt, excluding the queue. Hard stops
and crashes without an outcome leave no sample. Model calls include retries
through the Developer chat transport. Request seconds can overlap. Load and
generation times require provider telemetry. Token totals include reported
counts only. No extra inference calls are made.

## Documentation

Start with [installation](#installation) and [your first project](#run-your-first-project).

| I want to… | Read |
|---|---|
| Import code, continue a project, check results or manage memory | [Projects and testing](docs/projects.md) |
| Browse Ollama tags, enable external models or enforce Zero Budget | [Models and providers](docs/external-models.md#models-panel) |
| Track feeds and verify a report | [Monitoring and findings](docs/monitoring.md) |
| Check what changed between releases | [Changelog](CHANGELOG.md) |
| Contribute to Agent Farm | [Contributor instructions](AGENTS.md) |

## Features

- Multi-agent software development
- Project planning and task decomposition
- Up to three developers with automatic handover
- Independent multi-model code reviews
- Final review and automatic failure analysis, with an optional three-model local thinking panel for workspace builds
- Configurable repair budgets and automatic restarts
- Multi-file workspaces and local build memory
- Project versioning, checkpoints and continuation
- Live agent activity and execution logs
- Browser-based testing with Chromium
- Python CLI testing through Pyodide
- Searchable model catalogs
- Optional A/B comparisons of proposed edits and model performance statistics
- Browser regression checks against a saved baseline
- Scheduled agents and findings
- Local AI chat

## Meet the team

| Role | Responsibility |
|---|---|
| Foreman (Sztygar) | Acts as project manager, breaks down tasks and evaluates results |
| Architect | Plans changes across workspace files |
| QA Engineer | Designs checks for workspace tasks |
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

- Ubuntu (primary platform). Other Linux distributions, macOS and WSL2 are unverified. Native Windows is not supported.
- Docker Engine with Docker Compose v2
- Bash
- Python 3
- curl and jq
- Sufficient disk space and memory for your selected models

### Quick start

Clone the repository and enter its directory. Run the installer before
creating any configuration files. It stops if `.env` already exists.

```bash
git clone https://github.com/GregorSamborski/agent-farm.git
cd agent-farm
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
model, builds the containers and runs live installation smoke checks.
These check API/database connectivity, the worker and Ollama, writable storage,
and the offline Chromium and Python runners. No model inference is performed.
Run `bash verify-install.sh` again to check an idle running installation.
The full contributor test suite is separate from the runtime image.

After installation, use [.env.example](.env.example) as a reference.
Add optional settings to the generated `.env` and keep its database password.
See [external models and Zero Budget](docs/external-models.md) for provider setup.

The first installation requires internet access.

### Clean installation beside an existing farm

Use a distinct checkout directory, different host ports, and a distinct
memory directory. Use an unused Compose project name (normally derived
from the checkout directory). Do not share the existing farm's .env,
memory, models or volumes.

```bash
git clone --branch develop https://github.com/GregorSamborski/agent-farm.git agent-farm-clean
cd agent-farm-clean
FARM_PORT=8082 FARM_OLLAMA_PORT=11435 \
  AGENT_FARM_MEMORY_DIR="$HOME/.agent-farm-clean/memory" bash setup.sh
```

Open http://127.0.0.1:8082/. To test inference use
`FARM_URL=http://127.0.0.1:8082 bash demo.sh`. A second model server
requires additional RAM, VRAM and disk space; avoid loading large models
in both installations simultaneously.

If setup fails after generating .env, it preserves the configuration and
volumes. Inspect `docker compose ps` and logs. Retry the failed model pull
or `docker compose up -d --build --wait`, then run `bash verify-install.sh`.
Do not delete existing volumes to retry installation.

### Access the dashboard

- [Dashboard](http://127.0.0.1:8081/)
- [Developer](http://127.0.0.1:8081/developer)
- [API documentation](http://127.0.0.1:8081/docs)

Keep the dashboard on localhost or a trusted private network.
The application is intended for trusted users and should not be
exposed directly to the public internet.

### Choose models

After setup, set `FARM_MODEL_KEY` in your generated `.env` and run
`docker compose up -d` when jobs are idle. Enter that management password
in **Models**. Keep provider API keys in `.env`.

- **Ollama** — Choose **Load catalog**, search for a family, open **View tags** and click **Pull**.
- **Claude, Gemini, Free.ai or OpenAI-compatible API** — [Configure the provider](docs/external-models.md), select **Fetch models** and **Enable** the IDs you want. Return to **Developer** to assign roles. Chat uses local models.
- **Zero Budget · 0 paid tokens** — Select this for one build or set `FARM_ZERO_BUDGET=1` for all Developer builds. Only local Ollama and optional OpenRouter Free are eligible. Free.ai uses balance tokens and is excluded.

External roles can send code, logs and screenshots to providers, even on free routes.
For local-only builds, leave all external roles unassigned.

### Download local models from the terminal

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

## Ordered tasks and QA evidence

List prerequisites first in numbered requests. The manager must copy each task
title once. Workspace restores the requested order with each assignment intact.
If titles cannot be matched, Workspace uses the original steps and primary
developer without the ambiguous checks or directives.

A visible element alone is supporting evidence for a value change. Request
an observable effect, such as a specific updated counter. With autonomy enabled, QA
can isolate malformed mappings and audit batches into individual requests.
A provisional task tag cannot establish direct coverage. Valid negative
findings still stand.

For an invalid ticket draft or an incomplete browser observation, Workspace
can spend one repair per category per ticket to recheck the same candidate.
It rebuilds the patch against the accepted revision and checks its digest.
A disputed failure is reviewed using the original evidence. A stalled edit
loop can try one new diagnosed strategy within the remaining repair budget.
A generated browser scenario starts on a fresh page. If a reproduced initial-state mismatch is disputed and a passing sibling establishes the same interaction, QA can replay that proven setup once on the retained candidate. No original assertions or accepted regression checks are removed; the full acceptance gate still runs.

Use `unchanged_text` and `unchanged_canvas` for sampled stability across a positive wait or an interaction. They compare visible text or a 2D pixel fingerprint to page load or the state before `before_step`. A sampled change fails even if the final value returns to normal. Waits are sampled at up to 20 intervals, so very brief changes can escape detection. Do not supply a value or timeout. Animated decorations also affect canvas comparisons. For explicit timed idle contracts, generated QA must use the requested wait duration before sampled assertions; an assertion timeout or the literal text `unchanged_text` is not that evidence. Where the contract requires idle canvas clicks, check both sampled observables again after the click. Incomplete drafts go back to QA without changing the product to match an invalid test. On Resume, obsolete generated CSS DOM-text drafts from unfinished tickets are archived and replanned against staged source. Saved, accepted, operator and conclusive browser checks are never silently removed.

Relative idle contracts do not prescribe absolute initial counters. A narrow
generated browser idle contract that explicitly requires constant wave, enemy,
countdown and gold values, with no canvas movement or placement before Start,
can be audited from complete sampled Chromium traces. An unsupported extra
numeric snapshot may be archived only when the unfinished generated scenario
already executed the entire required stability proof and failed solely on that
extra value. All remaining assertions must run again; saved tests, operator
checks, explicit numeric goals and independent product failures are protected.

For an intentionally hidden idle status, `unchanged_text` can explicitly use
`"include_hidden": true`. It samples the unique element's nonempty DOM text
when hidden and rendered text when visible, together with visibility. Missing
or empty hidden status is not evidence; a visibility or sampled text change
fails. Explicitly visible checks and existing scenarios retain their original
semantics. An unfinished generated timed-idle draft may use this observation
only after the same visibility gap on both baseline and candidate; the old
scenario and evidence are retained and both sides are checked again.

For games with visible Lives in #status and a unique #overlay, an advance step can opt into `until_loss: true`. The duration is a ceiling. QA samples at most one virtual second apart and stops at zero. Early overlay visibility fails. Missing or unreadable lives and an unreached loss remain unverified. Follow with explicit visibility and message assertions. Short transient changes between samples may be missed. Rebuild the browser and worker together.

Use Preview tasks in the workspace Brief pane to check numbered tasks or cards before submitting. Use 2 to 12 consecutive numbers starting at 1, each on its own line. Indent nested lists and continuation lines. Each task including details may contain up to 450 characters. Leave a blank line before closing instructions. Cards take precedence. Automatic plans are generated at build time. Existing checkpoints retain their original tickets.
In Developer, select the workspace first. Team > Load last team restores the latest submitted or manually saved team in this browser. Use team on a past build copies its roles into the current form. Save team remembers choices without submitting. Review external roles and any unavailable models before starting. Source files, briefs, cards and credentials stay outside the team preset. Zero Budget stays enabled if already active.

The worker image includes Node.js for syntax checks on changed .js, .mjs and .cjs files. Local workers also need Node.js on PATH. The parser reads source through stdin without executing it. Invalid JavaScript discards the staged candidate. Three consecutive syntax failures pause the step. Eligible autonomous tickets with a manager and an existing complete generated browser plan check the accepted workspace first. A passing probe still requires normal QA and acceptance.

Generated interaction selectors must agree with observed element types. If baseline and candidate both time out on a proven contradictory selector, archive that unverified evidence and replan the unfinished scenario; do not silently mark the product as passing. For explicit canvas tower placement requirements, the plan must select a toolbar control, click a valid board point and assert the resulting effect.

A change assertion (`changed_text` or `changed_canvas`) compares with the fresh page unless it specifies `before_step`, the 1-based number of an earlier interaction. For example, an assertion after a reset can compare against the state immediately before the reset. A generated disputed text check can be retried once with that explicit reference only when two runs observe the same comparison. Saved checks and regressions are not rewritten.

For new autonomous workspace builds, QA keeps saved regression cases before editing and compiles new ticket scenarios only after the staged implementation exists. The worker supplies changed paths, bounded source excerpts and candidate controls to the independent QA planner. The planner tests the original acceptance criteria, not the developer's claim of success. Ungrounded bare ID guesses in new drafts are routed to targeted replanning; IDs explicitly required by the contract may still fail against missing product UI. Existing accepted tests, and plans restored from older checkpoints, are not regenerated.

Explicit JavaScript constructor or import assertions in eligible autonomous
tickets use a disposable offline Chromium Web Worker. QA supplies the body of
an async function that returns 1 to 96 observations with unique names and
primitive actual and expected values. The renderer accepts structured arrays,
an object containing an observations array, or JSON text within the existing
12,000-character limit. The worker validates the same observation schema
regardless of transport. The same probe runs against the accepted baseline
and staged candidate, followed by independent coverage review. A malformed
probe or incomplete evidence pauses the current ticket without accepting it
or discarding the staged candidate. Inspect the baseline or candidate probe
diagnostics and use Resume after resolving the QA issue. Retry Step discards
the pending candidate. Rebuild the worker and browser together.

For a single unsplit autonomous ticket, the original user request remains binding through QA and acceptance, even if the manager's ticket is narrower.

Look for QA recovery and Loop guard entries in the build log. Missing proof,
unresolved disputes and checkpoint mismatches can still pause the build.

## Workspace model compatibility

When a model returns native function calls instead of JSON content at the
file selection or exploration stage, the worker translates recognized read
and lookup requests into the same validated workspace operations. Unknown
functions never run. Streaming Ollama and compatible external responses are
supported. The log distinguishes tool calls from empty text replies.

Browser planners can select observed controls by temporary references such
as `@1`. The worker resolves them to element IDs or unique button captions
before validation. References are local to the observation. Saved scenarios
continue to use ordinary selectors. Canvas clicks retain their coordinates.

With Adaptive budgets enabled, a local model that exhausts a higher thinking
level and returns a schema-valid edit on LOW can start future edits on LOW.
This records response format success, not acceptance of the patch. Profiles
are separate for line edits and search/replace, by hardware namespace, model
and requested thinking level. They use the same 30-day expiry as inference
profiles. Disable Adaptive budgets to keep the configured initial level.

## Local inference recovery

Workspace treats Context tokens as a ceiling. Local visual planning and review
start at 8192 tokens and can grow for larger inputs. Coding keeps the configured
context unless a memory error leads to a smaller suitable setting. Prompt size
is estimated, so this cannot guarantee a fit on every GPU.

**Inference diagnostics** shows recent model, operation, context and recovery
events with the project result. An HTTP 500 alone does not confirm GPU exhaustion.
The worker uses the error returned by the endpoint, without access to Docker logs.
It can distinguish reported GPU, host and unspecified memory failures.

With autonomy enabled, a memory failure can trigger a smaller context, then
640px and 448px images. Local visual HTTP 500 responses also permit smaller
payloads. If necessary, visual review uses adjacent pairs with original frame
numbers and can try one other selected local vision model. A pair must prove the
entire target for a pass. Contradictions take priority. No automatic external
provider switch occurs.

The existing database stores successful recovery settings by installation,
model, task type and image count, never prompts or images in the profile.
Profiles expire for reuse after 30 days. Set FARM_HARDWARE_PROFILE in .env to
a different name after changing hardware or replacing a model under the same
tag, then recreate the worker. No new setting is required for a single host.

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

## Support Agent Farm

[Sponsor GregorSamborski on GitHub](https://github.com/sponsors/GregorSamborski)
to help me test local models, reproduce failed builds and improve recovery
when a worker stops halfway through a task.

You can also help by filing a bug report with the model, steps to reproduce
and expected result. Remove credentials and private code before posting.

## License

Agent Farm uses the [MIT License](LICENSE). You can use, modify and distribute
the software commercially. Include the copyright and permission notices in
all copies or substantial portions of the software. Third-party dependencies
and model weights have their own licenses.

## Running regression tests

From the repository root on Python 3.12:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
TEST_DB=sqlite:// AGENT_FARM_MEMORY_DIR="$(mktemp -d)" python -m unittest discover -s tests -t . -v
node tests/test_checkpoint_resume.js
```

For a focused check, use `TEST_DB=sqlite:// python -m unittest tests.test_native_selectors -v`.
The runtime image excludes the tests directory. Regression tests use SQLite and
mocked model/browser responses where applicable. Browser-specific integration
tests require Playwright and an installed Chromium binary set via CHROMIUM_BIN.
CI runs Python, shell/Compose and frontend checks independently; a failure in one
job does not hide the other results.

## Cockpit navigation

Open Dashboard to see active Developer builds among the latest 50 tasks.
In Developer, use Brief for project inputs, Team for models and Execution for
limits. The selected build retains its own settings. Open Follow-up queue on
a workspace build to schedule more work. Model filters and statistics views
do not modify provider settings or measured data.

At the top of a selected Developer build, **Latest Chromium preview** shows the
last available captured frame, including failed browser scenarios. Select the
image to enlarge it. **Enable live output** is optional: starting with the next
model request, local Ollama replies stream their generated content into the
panel. External providers show buffered content after a response completes;
parallel A/B trials are not streamed. The separate thinking field, input
prompts and API credentials are not published by the viewer. Output may still
contain private generated code or echoed secrets: only enable it on a trusted
local network. The viewer keeps bounded 32,000-character tails for the current
and most recent completed response in Redis with a short expiry, not in the
build log. While the viewer lease is renewed, elapsed time advances even during
long model loading or thinking without output. Previous response content is
labelled while the next request waits for text. The Execution log shows actual
chronological worker messages, with structured events when available. Current captures expire after 15 minutes;
saved QA evidence remains unchanged. Token speed is reported only when the
provider supplies actual generation timing. Closing or switching away from a
build stops renewing its viewer lease. The existing terminal viewer is also
available using `docker compose exec worker python -m farm_live`.

The shell mounts repository-owned views from `ui/views/` in separate shadow
roots. Standalone panel URLs still work. Include the whole `ui/` directory
when deploying. Rebuild API and worker together after an update.

Autonomous Workspace builds with Auto split and Automatic QA can divide complex implementation tickets into small verified stages. Each accepted stage becomes a commit, and the final child retains the original parent acceptance criteria. Resume preserves pending work; Retry step discards only the current unaccepted candidate. See [workspace projects](docs/projects.md#small-autonomous-stages).
