# CASE-001 V2 Workstream F — Final Investigation Report & Read-Only Case Archive

## GIT

- BASE SHA: `8f315af` (Workstream E, protected ending media and cinematic fallback)
- BRANCH: `feature/final-report-archive-v2`
- WORKSTREAM A~E: preserved in history; Workstream E commit `8f315af` remains the base.
- LATEST ORIGIN/DEV: local `fb05a421274f7d14c46dd551b98f33a9021f866b`; `git fetch origin` was blocked by GitHub DNS in this environment.
- EXISTING STASH: `pre-adaptive-guide-rebase-2026-12-12` preserved.
- CHANGED FILES: `frontend/src/App.tsx`, `frontend/src/screens/Archive/Archive.tsx`, `frontend/src/screens/Archive/Archive.module.css`, `frontend/src/screens/Evidence/Evidence.tsx`, `frontend/src/screens/Final/Final.tsx`, `frontend/src/screens/Timeline/Timeline.tsx`, `frontend/src/screens/embed.ts`, `frontend/scripts/final-report-archive-contract-check.mjs`, this report.

## FINAL REPORT

- ENDING SUMMARY: `/archive` shows the server-owned ending label, title and public explanation. Successful ending truth is shown only when the existing server response includes it.
- SCORE: Uses `session.collection.score / total`; no new score calculation or success interpretation was added.
- EVIDENCE COLLECTION: Shows found count against the server-returned evidence slot count and explicitly does not claim that the slot count equals the approved acquisition range.
- ACTUAL INTERVIEWS: Counts only unlocked NPCs with non-empty GET chat history. NPC unlock alone is not treated as an interview.
- INFERENCE HISTORY: Reads `session.inferenceHistory` as returned by the server; missing legacy history remains missing.
- RECONSTRUCTION: Shows only the server completion flag and locally retained final submitted evidence, if present. Axis answers are not reconstructed from the server truth or local drafts.
- CHAPTER PROGRESS: Shows the server-returned unlocked/current chapter values.
- UNRECORDED DATA: Interview timestamps, historical reconstruction axis selections, server-persisted notes and unavailable evidence conditions are displayed as unrecorded/unknown rather than fabricated.

## CASE ARCHIVE

- ARCHIVE ROUTE: `#/archive`, guarded to `FINISHED` sessions. With no saved session ID it does not create a new session just to open the archive.
- EVIDENCE: Existing Evidence Explorer is embedded with `readOnly`; evidence details and comparison remain available, while question, collection, puzzle and inference submission controls are removed.
- NPC CONVERSATIONS: Existing owner-scoped chat-history GET contract is used once per unlocked NPC. The archive renders saved questions, answers and attached public evidence IDs with search; no LLM response is generated.
- STATEMENTS: Existing locally saved statements are shown with an explicit device-local label. No server statement is invented.
- INFERENCES: Existing public `inferenceHistory` is listed with revision, meaning and only server-exposed evidence IDs.
- RELATION GRAPH: Existing dynamic Relations component is embedded. Evidence links stay inside the archive and NPC links open the read-only transcript tab.
- TIMELINE: Existing Timeline component is embedded with marking disabled in read-only mode.
- NOTES: Existing player memo is shown as a local, 판정과 무관한 note; it is never treated as server evidence.
- STORY HISTORY: Existing `StoryHistory readOnly` flow is reused; pending story events are not acknowledged from the archive.
- RECONSTRUCTION RECORD: Completion status and actual final submitted evidence are shown when available; no reconstruction submission is possible.

## ENDING EXPLANATION

- NO_EVIDENCE: server-provided public ending explanation only.
- UNSOLVED: server-provided public ending explanation only.
- ESTIMATED: server-provided public ending explanation only.
- FULL: server-provided explanation and existing server truth, when present.
- DEEP: server-provided explanation and existing server truth, when present.
- APPROVED CONTENT REQUIRED: no new event truth, ending text, protected evidence, or private explanation was added.

## REPLAY

- ENDING REPLAY: Existing Final/EndingsDialog/StoryHistory replay paths remain available.
- NEW SESSION: Archive has an explicit `새로운 수사 시작` action that calls the existing session creation flow and navigates to the prologue.
- PREVIOUS SESSION ISOLATION: The archive reads the active owner-scoped finished session. New-session creation clears the existing game-local progress through the existing store flow; no prior evidence, dialogue, inference, reconstruction or score is copied.

## SECURITY

- READ ONLY: Archive content uses existing owner-checked GET endpoints and local display state only.
- NO MUTATION: Archive source contains no NPC chat, evidence collect/present, inference, puzzle, reconstruction, accusation, chapter advance or story acknowledgement calls.
- SESSION OWNERSHIP: Existing session cookie/owner validation remains the server boundary.
- ENDING DISCLOSURE: Existing ending response and public projections remain the disclosure boundary; no hidden evidence titles or conditions are calculated client-side.
- PROTECTED CONTENT: E26/E30, protected ending media and protected relation policies are unchanged.
- LEGACY COMPATIBILITY: Optional legacy session fields remain optional and render as unavailable when absent.
- ROLLBACK COMPATIBILITY: Frontend-only changes can be reverted without a state-schema or database migration. No backend schema was changed.

## VISUAL QA

- DESKTOP: BLOCKED — Playwright/Chromium runtime was not available in this environment.
- LAPTOP: BLOCKED for the same reason.
- TABLET: BLOCKED for the same reason.
- MOBILE: BLOCKED for the same reason.
- ACTUAL SCREENSHOTS: none; static contract checks are not reported as rendered browser PASS.

## REGRESSION

- BACKEND PASSED: `7,141` (backend unchanged from Workstream E; last full run on the same backend commit)
- BACKEND FAILED: `0`
- BACKEND SKIPPED: `226`
- FRONTEND TESTS: `final-report-archive-contract-check`, ending cinematic, cinematic UI and unified detective contract checks PASS.
- FRONTEND BUILD: PASS (`npm run build`)
- SPOILER CHECK: PASS
- GIT DIFF CHECK: PASS

## FINAL RESULT

- IMPLEMENTED: read-only `/archive`, final report dashboard, evidence explorer read-only mode, saved NPC transcript search, public inference/reconstruction views, relation/timeline/story archive integration, and explicit new-session replay action.
- PARTIAL: timestamps and server-persisted note history remain unavailable because the current contracts do not store them; reconstruction axis submissions remain unavailable when the server stored only the completion flag.
- BLOCKED: real browser rendering at the requested viewports and AWS/private runtime validation.
- REMAINING WORK: run finished-session browser QA with approved runtime data; optionally add server-persisted timestamps, statement records and reconstruction submission history as a separately approved schema/content task.
- READY FOR PR: after review of the browser-blocked status; changes are intentionally uncommitted.
- AWS MODIFICATIONS: none.

No remote push, PR creation, merge or AWS deployment was performed.
