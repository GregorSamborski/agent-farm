# External models in Developer

Build roles can use OpenRouter Free, Free.ai, Anthropic Claude, Google Gemini and one operator-configured Chat Completions provider alongside local Ollama. External calls are disabled by default. Ollama must still be reachable for model discovery. Chat stays local.

## Models panel

1. After setup, add a private management password as `FARM_MODEL_KEY` in the host .env. Pick a different value from every provider key. For external discovery, add the provider API key below. You may leave its model list empty.
2. Drain active jobs and run `docker compose up -d --build api worker`. Both services must use the same release. The API creates the provider_catalogs table at startup.
3. Open **Models**, enter the management password and choose a source. Provider API keys stay on the worker. Use a private connection and give build access only to trusted users.
4. For Ollama choose **Load catalog**, search for a family, open **View tags** and click **Pull** next to the exact version. This downloads weights to disk. The list comes from the public Ollama library pages. If they change or are unreachable, type the local tag manually and use **Pull model**.
5. For Anthropic, Google, Free.ai or OpenAI/custom choose **Fetch models**. The worker lists IDs when it becomes available. Search and click **Enable** to make a model available to all Developer users. Return to Developer to assign roles. Discovery does not run inference. Some listed models may lack chat, vision or structured output support.
6. **Disable** removes a saved selection. IDs pinned in .env must be removed there. Saved selections survive restarts in the database. Drain jobs and disable saved models before changing an endpoint or account. The generic provider slot uses one base URL at a time.

OpenRouter Free has one automatic route. Configure it below. Zero Budget enforcement hides paid models from Developer and blocks fetching or enabling paid catalogs. A busy worker can delay discovery. If refresh fails the previous catalog remains available. When listing is unsupported, use the manual model variables below.

## Zero Budget · 0 paid tokens

Check Zero Budget in Developer or submit a build with `zero_budget: true`. The setting travels with the build brief. For an installation-wide lock on Developer requests, set FARM_ZERO_BUDGET=1 on both API and worker using Compose. Older jobs retain their original settings once the global lock is removed. Drain jobs before changing configuration.

Only local Ollama and the optional [OpenRouter free router](https://openrouter.ai/docs/guides/routing/routers/free-models-router) are eligible. This limits paid inference tokens. Hardware, electricity and network costs remain. Free requests still send data externally. Keep Ollama cloud disabled as in the supplied Compose file.

To enable the free router, add these entries to the ignored host .env file and recreate API and worker with `docker compose up -d --build api worker`.

```dotenv
FARM_ZERO_BUDGET=1
FARM_OPENROUTER_FREE=1
FARM_OPENROUTER_API_KEY=replace-with-openrouter-key
```

Select OpenRouter · Free (API alias `openrouter::openrouter/free`). The underlying model can change between calls. Missing compatible models or exhausted quotas can stop the job. No paid fallback is allowed. To stay local, omit the two OpenRouter settings.

## Free.ai

[Free.ai](https://free.ai/api/) deducts tokens from a shared balance. Zero Budget excludes this provider even when the account has promotional credits. For a separate trial outside Zero Budget, configure the worker key and model IDs in .env and recreate API and worker.

```dotenv
FARM_FREEAI_API_KEY=replace-with-free-ai-key
FARM_FREEAI_MODELS=auto-coding,auto-reasoning
```

Select Free.ai in Developer (for example `free-ai::auto-coding`). The endpoint is fixed at https://api.free.ai/v1/chat/completions. Test schema support with a small non-sensitive task before assigning long builds. Compatibility with every schema and visual input is unverified.

## Anthropic Claude

Use an Anthropic API key and a model ID available to your account. Add these settings to the ignored host .env file. Separate multiple IDs with commas.

```dotenv
FARM_CLAUDE_API_KEY=replace-with-anthropic-key
FARM_CLAUDE_MODELS=replace-with-model-id
```

Drain active jobs and run `docker compose up -d --build api worker`. With Zero Budget off, select **Anthropic Claude** for a role in Developer. API clients use the alias `claude-api::` followed by the exact model ID. Try a short non-sensitive task first and monitor provider costs.

The worker uses the [Messages API](https://platform.claude.com/docs/en/api/messages/create) directly. No custom endpoint is needed. Structured tasks require a model that supports forced tool selection. The worker reads the input of a single farm_reply tool as JSON without executing any tool. Visual QA also requires image support. Zero Budget blocks Claude even when the account has credits.

## Google Gemini

Get a [Gemini API key](https://aistudio.google.com/apikey). Add these two entries to the ignored host .env file. Use a model ID available to your key without the models/ prefix. Separate multiple IDs with commas.

```dotenv
FARM_GEMINI_API_KEY=replace-with-google-key
FARM_GEMINI_MODELS=replace-with-model-id
```

Drain active jobs, then run `docker compose up -d --build api worker`. Refresh Developer and choose **Google Gemini** for a role. Start with one small, non-sensitive task. Monitor usage and quotas in Google AI Studio. To disable Gemini, drain jobs, disable saved Gemini selections in Models, clear both Gemini entries and recreate the services.

The worker uses [Google's Chat Completions endpoint](https://ai.google.dev/gemini-api/docs/openai) with max_tokens. No OpenAI key or custom URL is needed. The generic provider settings below do not affect Gemini. API clients should use the exact alias returned by GET /developer/models (gemini-api:: followed by the model ID). Known Gemini TTS, embedding, native-audio and media-generation IDs are excluded from coding roles even if discovery advertises generateContent. Replace any such model in a saved build before resuming. Choose a model supporting JSON Schema output for structured tasks and image input for visual QA. Test each workflow because supported schemas and model limits vary.

## Other Chat Completions providers

After setup, edit the ignored .env file on the host. Keep existing settings. Replace the sample values and restrict access to the file.

```dotenv
FARM_EXTERNAL_API_KEY=replace-with-provider-key
FARM_EXTERNAL_MODELS=model-id,another-model-id
# FARM_EXTERNAL_BASE_URL=https://provider.example/v1
```

The default base is https://api.openai.com/v1. For another provider, set the HTTPS base and matching key together. The worker appends /chat/completions. Redirects are disabled. Use exact model IDs from the provider. The worker expects Bearer authentication, max_completion_tokens and JSON Schema response_format for structured tasks. Visual QA also requires image_url inputs. Native APIs with different formats need a compatible gateway.

Drain active jobs. Run `docker compose up -d --build api worker`. Open Developer and select an External entry for one role. Leave other roles on local models. Start with a small non-sensitive task and check the result and provider usage. API clients can list options at GET /developer/models and use external:model-id as a role value. Only configured IDs can be used. To disable this provider, drain jobs, disable its saved selections in Models, clear the generic external settings and recreate both services.

## Data and costs

Anyone with build access can use the configured account. Keep the service private and set spending limits at the provider. Retries, delegation, reviews and queued follow-ups may make additional paid calls. Drain jobs before switching providers. Queued model names resolve against the current configuration.

Prompts, project files, workspace notes, diagnostics and screenshots may leave the host. External calls skip automatic farm_history injection. Local agents may still include information from earlier work in their outputs. Review projects for secrets before using mixed teams. The key is passed to the worker environment. Host and Docker administrators can inspect it. Never share expanded Compose output.

External replies are non-streaming. Local thinking controls do not apply. HTTP 401 usually indicates credentials, 429 indicates a request or account limit and 400 may indicate unsupported model parameters. Provider error bodies are discarded.
