# DeepSeek Harness installation (2026-09-15)

User requested keeping both OpenCode and DeepSeek Harness, plus persistent
literature citations and exact supporting excerpts. Installed official npm
@deepseek-ai/dsh@0.1.5-rc.1 under deepseek/install; lockfile pins dependencies.
Isolated home/cache/logs, local-qwen provider to localhost:8000/v1, qwen38,
32K context, 4096 output, off/high thinking, off default. Important fix:
compat.chatTemplateKwargs alone was ignored; qwen-chat-template plus declared
reasoning levels sends enable_thinking=false correctly (CPU mock verified).
No cloud API key configured. Web search still needs provider credentials.

Persistent policy: deepseek/home/AGENTS.md. Requires primary-source retrieval,
claim/source/locator/exact-short-excerpt/interpretation evidence table, honest
access limits and quote licensing. Model-input injection confirmed in mock
request. This is instructions, not deterministic enforcement or proven Qwen
citation reliability; no evidence validator installed.

DeepSeek loopback 3080, optional tsnet port 3080 preserving native token/cookie
and Host/Origin. OpenCode remains 4096. Added deepseek_server.py,
serve_harnesses_rtx.sbatch (both apps, single two-RTX6K vLLM, 10-minute cap),
optional LLM_DEEPSEEK supervisor child and --deepseek proxy flag. Existing
launches and MTP defaults unchanged. Native sign-in link is private; use
.venv/bin/python deepseek/access.py JOB_ID to translate per-job startup URL
to the named tailnet address. No tokens in tracked docs; logs/home mode 0700.

Checks passed: native HTTP auth, tailnet Host cookie and API trust, frontend
HTML/assets; Go proxy native-auth forwarding and WebSocket round trip plus
existing tests; real adapter with synthetic CPU model confirms qwen38,
/v1/chat/completions, 4096 cap, thinking off, 25 tools and citation instructions.
No live Qwen call, iOS visual check or actual literature task. All test
processes stopped. No GPU jobs submitted for this installation.

Full guide: DEEPSEEK.md. Results: deepseek/preflight-results.json,
deepseek/mock-check-results.json. Manifest: deepseek/install-manifest.json.
One CPU check was initially blocked by workspace credits in automatic approval
review; user said continue and the same reviewed operation then succeeded.

## ChatGPT subscription authentication (2026-09-15)

The installed pi-ai adapter has an `openai-codex` provider with ChatGPT
Plus/Pro OAuth and an installed GPT-6 Astra catalog entry. DSH's Models page
does not currently render OAuth flows, so authentication uses pi-ai's headless
device-code login followed by `deepseek/import_pi_auth.mjs`. The importer moves
the grant into the private DSH record `llm-pi-ai/openai-codex` and removes the
temporary `auth.json`. `deepseek/home/settings.yaml` activates the provider but
keeps local Qwen as the default model. Record login and request validation
outcomes here; never record tokens, device codes, or token-bearing URLs.

The device login, private import, and real DSH request all passed. A DSH
headless smoke request to `openai-codex/gpt-6-astra` at reasoning `low` returned
`DSH GPT subscription works`. The first local validation caught that Astra does
not accept reasoning `off`; any Astra selection must use `low` or another level
advertised by the catalog. The durable settings keep `local-qwen/qwen38` as the
default, so this constraint does not affect local serving. The temporary pi-ai
credential file and disposable smoke-test home were deleted. No GPU allocation
was used for OAuth or GPT inference. The existing CPU web/auth preflight also
passed after activation.

## Anthropic/Claude route (2026-09-15, sign-in not completed)

`anthropic: {}` added to `deepseek/home/settings.yaml` next to `openai-codex: {}`
— pi-ai ships `anthropic` as a first-class provider with the same OAuth grant
shape (`type/access/refresh/expires`), so `deepseek/import_pi_auth.mjs` was
generalized to take a provider argument (`node import_pi_auth.mjs anthropic`,
default stays `openai-codex`) instead of hardcoding the record key. Auth
options are a static `ANTHROPIC_API_KEY` or "Anthropic (Claude Pro/Max)" OAuth
(PKCE via `claude.ai/oauth/authorize`, local `127.0.0.1:53692` callback, or a
`manual_code` paste-back fallback — see
`deepseek/install/node_modules/@earendil-works/pi-ai/dist/auth/oauth/anthropic.js`).
Sign-in flow mirrors `openai-codex`: `install/node_modules/.bin/pi-ai login
anthropic` then `node import_pi_auth.mjs anthropic`, storing the grant at
`llm-pi-ai/anthropic`. `deepseek/preflight.py` passed with the new route
present, confirming settings.yaml still parses and DSH still starts.

**Sign-in completed live (2026-09-15).** Ran `pi-ai login anthropic` inside a
`tmux` session so it could sit mid-prompt across separate tool calls; posted
the printed `claude.ai/oauth/authorize` URL to the user, who approved it and
sent back the (expectedly failed-to-load) `http://localhost:53692/callback?
code=...&state=...` redirect. Prefixing that with `http://` before feeding it
to the waiting prompt made `pi-ai`'s URL parser extract `code`/`state`
reliably (its fallback string-split parser is less forgiving of the bare
`localhost:port/path` form). Token exchange succeeded; `import_pi_auth.mjs
anthropic` moved the grant into `llm-pi-ai/anthropic`, mode 600, confirmed.
Validated with a real request: a disposable `DSH_HOME` (symlinked
`profiles/`, copied `.credentials.yaml`, minimal `settings.yaml` selecting
`anthropic`/`claude-haiku-4-5`) ran `dsh --profile headless` with
`DSH_TELEMETRY_MODE=DISABLED`/`DSH_PERMISSION_MODE=read-only` and got back
the exact requested text. `claude-haiku-4-5` was picked because its pi-ai
catalog entry has no `thinkingLevelMap`, avoiding the kind of
reasoning-effort rejection GPT-6 Astra hit earlier. `mktemp -d`'s default
`/scratch/slurm-<jobid>/...` does not persist across separate tool-call
invocations on this cluster — build any disposable state under `/vast`
instead. Durable `deepseek/home/settings.yaml` is unchanged; local Qwen
remains the default model.
