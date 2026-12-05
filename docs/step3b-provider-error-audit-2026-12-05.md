# STEP 3-B: provider errors, bounded calls and safe diagnostics

## Scope and baseline

- Date: 2026-12-05 (Asia/Seoul).
- Local branch: `fix/llm-quota-error-classification`.
- HEAD: `2dbb9212b4ae3a1102cc42d1de65eebd072b6e31` (merge of PR #379).
- Inherited work: seven modified files, +344/-38. The provider classification,
  quota codes, generation/runtime diagnostics, validator callback and semantic
  router diagnostics already existed. They are retained, not replaced.
- This follow-up changes four production files: `npc_generative_validator.py`,
  `npc_relevance_guard.py`, `llm_quota.py`, and `api/app.py`. It adds one regression
  module and this document. No content, session schema, signed-memory format,
  access policy, quota limit, SDK retry setting or timeout setting is changed.
- The pre-existing untracked `docs/day6/step19-16-1-e26-audit-contract.md` is excluded
  from this work and its bytes are checked against the initial SHA-256 digest.

## Behavior and error contracts

Both partial-validation recursions now forward `on_provider_error`: the local
display-filter path and the semantic supported-segment recovery path. An error
from a nested validator therefore sets runtime `provider_failed`, rejects the
candidate and prevents the outer targeted regeneration. The callback remains
optional for existing callers. Mandatory approved claims still disable partial
recovery; their authorization and completeness rules are unchanged.

| Failure | Existing response policy retained | Further generation |
| --- | --- | --- |
| Generation provider error, approved fallback present | Approved claim | Blocked |
| Generation provider error, no approved fallback | Propagated provider error / HTTP contract | Blocked |
| Direct or recursive validator provider error, approved fallback present | Approved claim | Blocked |
| Direct or recursive validator provider error, no approved fallback | Safe ungrounded refusal | Blocked |
| Ordinary semantic rejection | Existing bounded targeted regeneration, then fallback/refusal | Retained |
| Relevance provider failure | `REJECT`, then existing ungrounded fallback | No retry in this path |
| HTTP provider error | Same status and `detail` message | No HTTP-layer retry |

The relevance guard records the classified provider code, or the fixed
`INVALID_RELEVANCE_RESPONSE` code for malformed output. Its only production caller
converts rejection to the existing fallback and does not regenerate. HTTP logs
only the classified code and status. Existing generation, validation, approved
fallback, refusal and semantic-router events remain in place.

No new network retries are introduced. OpenAI SDK `max_retries=0` and the default
35-second timeout are unchanged. Malformed-generation repair, partial validation
and targeted regeneration are distinct existing quality-recovery paths; adding
transport retries beneath them would multiply cost and latency. A future retry
policy needs an explicit per-request deadline and shared call budget first.

## Quota accounting and privacy

`NPC_OPENAI_QUOTA_USAGE` includes `quota_outcome`, `quota_day_utc`, `daily_used`,
`daily_remaining`, `daily_limit`, `total_used`, `total_remaining`, and `total_limit`
as LogRecord fields, with the same values available in plain text logs.

- `RESERVED` is logged at INFO only after the reservation commits successfully.
- Collect INFO for `crimescene.chat.llm_quota` in the deployment logging setup to
  retain successful reservations; exhaustion warnings remain visible at WARNING.
  No global logging configuration or deployed service configuration is changed.
- `REJECTED` is logged at WARNING for daily or total exhaustion.
- Counts come from the same SQLite `BEGIN IMMEDIATE` transaction that reserves
  the call. Concurrent workers cannot reserve beyond the configured cap.
- A committed event describes that reservation's snapshot. Events from different
  workers may arrive out of order; consumers must not treat arrival order as a
  new quota calculation.
- Reservations remain consumed if a subsequent provider call fails. There is no
  refund, counter reset, schema change or migration.
- UTC quota-day semantics remain unchanged; this document's date is Korean time.
- Messages, prompts, API keys, provider bodies, private evidence and DB paths are
  not added to diagnostics. Rejected candidates never become approved history.

The operational policy remains 1000 daily / 2000 total as supplied by the user.
Neither local `.env` file declares a quota DB or these limits, so actual deployed
usage/remaining calls cannot be verified from those files. No AWS inspection,
quota reset, service restart, deployment or real evaluation was performed.

## Validation

The added `test_step3b_provider_failures.py` uses synthetic evidence, mocked
providers and temporary SQLite databases. It covers both recursive paths and
direct failure; timeout and local quota codes; approved fallback present/absent;
generation and validator call counts; normal semantic regeneration; actual
relevance runtime failure; sensitive-log exclusion; HTTP 502/503/504 contracts,
unchanged state and empty history after HTTP failure; concurrent quota snapshots;
total exhaustion; and failed SQLite writes without false success logs.

Final results:

- Existing related suite plus the first 20 new checks: **489 passed in 5.39s**.
- Three additional quota/relevance checks: **3 passed in 1.91s**.
- Final entire backend suite, including all 23 new checks: **5889 passed,
  27 skipped in 206.50s**.
- Skips cover opt-in live services/private images and unavailable Windows
  symbolic-link support; they are not claimed as verified.
- New regression module: **Ruff passed**.
- `git diff --check`, initial-change comparison and E26 document hash are checked
  as part of writing this checkpoint.

The new test module passes Ruff. A check of the four production files reports
seven existing lint findings (unused imports, import formatting, a legacy
timezone alias and existing broad/nested exception logic). Comparison with the
pre-edit copies confirms these were not introduced here; unrelated cleanup is
not included in the provider-error change.

The first full run produced 5885 passed, 27 skipped and one environment-related
failure: the local OpenAI provider setting combined with a deliberately empty
test API key made `test_missing_private_data_fails_closed` fail at credential
validation before its intended missing-file check. The final run uses the CI
default Ollama provider, an empty OpenAI key, disabled live-test opt-ins and a
network guard. Local settings files are not edited. The guard permits ephemeral
loopback communication used by HTTP/MCP tests and blocks external services.

Windows restricted execution also blocked the asyncio loopback socket used by
TestClient. HTTP/full-suite checks therefore required permission to run outside
that restriction. Initial HTTP fixture type errors were fixed in the new tests;
the production HTTP contract was not loosened.

## STEP 3-C through I and STEP 4: separate follow-up scope

| Step | Current evidence / next bounded action | Status in this change |
| --- | --- | --- |
| 3-C cost | Failed validators no longer trigger paid regeneration. Existing `llm_client` usage/timing logs and new quota snapshots support measurement. Establish per-turn call/token/latency budgets before transport retries or broader prompt changes. | Failure-path savings implemented in 3-B; broader optimization pending |
| 3-D evidence continuity | Base PR #379 already restores the immediate signed evidence turn and rechecks current grants, revision, session and NPC. Preserve those checks; evaluate older-turn and NPC-switch cases separately. | Existing behavior regression-tested, no new policy |
| 3-E repetition / expansion | `npc_conversation_memory` revalidates repeat outputs and bounds retrieval history. Compare factual novelty against authorized sources before changing acceptance rules. | Existing behavior regression-tested |
| 3-F occupation / relations | Approved statements and relationship retry tests remain. This change proves normal rejection can still regenerate while provider errors cannot. | Existing behavior preserved |
| 3-G character speech | Persona and safe-refusal behavior remain intact. Assess distinctness without adding facts or changing approved claims. | No new style/prompt changes |
| 3-H 80 live cases | Prepare 10 NPCs × 8 scenarios below; bind evidence only from the current authorized release. Confirm remaining quota and a maximum call budget before explicit approval. | Not executed |
| 3-I final documentation | This document is the independently reviewable 3-B checkpoint, not a claim that C–H are complete. | 3-B audit and full backend regression complete |
| 4 staged NPC unlocking | Confirm the intended unlock order, prerequisite evidence/flags and transition contract from an approved plan before implementation. No unlock policy is inferred from the short handoff preview. | Not changed |

The cached prior conversation supplies the phase names but no detailed STEP 4
unlock table or exact 80-case acceptance rubric. Existing scripts
`evaluate_npc_rag_e2e.py` and `evaluate_day10_npc_ab.py` were inspected only; their
historical suites must not be treated as the new 80-case approval.

Proposed eight scenarios per NPC: identity/occupation, approved relationship,
one currently authorized evidence question, immediate evidence elaboration,
context recall after an NPC switch, paraphrased repeat, a request for additional
information, and a protected-information refusal. Record outcome, groundedness,
new authorized facts, generation/validation call counts, token counts, latency,
fallback/error code and quota deltas. Keep prompts, raw answers and evidence out
of operational logs. Eighty turns are not eighty provider calls: routing,
generation, validation and existing quality recovery may each consume quota.

## Review / commit preparation

Suggested title: `fix(npc): propagate recursive validator failures and trace quota usage`.

The review should distinguish the inherited seven-file classification work from
this four-file follow-up. A pre-edit binary patch and originals were backed up in
the Codex working folder. Do not stage the pre-existing E26 audit document. No
commit, push, merge or deployment is performed by this checkpoint.
