# STEP 5-L - Live NPC Dialogue Quality

## 1. Objective

Correct dialogue quality issues identified during live C01 evaluation.

## 2. Implemented changes

### Profile and relationship routing

- Recognize explicit occupation and duty questions.
- Preserve semantic routing for ambiguous activity questions.
- Expand profile-related vector search queries.
- Prioritize authorized relationship claims during initial generation.
- Reject clear self-introduction answers to relationship questions.
- Reuse bounded targeted retry policy.

### Conversation continuity

- Recognize additional elaboration question patterns.
- Restore previously authorized evidence context.
- Support explicit first-question recall aliases.
- Summarize stored questions without exposing arbitrary user input.

### Evidence presentation memory

- Add npc_last_presentations SQLite table.
- Store explicitly presented evidence IDs and official names.
- Preserve session and character isolation.
- Do not overwrite presentation memory during ordinary dialogue.
- Generate evidence recall replies without an LLM call.
- Revalidate evidence recall during atomic commit.
- Preserve existing SQLite records through additive migration.

## 3. Security

- Retain existing disclosure and grounding policies.
- Validate evidence acquisition state before recall.
- Reject forged evidence memory responses.
- Maintain transaction-level revision validation.
- Keep existing provider quota and concurrency limits.

## 4. Verification

| Test scope | Passed | Failed | Skipped | Duration |
|---|---:|---:|---:|---:|
| Full backend regression | 6111 | 0 | 27 | 180.81s |
| Enabled feature regression | 402 | 0 | 0 | 12.08s |

The enabled feature regression overlaps the full regression suite.

Three initial occupation-routing failures were corrected by
narrowing explicit occupation detection. Existing regression
expectations were preserved.

## 5. Compatibility and limitations

- Existing game databases are preserved.
- Historical presentation order cannot be reconstructed reliably.
- Evidence IDs are used when official names are unavailable.
- Profile relevance heuristics do not replace semantic verification.
- Live OpenAI dialogue quality requires post-deployment validation.
- Production SQLite migration requires post-deployment verification.

## 6. Deployment acceptance criteria

- FastAPI and Django services healthy.
- Existing game and quota databases preserved.
- Evidence presentation memory schema available.
- Existing production feature flags preserved.
- Repeat the original 11-question C01 evaluation.
- Check evidence recall and conversation continuity.
- Review provider errors and unexpected HTTP failures.

## 7. Status

Local regression: PASS
Enabled feature regression: PASS
Production deployment: Pending
Live dialogue evaluation: Pending
