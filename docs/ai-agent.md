# Climate explanation agent

The explanation agent helps readers understand a persisted Sertão Oracle AI assessment in Brazilian Portuguese or English. The decision engine remains authoritative for risk and demo eligibility. The agent reads a decision and its metrics and evidence metadata from SQLite, gets the public municipality from the configured regions, and loads the exact saved definition of the policy version. It can run with the Gemini provider disabled.

## Provider and configuration

The pinned Google GenAI SDK is `google-genai==3.7.0`, verified on Python 3.14 with the existing FastAPI and Pydantic versions. The default `GEMINI_MODEL` is `gemini-3.5-flash-lite`, Google's stable low-latency Flash-Lite option. Actual model access and quota depend on the project's key. Set `GEMINI_API_KEY` in the server process environment only. The backend starts in fallback mode when the key is absent. A configured model name must be a Gemini model ID. [Official Python SDK](https://github.com/googleapis/python-genai) · [SDK reference](https://googleapis.github.io/python-genai/) · [Gemini models](https://aistudio.google.com/docs/models#all-gemini-3-models)

The adapter uses `client.models.generate_content` with JSON Schema for one stateless call. The SDK also supports the Interactions API, which offers conversations and agent workflows. This agent needs a single structured result with no server-side session, so the existing Generate Content API is sufficient. The request explicitly uses Google's Gemini Developer API endpoint, a 12-second SDK HTTP timeout, one attempt and a 512-token output limit. The live provider rejected the previous eight-second deadline and reported a minimum of ten seconds. Automatic continuation and function calling are disabled. [Structured output](https://aistudio.google.com/docs/structured-output) · [Interactions overview](https://aistudio.google.com/docs/interactions-overview)

## Read tools, prompt and schema

The backend assembles the context once using these read operations.

| Source | Values |
| --- | --- |
| `Store.decision` | Decision ID, canonical UTC week, saved status, metrics and reason codes, and snapshot evidence metadata |
| Region registry | Public region ID and municipality/state |
| `Store.policy` | Thresholds from the exact version used for the decision |

`read_context` includes the rainfall, longest dry spell, maximum temperature, risk, completeness, weather source and model, collection time and evidence SHA-256 when verified. It allowlists known reason codes and model names. It does not send raw weather payloads, personal data, arbitrary descriptions, credentials or the database. The client can supply only `pt-BR` or `en`, with Brazilian Portuguese as the default.

The versioned prompt `climate-explainer-v1` asks Gemini to choose the emphasis and ordering of the explanation using this context. The intermediate `ExplanationPlan` accepts a bounded set of choices for headline and summary focus, risk factors and informational next steps. Gemini must echo the decision ID, language, eligibility status, policy version and evidence reference. There is no free-form model text in the plan. The app validates the complete JSON, forbids extra fields, checks size and a successful finish reason, validates and deduplicates selections, requires rainfall and dry-spell factors, and verifies the echoes against the snapshot. It then renders reviewed phrases in the requested language. This lets Gemini emphasize the verified facts without trusting it to write meteorological measurements, infer eligibility, make promises or cite sources.

The `Explanation` response contains the decision ID and language, headline, summary, risk factors, policy explanation, evidence, limitations and informational next steps. It also includes the authoritative risk, eligibility status and policy version, along with `generation_source`, model, prompt version, generation time, latency, sanitized error code and optional token usage. The backend fills the authoritative and audit fields. The `gemini` source indicates a validated Gemini presentation plan with server-rendered text. Language checks compare the echoed tag and use the server's bilingual renderer.

## Fallback and persistence

`deterministic_fallback` uses the same verified facts and translations with a default presentation. Pending or blocked evaluations use the saved reason codes. Incomplete evaluations skip the Gemini call. A missing key, unsupported model, timeout, quota error, auth failure, invalid response or grounding mismatch falls back to local rendering. The response includes a short, sanitized error code. Provider errors, raw replies and authorization data stay out of the database and API response.

SQLite schema 2 adds `explanations` and `explanation_attempts` in one startup transaction. Existing decisions, policies, observations and snapshot bytes and hashes are preserved. Successful Gemini explanations are reused for the same decision, language, prompt version and model. Local-only explanations are cached for their applicable fallback configuration. A provider error fallback is reused for 60 seconds. A database reservation prevents two workers from simultaneously generating the same explanation, and a 45-second lease permits recovery after interruption. Cached requests and generation attempts have separate audit entries. The measured generation latency covers planning and local rendering. Cached responses retain the original generation metadata.

## Local API and validation

Follow the [backend guide](backend.md#install-and-run-on-windows) to start Uvicorn on `127.0.0.1`. The POST requires the same `X-Local-Token` used by climate analysis. These examples assume that the local token is available in the client shell and a decision has already been saved.

```powershell
$api = 'http://127.0.0.1:8000/api/v1'
$decisionId = (Invoke-RestMethod "$api/decisions?limit=1").items[0].id
$headers = @{'X-Local-Token' = $env:BACKEND_LOCAL_TOKEN}
foreach ($language in 'pt-BR', 'en') {
    Invoke-RestMethod "$api/decisions/$decisionId/explain" -Method Post -Headers $headers `
      -ContentType 'application/json' -Body (@{language = $language} | ConvertTo-Json -Compress)
}
Invoke-RestMethod "$api/decisions/$decisionId/explanations?language=en&limit=20"
```

`POST /api/v1/decisions/{decision_id}/explain` returns a stored or newly generated explanation. `GET /api/v1/decisions/{decision_id}/explanations` returns sanitized results, with optional language, limit and offset filters. Missing decisions return `404`. A concurrent request for an already reserved explanation can return `409` with `explanation_in_progress`.

For a live Gemini check, configure the project key and model in the server environment and make the two POST requests for a complete persisted decision. Check both responses for `generation_source` equal to `gemini` and inspect token usage and latency when present. Retrieve the decision before and after to confirm the saved status and evidence are identical. A fallback response confirms local resilience only. Keep the credential in the process environment and review [Google's API data terms](https://ai.google.dev/gemini-api/terms) before enabling the provider.

The offline suite uses the official SDK over a mocked HTTP transport and tests structured output, malformed and contradictory plans, truncated responses, remote errors, multilingual fallback, metadata injection, migration, duplicate prevention and API authorization. Run it with `./.venv/Scripts/python.exe -m pytest backend -q`. The offline suite and local fallback verification are separate from the authenticated Gemini results below.

On 7 December 2026, a local Uvicorn process explained a persisted Petrolina decision for 23–29 November UTC. The headlines were **Risco severo em Petrolina (PE)** and **Severe risk in Petrolina (PE)**. Both responses returned `Eligible`, `deterministic_fallback` and `gemini_key_missing`. Local round trips took 22.71 ms and 22.49 ms respectively, with local generation below the integer-millisecond reporting resolution. The decision row and original snapshot bytes matched before and after the two explanations. Repeating the English request reused the stored explanation. The verification made zero Gemini and blockchain calls.

### Authenticated Gemini validation

On 7 December 2026, the project credential could access `gemini-3.5-flash-lite`. A loopback FastAPI process selected a persisted Petrolina assessment for 23–29 November UTC from a fresh temporary SQLite database seeded through the existing climate endpoint. Both explanations produced new audit attempts in state `generated`, passed structured-plan validation and returned `generation_source = gemini`.

| Language | Generated at (UTC) | Generation latency | Input tokens | Output tokens | Total tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| `pt-BR` | 22:43:45 | 3,461 ms | 501 | 187 | 688 |
| `en` | 22:43:47 | 1,861 ms | 499 | 121 | 620 |

The decision kept risk `Severe`, status `Eligible` and policy version `1`. The before-and-after comparison matched the full decision and snapshot rows, including the original weather bytes and evidence SHA-256 `56382f3818edd4c33efef1d5bbfaade63b333be8a4e6cdbd3afc4ed63dec7a3a`. The original project database path was absent and no database was created there.
