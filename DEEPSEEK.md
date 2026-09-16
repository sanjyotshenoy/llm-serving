# DeepSeek Harness alongside OpenCode

Installed 2026-09-15 under `/vast/djishnu/sanjyot-vast/llm-serving/deepseek`.
Official npm package `@deepseek-ai/dsh@0.1.5-rc.1`; exact transitive versions
and registry integrity hashes are in `install/package-lock.json`. Installation
manifest: `deepseek/install-manifest.json`. Node 24.4.1 uses the existing shared
cluster installation. This is an upstream developer-preview release.

## Launch both harnesses

From the LLM project directory, when a GPU serving session is wanted:

```bash
cd /vast/djishnu/sanjyot-vast/llm-serving
env -u SLURM_MEM_PER_CPU -u SLURM_MEM_PER_GPU sbatch --parsable serve_harnesses_rtx.sbatch
```

This allocates **two RTX6Ks on one node for at most ten minutes**, sharing one
vLLM/Qwen server between both harnesses. No requeue or automatic retry. The
supervisor stops all services if any exits, and cleans up both harnesses, vLLM,
and Tailscale at session end. Existing OpenCode-only launch scripts still work.
The vLLM serving configuration is unchanged; this installation does not enable
MTP. No GPU jobs were started to install or check DeepSeek Harness.

With the phone connected to the same tailnet:

- OpenCode: `http://pitt-qwen-svs64.tail079ecc.ts.net:4096`, existing username/password.
- DeepSeek: `http://pitt-qwen-svs64.tail079ecc.ts.net:3080`, its own native login.

DeepSeek uses a process-specific sign-in link to issue a browser cookie. After
startup, print that private link with:

```bash
.venv/bin/python deepseek/access.py JOB_ID
```

Open the printed link on your phone. Treat the token URL as a password; do not
paste it into public logs or documentation. The token-bearing startup output
is stored under the private `deepseek/logs/server-JOB_ID.log`. Cookies are
bound to the hostname, so use the named tailnet URL consistently. DeepSeek is
loopback-bound on the cluster, and the tsnet proxy exposes only its explicit
port. Native cookie authentication and Host/Origin checks remain enabled.

These URLs are only reachable during an active combined serving job. Installing
the harness does not leave an always-on server. Both apps can use Qwen, but
simultaneous requests share GPU capacity and will differ from single-request
benchmark rates. The first DeepSeek visit may require selecting/adding the
`llm-serving` workspace in the UI.

## Qwen configuration

`deepseek/home/settings.yaml` configures:

- Provider `local-qwen`, model `qwen38`, `http://127.0.0.1:8000/v1`.
- OpenAI Chat Completions protocol, 32,768-token context, 4,096 output cap.
- Text only; thinking off by default, with `off`/`high` choices. The adapter's
  `qwen-chat-template` format sends the model's `enable_thinking` template flag.
- No automatic model-request retries. The local API key value is a placeholder,
  not a cloud credential.
- Provider `openai-codex` uses ChatGPT Plus/Pro OAuth from DSH's private
  credential record. Its installed catalog includes GPT-6 Astra. The local
  Qwen model remains the default; select `openai-codex` and `gpt-6-astra` from
  the model picker when subscription-backed GPT is wanted.
- Provider `anthropic` (added 2026-09-15) uses pi-ai's installed Anthropic
  catalog (Claude Fable/Sonnet/Opus/Haiku 5.x). Auth resolves the same way as
  `openai-codex`: OAuth (Claude Pro/Max subscription) or a static
  `ANTHROPIC_API_KEY`, either stored under `llm-pi-ai/anthropic` in DSH's
  private credential record. The local Qwen model remains the default; select
  `anthropic` and a model id such as `claude-sonnet-5` from the model picker.

The current Models settings page only accepts API keys and cannot start OAuth
conversations. Re-authenticate from the cluster with pi-ai's login flow, then
import the grant without printing it:

```bash
cd /vast/djishnu/sanjyot-vast/llm-serving/deepseek
install/node_modules/.bin/pi-ai login openai-codex   # or: login anthropic
# openai-codex: choose "Device code login (headless)" and complete the shown browser step.
# anthropic: choose "Claude Pro/Max", open the printed claude.ai authorize URL,
# then paste the redirected code/URL back at the "manual_code" prompt.
node import_pi_auth.mjs                # imports openai-codex (default)
node import_pi_auth.mjs anthropic      # imports anthropic
```

The importer writes `llm-pi-ai/<provider>` into the owner-only DSH credential
store and deletes the temporary `auth.json` copy. OAuth refresh happens through
the DSH/pi-ai credential adapter. Never put either credential file in logs or
documentation.

