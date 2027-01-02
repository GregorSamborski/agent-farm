# Projects and testing

[Back to the README](../README.md)

## Choose a starting point

- For a small project, open **Developer**, choose Web or Python CLI and describe one observable result. Start with a single model.
- For existing files, choose the project type first. **Import version** saves a base. **Build with selected files** imports the base and starts a build.
- For a persistent multi-file project, open **Workspaces**, create or select a workspace, then choose it as the source in Developer. Review the accepted changes in Workspaces.

## Working with a team

Use [Models](external-models.md#models-panel) to enable providers before assigning roles. Zero Budget limits paid tokens. For a build that keeps inference on the host, select local Ollama models for every role, including backups and the review panel.

Select a model for **Foreman (Sztygar)**, the project manager, to enable additional developers. Choose a reviewer for code review and a final reviewer for failure analysis and final checks. For an autonomous workspace with a foreman, optionally enable **Final review panel (three local thinking models)** in Team; the final reviewer selection still controls ordinary failure analysis. Start with zero automatic restarts. Each restart gets its own time and repair budget.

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

With Autonomy, the worker also records bounded recovery outcomes in
`recovery-outcomes-v1.json` in the workspace memory directory. Before
choosing a recovery capability, the foreman reads compatible outcomes:
same candidate, accepted head, task contract, observed incident, scope and
capability. An identical ineffective capability is excluded; verified outcomes
are useful guidance, not acceptance proof. Inconclusive results and related
or legacy history are advisory, not a blacklist. Local history is not sent
automatically to external fallback models.

## Role effectiveness and auto assignment

Statistics retains the existing developer ranking and shows role effectiveness
separately. A verified test that detects a real product defect is useful QA
work. Independent approvals/audits with valid measured proof and corroborated
source concerns contribute evidence; disputed or unresolved results do not
count as passes. Rejected tests and observed ineffective foreman decisions are
negative workflow observations. Unresolved decisions are neutral, not proof of
incompetence. Role points use smoothed useful/rejected counts; response format
scores are provisional and not evidence of correctness. Roles without
independently settled outcomes remain unrated for quality. New archived outcomes
are deduplicated across resumed checkpoints; old archives may only have format
activity and developer attempts.

Use **Auto assign team** in Developer to preview a team from eligible installed
models and, only if All recovery models is selected, configured external models
(subject to Zero Budget). The preview fills the existing form without starting
a build or changing paused work. It replaces the existing fallback assignments.
QA author and reviewer prefer distinct local identities; optional slots are
left blank when there are not enough eligible models. Review the team before
submitting. Existing independence requirements still apply.

Under Autonomy and Delegation, three consecutive settled ineffective or
unverified recovery decisions by the same actual foreman can trigger a
performance rotation to an eligible different local model. Up to two such
rotations per ticket; partial progress is not acceptance, transport failures do
not independently lower role quality, and no new decision/repair budget is
granted. Explicitly configured team and Local/All rescue policy constrain which
models may take over. Earlier decisions and candidate evidence remain intact.

## Project storage and deletion

The default stack stores project history in PostgreSQL. Download ZIPs and logs before deleting a project. A ZIP contains source files, not a backup of the full history.

In Developer, expand a project under **Projects & versions**. **Delete project** removes its stored versions, reviews, build logs, restarts and checkpoints. **Delete all projects** requires typing `DELETE ALL`. Active or queued builds block removal. Paused builds can be deleted.

Local Markdown memory survives database cleanup. Review it separately before removing any files. Other agents, chat and model weights are outside the project deletion action.

### Small autonomous stages

With Auto split, Autonomy and Automatic QA enabled, a complex unfinished workspace ticket can be divided into two to five sequential implementation stages. Numbered user tasks keep their original order and acceptance requirements. The final child verifies the complete parent contract. This is not a new backlog and does not change explicit operator cards or mandatory directives. Each accepted child creates a Git commit and updates project memory; later children read that accepted tree and receive the earlier child commits and checks. Accepted sibling browser and module checks are rerun before later sibling acceptance.

Resume retains a staged candidate. Retry step discards only the unfinished candidate, renews its budget and can trigger decomposition after repeated attempts. Already accepted stages remain committed. In the case of explicit deterministic internal simulation, the worker can use independently audited module measurements; generated loss-to-wave HUD proxies cannot establish spawn composition. Saved regression cases and accepted evidence remain protected. A new stage still needs executable evidence and ordinary review.

For a temporary JavaScript module test, the worker parses the wrapper with Node.js without executing source and checks that the body has an explicit return. Real observations still come from offline Chromium. A local QA author can correct a rejected draft once, then another configured local author can attempt the same check. The replacement receives the rejected program and failure, while input trees remain fixed. Up to four attempts are allowed per pass; known invalid identical drafts are not rerun. A separately selected local auditor must verify real behavior and baseline differences. Resume preserves the staged candidate and may rotate the test author. If evidence remains inconclusive, the build pauses rather than accepting or rewriting the product.

When a module probe runs successfully against both trees but an auditor identifies missing coverage, the next author receives that measured draft and a specific repair request. Repairs are one to six exact, uniquely matching snippet replacements in the temporary test only. Invalid repairs do not erase the measured base. The updated test must again pass preflight, baseline and candidate measurement, and independent audit. Resume can recover the measured draft from the previous checkpoint. The local author order uses recorded independently accepted tests, measured attempts and invalid drafts within the current build; it does not rank model names or change product-code ownership. Local module generation and audit use one inference request each, capped at 120 seconds or the shorter configured/build budget, without nested generation or transport retries. Known duplicate drafts, truncated/empty replies and request timeouts trigger immediate author handoff. Other QA and developer request policies are unchanged.

Direct JavaScript module QA now processes one test contract at a time. A draft is stored as PENDING_REVIEW and checked for syntax and independent legitimacy before the offline harness can execute it. APPROVED means the test is required, not that the product passed. REJECTED includes the test fingerprint and a concrete reason, scoped to the staged revision. UNVERIFIED preserves pending or approved work when measurement or review is unavailable. The harness stores bounded baseline/candidate observation rows; only independent post-measurement review can establish VERIFIED_PASS or VERIFIED_FAIL. The approved author and the product author cannot audit that test. If a valid test proves a product failure, its body and expected observations remain required across subsequent candidate edits. Re-review the contract on a changed candidate without reauthoring it; a disputed previously verified requirement remains required until independently adjudicated replacement evidence is accepted. Resume keeps outstanding work and earlier accepted module regressions. The worker will not subdivide a stage with an outstanding module case or substitute other QA for it. The worker now proposes normally two to four focused obligations (at most six for new plans) and independently reviews individual obligations and combined coverage before writing any test. Valid obligations survive a rejected plan; one bounded correction or reviewer handoff is attempted before pausing. Each obligation is implemented and independently reviewed one at a time. A change obligation must fail on the baseline, whereas a preservation obligation must pass on the baseline. The worker runs the remaining obligations even after a verified product failure and reports confirmed failures together. Unverified tests never count as a pass. A revised candidate reuses and reruns the verified test programs, including previously passing cases. Open Stage tests on each Developer queue ticket to inspect test status, approval, rejection details and assigned browser checks. Existing approved legacy module tests remain required. Browser QA still runs its existing case batch and uses its existing drafting/review pipeline; independent per-case browser draft approval is not included in this change.

New focused plans include actual accepted and candidate module inventories and bounded numbered source excerpts. A reviewer must ground every retained obligation's preserve/change classification with a visible accepted source reference (or a truly new module absent from the accepted inventory). This is plan approval, not a runtime verdict. Existing approved plans are not reopened routinely. If an independently approved test runs on both trees with identical expectations but the baseline result contradicts the category, a different eligible local reviewer may challenge that one unfinished assumption against the original stage contract, actual source and recorded observations. A test defect is not a reason to change classification. A justified reclassification retains the exact obligation, old measurements, rejection and diagnosis, and requires fresh independent approval, pair execution and audit of the same test. A protected or disputed proof and the final required change obligation cannot be removed through this mechanism. Decisions are retained per accepted head, displayed under Stage tests, and supplied to subsequent test recovery. No review of already settled sibling cases or automatic acceptance is introduced.

For focused module obligations, long changed files include bounded windows of actual changed code. Reviewers must not infer missing behavior from clipped excerpts. A source contract concern requires a literal candidate quote and corroboration by a second local reviewer independent of the test author, product author and first reviewer. Such a test remains UNVERIFIED, not a measured failure. Remaining obligations run before the existing candidate repair decision; all required checks are reviewed and measured on the revised candidate. Unsupported concerns stay unverified.

After two distinct semantic rejections on the same focused obligation and candidate, the next draft requires a diagnostic review. The reviewer receives the actual rejected drafts and bounded measurements, and must propose a concrete new test strategy or a source concern that passes the existing independent corroboration gate. The revised strategy permits two further draft attempts on that revision; exhaustion leaves the obligation unverified instead of repeating indefinitely across Resume. Transport failures are not semantic rejections. The per-obligation author and reviewer packets omit the competing parent checklist (full coverage was already reviewed at plan time). Preservation checks receive bounded accepted-source excerpts and must measure equivalent existing behavior, not require new labels or behavior on baseline. All pre-execution and observed-evidence gates remain required.

For direct module test suites, a model transport timeout or connection failure excludes that model from the remaining obligation checks in the current pass. When possible, another independent local reviewer reviews the same retained test. If none is eligible, the test remains unverified; change model assignments on Resume. The 120-second per-request limit and independent approval remain unchanged.

### Autonomous recovery of focused module tests

Proof audits select the required passing test by fingerprint and current candidate and baseline revision. Auditors can cite worker-generated test blocks. Reclassified cases require an independent assessment of the cited baseline evidence before acceptance. A retained category with a measured comparison rejection can trigger one focused correction on that revision. Existing disputes and expectations remain subject to replacement audit.

Reviewers can select worker-generated evidence IDs for baseline and candidate excerpts. The worker checks the selected text against actual source. A malformed module recovery choice after correction permits one temporary handoff to an eligible local foreman when delegation is enabled. Existing decision budgets and proof requirements still apply.

An unmeasured disputed probe no longer blocks review of a separate measured baseline contradiction. The reviewer can commission one focused correction. Existing disputes remain required until independent replacement audit. For repeated disputed failures the foreman can request a production source investigation. A second independent reviewer must confirm the same visible code before developer repair.

After the ordinary suite pass, an exhausted test diagnosis is sent to the existing foreman recovery controller. The foreman may commission one fresh focused draft from an eligible local author or request a new independent source-versus-test diagnosis. Every draft still requires independent approval, baseline and candidate measurements, and coverage audit. The existing per-scope decision ledger bounds recovery across Resume; other obligations retain their results. Previously diagnosed proofs from an unfinished stage that predate this change receive an independent re-review. A disputed protected proof stays unverified and is never silently discarded or accepted.

A diagnosed PASS on an unfinished stage receives independent evidence review, including proofs generated during recovery. Independently challenged tests are DISPUTED, retaining their original proof, observations and required status. The existing foreman recovery controller chooses a new draft or fresh diagnosis. A replacement passes normal independent preflight, baseline and candidate execution, and coverage audit, followed by explicit independent mapping of every old observation to an unchanged expectation or a documented invalid observation. Only then is the prior test SUPERSEDED; accepted stages are untouched. A retained approved test blocked by execution can receive a new independent contract review, but a timeout alone never invalidates it.

Local model connection and stream timeouts now use the same build-level availability ledger across workspace roles. Explicit Resume reconsiders local transport availability; provider rate-limit cooldowns remain time-based. After a failed foreman test-draft recovery, further attempts require a focused, independently grounded classification. A source concern needs literal candidate evidence and corroboration before the existing developer repair route; a test correction needs a supported production entry point and setup. An uncertain diagnosis never authorizes product edits or a PASS. Module execution reports actual worker or blocked-resource errors when available.
Invalid triage source quotes receive one bounded correction before independent
corroboration; a stalled direct import is checked against the actual executed
revision's path inventory before its review can approve it. With Delegation
and the Local or All recovery pool enabled, focused QA may explicitly select
up to four additional eligible installed local models. Author, approver, auditor
and product-owner separation remains mandatory; no remote QA substitute or
silent fallback is used. For repeated focused diagnosis and independent source
confirmation the worker now numbers the visible source excerpt lines; a model
can return path and short inclusive line_start/line_end. The worker resolves them
to exact current source text and rejects absent, clipped, mismatched or redacted
evidence. These are excerpt line IDs, not repository file line numbers; existing
literal-quote replies remain compatible.

When a candidate changes, a retained dispute without an active replacement
enters the ordinary unverified recovery queue instead of remaining PENDING.
The focused foreman decision cap follows the candidate revision; previous
decisions and disputed evidence remain in the ledger and prior strategies
remain visible to the foreman. Resume of the same revision does not renew
the cap. Independent evidence re-review can hand off the same recorded test
and observations once after a transport failure to another eligible local
reviewer. An adverse verdict or invalid response is not a transport retry.
No test is accepted or invalidated simply because an auditor timed out.


## Independent final review panel (optional)

This applies to the final workspace stage, after normal acceptance and required
checks. Existing intermediate reviews, non-workspace builds, and failure
analysis are unchanged. The feature is off by default, including for old
checkpoints. Enable it when starting the build or through the model settings
on Resume. It requires a foreman and Autonomy. The selected recovery pool
still governs discovery: Assigned team uses configured roles and reviewer
backups; Local/All with Delegation also allows installed local models. No
external or cloud reviewer is used, even with All selected. The current
candidate's author is excluded. On a read-only final stage, the last known
accepted writer is excluded instead.

The worker ranks eligible local reviewers by existing reviewer quality
statistics (format-only observations and configured ordering when quality
history is sparse). Thinking must be supported and explicitly enabled at the
strongest available setting. The strict panel call never silently downgrades
or retries without thinking. It replaces a timed-out, unavailable or invalid
responder using the shared recovery policy and remaining eligible local pool;
actual negative or uncertain opinions are retained. The usual build deadline
and per-call timeout apply. If three valid opinions cannot be obtained, the
candidate remains pending. Resume retains valid votes on identical source and
substantive evidence; new source or changed measured evidence requires fresh
opinions. All three are required even if the first two agree.

A pass or repair majority is two of three. An unsure vote is a valid opinion
but not a pass; a split or unsure majority requires additional evidence and
operator review. A majority cannot waive failed/missing required QA or
mandatory visual evidence. Each reviewer records their decision, evidence
summary and focused proposal (mandatory for repair/unsure) without seeing other
votes. The ticket's final_review_panels ledger, saved after every vote in the
normal checkpoint and JSON export, displays all opinions and replacements in
the Developer build view. The compact export carries the latest round; the
full export retains earlier rounds. For a repair majority on a staged
candidate, the existing foreman repair controller receives all proposals and
the majority verdict; the developer gets the chosen repair and evidence via
the existing bounded repair route. It does not roll back accepted Git commits.
A read-only last step cannot edit accepted work; a negative panel retains
findings and pauses for a scoped FIX task. Voting agreement itself does not
earn semantic reviewer quality points. Actual visual frames remain with the
existing local visual observer, and panel members see the documented
observations rather than images. Explicitly turn the panel off on Resume to
return to the old single-reviewer route; Accept with warnings cannot silently
bypass an enabled panel.
