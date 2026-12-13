# CASE-001 V2 Workstream E — Protected Ending Media & Cinematic Experience

## GIT

- BASE SHA: `fb05a421274f7d14c46dd551b98f33a9021f866b` (local `origin/dev`)
- BRANCH: `feature/ending-cinematic-v2`
- Workstream D preserved: `df64222` remains in history.
- CHANGED FILES: `backend/src/crimescene/api/ending_image_service.py`, `backend/src/crimescene/api/ending_media_audit.py`, `backend/tests/test_ending_media_audit.py`, `frontend/src/components/EndingScene.tsx`, `frontend/src/components/EndingScene.module.css`, `frontend/src/components/EndingsDialog.tsx`, `frontend/src/screens/Final/Final.tsx`, `frontend/src/screens/Final/Final.module.css`, `frontend/scripts/ending-cinematic-contract-check.mjs`, this report.
- `git fetch origin`: BLOCKED by unavailable GitHub DNS in this environment; no reset or force operation performed.
- Existing stash `pre-adaptive-guide-rebase-2026-12-12`: preserved.

## ENDING IMAGE ANALYSIS

- CURRENT ROOT CAUSE: the server mapping was already correct and protected, but FULL/ESTIMATED have no scene/gallery contract by design, the local private PNG directory is not present in this checkout, and the client had no explicit loading/fallback state for a failed cinematic image. Replay records could also retain an old session's protected image reference.
- NO_EVIDENCE: protected result card `card_unproven.webp` and protected scene `unproven.webp`; no PNG gallery.
- UNSOLVED: protected result card `card_escaped.webp` and one protected PNG gallery image `escaped.png`; no separate scene contract.
- ESTIMATED: protected result card `card_estimated.webp`; no separate scene contract.
- FULL: protected result card `card_full.webp`; no separate scene contract.
- DEEP: protected result card `card_deep.webp` and two ordered protected PNG gallery images (`deep_album_blank.png`, `deep_album_filled.png`).
- CARD ASSETS: packaged WebP card assets are present in the repository and continue to be selected from server `ending_code`.
- SCENE ASSETS: only the approved NO_EVIDENCE WebP scene is mapped; all other missing scene art uses a public corridor fallback and is not reported as restored protected art.
- GALLERY ASSETS: the existing server list/index contract is unchanged. Missing private PNGs return the existing protected 404 instead of being replaced by another ending's image.

## CINEMATIC UI

- CHAPTER FULLSCREEN: existing full-viewport `StoryEventOverlay` cinematic contract preserved.
- STORY HISTORY FULLSCREEN: existing full-screen read-only `StoryHistory` archive preserved.
- ENDING FULLSCREEN: existing `Final` + `VisualNovelDialogue` full-screen path preserved; protected image loading now has an explicit loading state and a public fallback notice.
- ENDING REPLAY: `EndingsDialog` strips protected image/session fields unless the active server session is the same finished session. Local ending history never grants protected media access.
- IMAGE FALLBACK: `EndingScene` and `Final` use the public corridor background when approved media is absent or fails, with retry affordance where a protected image was requested. The result card remains `contain`-sized and is not stretched as a background.
- MOBILE: responsive styles retain readable dialogue, controls, and fallback notice; real viewport rendering remains unverified.

## SECURITY

- SESSION OWNERSHIP: existing owner-cookie/session checks are unchanged.
- ENDING AUTHORIZATION: server still requires CASE-001 expanded content, `FINISHED` phase and the server-owned `ending_code`.
- PRIVATE NO STORE: `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff` remain on protected image responses.
- PROTECTED IMAGE: client filenames and ending-code overrides remain ignored; replay sanitization does not request a stale session's protected URL.
- PATH VALIDATION: image index, resolved path, symlink, file extension, non-empty file and 10 MiB size checks are enforced for PNG and WebP protected media.

## AWS AUDIT

- READ ONLY SCRIPT: `python -m crimescene.api.ending_media_audit` reports safe file metadata, checksums, package/private directory presence, process/config indicators, and explicitly marks HTTP/CloudFront checks as separate.
- ACTUAL FILE CHECK: local read-only audit found packaged card/scene assets; the private PNG directory is absent locally, which is expected without the private runtime. No AWS result is claimed.
- CLOUDFRONT CHECK: NOT RUN; requires an operator's finished session and deployed URL.
- MISSING ASSETS: local private gallery assets are not available for verification; no alternate ending image is substituted.
- NEW ASSET APPROVAL REQUIRED: no new ending image was added or approved.
- Session Manager command: `python -m crimescene.api.ending_media_audit` (read-only; do not redirect output to a public log).

## VISUAL QA

- DESKTOP: BLOCKED — Playwright/Chromium is not installed and the prior mock browser port was unreachable.
- LAPTOP: BLOCKED for the same environment limitation.
- TABLET: BLOCKED for the same environment limitation.
- MOBILE: BLOCKED for the same environment limitation.
- ACTUAL SCREENSHOTS: none; no rendered browser result is claimed as PASS.

## REGRESSION

- BACKEND PASSED: full pytest `7,141 passed`
- BACKEND FAILED: `0`
- BACKEND SKIPPED: `226`
- Ending image/authorization regression: `76 passed, 3 skipped`
- FRONTEND TESTS: ending cinematic, cinematic UI, unified detective and existing contract checks PASS.
- FRONTEND BUILD: PASS (`npm run build`)
- SPOILER CHECK: PASS
- GIT DIFF CHECK: PASS

## FINAL RESULT

- IMPLEMENTED: protected media hardening, explicit image fallback/loading/retry behavior, safe ending replay session binding, read-only AWS audit command and cinematic contract coverage.
- PARTIAL: browser rendering, real private PNG delivery, AWS MainPID/Nginx/CloudFront checks.
- BLOCKED: browser automation and AWS private runtime/network access; `git fetch origin` also failed because of DNS.
- REMAINING WORK: run the audit and finished-session HTTP checks in AWS Session Manager; perform desktop/laptop/tablet/mobile browser QA with approved runtime media.
- READY FOR PR: after the blocked runtime/browser checks are reviewed; local changes are intentionally uncommitted.
- AWS MODIFICATIONS: none.
