# Contributor tests

Install requirements in a Python 3.12 virtual environment. From the repository root:

```bash
TEST_DB=sqlite:// AGENT_FARM_MEMORY_DIR="$(mktemp -d)" python -m unittest discover -s tests -t . -v
node tests/test_checkpoint_resume.js
```

The Python suite uses local SQLite and scripted model replies. The browser
integration cases require Playwright and a working Chromium executable
(`CHROMIUM_BIN`); without it, those cases are skipped. The installation
checks in `verify-install.sh` instead exercise the running Compose stack.

New regression files are named after the functionality they protect. The
`legacy/` directory still contains useful historical regressions and shared
fixtures such as `test_manager`, `test_workspace_build` and
`test_automatic_qa`. Do not delete that directory wholesale.

## Recovery regression coverage

The recovery simulations use the current candidate-repair protocol rather
than the historical advice/handoff reply sequence. They verify that rejected
changes remain uncommitted, a configured foreman can select a different
developer, every corrected candidate undergoes fresh review and browser
checks, and malformed repairs preserve the last valid candidate. Model
replies and browser reports are simulated; the Git/workspace and SQLite
paths are exercised locally.
