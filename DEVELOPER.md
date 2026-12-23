# Developer 0.6
Upgrade from 0.5.1 with scheduled agents paused and the queue idle.
Extract in the project root and run bash agent-farm-06/install.sh.
Use bash agent-farm-06/install.sh --rollback to restore code after all projects finish.

Open Developer and choose Example, a local model and 0 to 2 repairs.
Each build is a separate task, stored in the shared database, including source, prompt and screenshot.
The planner and generator share one model. Keep projects small to fit the 8192 token context. A revision sends the previous files with the new request. The original task remains intact.
The detail view shows the initial screen as a JPEG. Startup checks run in the offline browser container and exercise Enter, arrow right, arrow down and Space. Passing does not establish feature correctness. The worker retries invalid output and detected project errors within the repair budget. Infrastructure failures require another build.
Review generated files before opening the ZIP contents in a separate offline environment. The archive is untrusted. Do not serve it on the farm origin. No automatic publishing, system commands or package installs. Use this shared service only on a trusted LAN.
