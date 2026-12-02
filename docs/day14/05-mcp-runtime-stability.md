# B-15/B-16 MCP Localization and Runtime Stability

## 1. Overview

- Project: CASE-001
- Date: 2026-12-02
- Branch: feature/final-mcp-runtime-stability
- Content version: case001_1120
- Active AWS release: v0.16.0

## 2. B-15 MCP Localization

### Changes

- Localized MCP Hint Agent responses into Korean.
- Localized player-facing Agent HTTP error messages.
- Preserved HTTP status codes and response schemas.
- Preserved MCP Tool Allowlist and permission checks.
- Preserved collected-evidence and unlocked-character restrictions.

### Verification

- 151 passed in 24.38s
- No failed tests

## 3. B-16 Runtime Stability

### Changes

- Share one verified release manifest during startup.
- Eliminate duplicate release manifest retrieval.
- Preserve standalone investigation runtime initialization.
- Clear stale runtime attributes before startup.
- Clear runtime attributes after shutdown or startup failure.
- Maintain fail-closed readiness behavior.

### New Regression Tests

- Missing service token clears stale runtime state.
- Lifespan reentry does not retain previously approved truth.
- Shared manifest identity verified in integration fixture.

### Verification

- 218 passed, 3 skipped in 26.87s
- Two additional regression tests passed.
- No failed tests.

## 4. Security Review

- Existing staging release authorization retained.
- Existing release checksum verification retained.
- No changes to MCP tool permissions.
- No changes to evidence acquisition authorization.
- No changes to E30 protection policies.
- No private content or credentials added to Git.
- No database schema changes.

## 5. AWS Release Status

The v0.16.0 content release was activated successfully
before the B-15/B-16 code deployment.

- Release manifest verification: PASS
- Fund gap puzzle loading: PASS
- Expanded truth loading: PASS
- Application readiness: PASS
- Previous release backup: PRESERVED

The B-15/B-16 changes require CI/CD deployment
and subsequent live verification.

## 6. Remaining Work

B-17 final integration verification:

- Verify latest dev deployment on AWS.
- Verify NPC dialogue quality and protected-content safety.
- Verify actual MCP execution and read-only behavior.
- Verify natural gameplay progression.
- Verify fund gap puzzle and final ending.
- Verify session isolation and state persistence.
- Verify frontend/backend integration.
- Record remaining limitations.

E30 remains separately protected.
Full gameplay completion has not yet been verified.
