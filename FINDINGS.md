# Agent Farm 0.4

The existing Agents tab schedules work. Findings lists individual reports from new runs. Previous run history remains under Agents. First run after upgrade checks the current feed window again. Seen entries use a versioned fingerprint based on the feed title, link and summary. A change to article text alone does not trigger a new fetch. Clone an agent to start with empty memory.

Each new entry is analysed separately. Static HTML uses the configured page. Linked RSS/Atom entries use the extracted article when available. Only public IPv4 HTTP(S) is supported. No scripts, authentication or paywall access. A failed or short article falls back to the feed and is marked RSS only. The first 10500 characters of cleaned text go to the model. The excerpt label identifies longer documents. Context limits may further reduce input.

The selected local model produces a structured draft with a relevance score, then reviews its own draft against the supplied text. The application checks whether the quoted string literally occurs in that text. A match does not establish that the draft is true. Read the original before publication. Source text is untrusted. Do not expose this shared unauthenticated console beyond trusted clients.

Run details show elapsed seconds, input and output tokens and generation speed from Ollama. Timing excludes queue wait. Failed items are excluded from memory. Partial runs may include errors. Findings are sorted by score or time with a minimum score and per-agent filters. Read, unread, saved and dismissed are shared states. Deleting the agent also deletes its findings, including saved entries.

Rollback restores the backed-up code. It leaves the added database table intact. Complete pending work before switching versions. If publishing the project, commit the updated source files and FINDINGS.md. Keep the installer and rollback directory outside Git.