Validated 2026-09-15 with a real DSH headless request to
`openai-codex/gpt-6-astra`; the subscription-backed response succeeded. Select
`low` or a higher advertised reasoning level for Astra because this adapter
rejects `off`. This cloud request does not require a Slurm GPU allocation or a
running local vLLM service.

**Anthropic/Claude route added 2026-09-15, sign-in not yet completed.**
`anthropic: {}` is active in `deepseek/home/settings.yaml` and
`import_pi_auth.mjs` now takes a provider argument (`anthropic` or the default
`openai-codex`); this was verified against the real grant-validation and
record-write logic, and the existing CPU web/auth preflight still passes with
the new route present. Signing in (`pi-ai login anthropic`) requires a live
browser step the user must complete themselves — it was not run to
completion in this session, so no `llm-pi-ai/anthropic` credential exists yet
and no real Claude request has been validated through DSH.

`deepseek_server.py` pins DSH_HOME and cache paths here, sets the placeholder
`DSH_VLLM_API_KEY`, and removes inherited DeepSeek/OpenAI/Anthropic API keys.
The local-Qwen route remains the selected default, and the subscription-backed
`openai-codex` catalog is also configured for per-session selection.

For a CPU-only frontend session alongside an already available local endpoint:

```bash
.venv/bin/python deepseek_server.py
```

This launches the loopback UI only, not vLLM or Tailscale. Stop with Ctrl-C.

## Your control over research behavior

Persistent personal instructions are in **`deepseek/home/AGENTS.md`**. DeepSeek
loads this user-global file into new sessions, along with applicable workspace
instructions. The installed policy requires literature claims to have:

| Claim | Source and URL/DOI | Page/section/figure | Exact supporting excerpt | Interpretation/limitations |
|---|---|---|---|---|
| One supported assertion | Primary paper, title/year | Retrievable locator | Short text actually read | Reported result versus inference |

The policy requires opening primary sources, reporting abstract-only access,
checking numerical conditions, marking unsupported claims, and respecting
licenses and quotation limits. Exact excerpts must not be invented or silently
rewritten. It requests an auditable evidence record, not hidden model reasoning.
The policy applies to literature tasks; it does not force citation tables onto
routine coding replies. Edit this file to change your default requirements.
Start a new session after editing to reliably load the changed global policy.

Control layers available:

1. **Instructions:** global/project guidance, task prompts, reusable skills.
2. **Configuration:** model route, thinking, context/output limits, tools,
   permission policies and agent presets.
3. **Plugins/code:** custom retrieval tools, result transforms, and validators.

Instructions are best-effort model guidance. The CPU check confirms the policy
is actually sent to the model, not that Qwen will always obey it. No automatic
citation validator was installed. A stricter follow-up could require structured
claim/evidence records and check exact excerpts against retrieved documents;
text matches alone do not establish that an excerpt supports a claim.

**Web search is not configured with credentials.** The model server supplies
inference, not a search service. Upstream search backends require their own
provider configuration. Citation instructions also apply when you supply papers
or URLs, but full literature-search quality and real Qwen tool execution remain
untested. Never infer that a search ran from a fluent answer alone.

## Validation and limits

- npm installation and pinned lockfile completed.
- CPU web check: unauthenticated/wrong-token requests 401; authenticated HTML
  200, native cookie and frontend boot assets present.
- Exact tailnet Host login/cookie works; authenticated matching-Origin API
  probe passes the auth fence (404 for intentionally nonexistent method).
- Go proxy tests: unauthenticated upstream rejection preserved, native cookies
  and Host/Origin preserved, WebSocket round trip passed. Existing OpenCode
  authentication and API streaming tests still passed. Proxy rebuilt.
- CPU mock model check: real harness sends `/v1/chat/completions` for `qwen38`,
  4,096 output limit, thinking disabled, 25 tool schemas, and the citation
  policy in the model input. This used a synthetic response, not Qwen/GPU inference.
- All CPU test processes stopped. No new GPU allocation. No iPhone visual check
  or real DeepSeek-to-Qwen coding/research task has yet been run.

Evidence: `deepseek/preflight-results.json`, `deepseek/mock-check-results.json`.
Recheck with `.venv/bin/python deepseek/preflight.py` and
`.venv/bin/python deepseek/mock_check.py` (both CPU only; the web check uses
localhost:3080 and should not run over an active DeepSeek frontend).

## Upstream references

- https://deepseek.com/harness/en/
- https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/user/guide/providers.md
- https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/context/agent-instructions/README.md
- https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/bundle/web-app/README.md
