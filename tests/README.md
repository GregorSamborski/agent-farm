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

## Known test debt

The cleanup leaves five tests failing on the current recovery architecture:

- `legacy.test_271.Timing.test_dispute`
- `legacy.test_delegation.Handoff.test_qa_forward`
- `legacy.test_recovery.Recovery.test_escalate`
- `legacy.test_recovery.Recovery.test_replay`
- `test_autonomous_recovery.Recovery.test_stalled_worker_uses_new_plan`

These simulations still supply replies for the historical advice/handoff
sequence, whereas the worker can now retain and incrementally repair the
candidate. Adapt the scenarios to the current contract and verify the
end-to-end worker outcomes before removing or replacing them. They remain
enabled in CI; a red result must not be interpreted as a verified release.
