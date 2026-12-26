# Working on Agent Farm

These instructions are for contributors changing Agent Farm itself.

## Before editing

1. Confirm the requested branch and its HEAD, local changes if applicable,
   and app.version in api.py. Check the UI version and CHANGELOG.md for releases.
   Do not assume the default branch contains the latest development work.
2. If the owner has authorized a companion notes repository, read its
   AGENTS.md, SESSION_HANDOFF.md and PROJECT_MEMORY.md on its default branch.
   For this project the convention is the same owner and repository name
   with the suffix `-internal`. Record the notes commit you read.
   Use DEVELOPMENT_WORKFLOW.md for releases.
3. Compare the handoff with the actual code. Report discrepancies and resolve
   an ambiguous base before editing. Without notes access, use the public
   code and user-provided context and state what remains unverified.

## During and after work

- Keep public documentation in English. Never copy private notes, sensitive
  logs or credentials into public files, commits, issues or pull requests.
- Run focused checks. Report mocked, skipped and real integration tests
  separately. A published commit does not establish a successful deployment.
- After substantive work, update the authorized private handoff with the
  branch, base and resulting commit, tests, blockers and next action.
  Recheck both heads before writing. Reconcile concurrent edits and use
  a conditional update. Never force-push over a different session.
  If unable to save, give the owner a short handoff in chat.
- For significant architecture changes, update both SESSION_HANDOFF.md
  and PROJECT_MEMORY.md in the authorized notes repository. Keep the code
  map, data flow, configuration and durable decisions current. Check the
  README, relevant guides and .env.example against the implementation.
- The worker's local Markdown memory and generated workspace files are
  separate from contributor notes. They do not synchronize automatically.
