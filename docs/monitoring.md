# Monitoring and findings

[Back to the README](../README.md)

## Schedule a source

Use **Agents** to schedule work and inspect run history. **Findings** lists individual reports. For feeds, changes to the title, link or summary can trigger another analysis. An edit to the article alone may go unnoticed.

## Choose a fetch mode

| Mode | Behavior |
|---|---|
| HTTP | Read the response without running browser scripts. |
| Auto | Try Chromium for short pages that appear to depend on scripts. |
| Browser | Request rendering for accessible HTML. |

Chromium runs without direct network access. The worker relays limited same-origin GET requests for scripts and data. Sites that require third-party scripts, authentication or challenges may fail.

## Verify a report

1. Filter findings by agent or minimum score. Check the run for errors and warnings.
2. Check the source. **RSS only** means the analysis used the feed summary when the article was unavailable or too short. The analyst receives up to 10,500 characters of cleaned text.
3. Compare the draft and reviewer feedback with the original. The reviewer defaults to the analyst model unless you select another. A literal quote can match even when the conclusion is wrong.
4. Verify names, numbers, dates and units before publishing. Treat retrieved content as untrusted.

Read, saved and dismissed states are shared. Deleting an agent also removes its saved findings. Keep a separate copy of reports you need.
