# CASE-001 V2 Workstream D — Dynamic Investigation Relationship Graph

## GIT

- BASE SHA: `fb05a421274f7d14c46dd551b98f33a9021f866b` (local `origin/dev`)
- BRANCH: `feature/relationship-graph-v2`
- Workstream C preserved: `2576d6f` and its Workstream B parent remain in history.
- Remote fetch: BLOCKED in this environment (`github.com` DNS unavailable); no force reset or force push performed.
- Existing stash `pre-adaptive-guide-rebase-2026-12-12`: preserved.

## RELATIONSHIP ANALYSIS

- CURRENT ROOT CAUSE: the existing endpoint already applied the approved access policy, but the client discarded `evidenceIds` and rendered fixed-position labels without a selectable edge or status filter. Public and approved relation sources therefore looked like a small, undifferentiated set.
- NEO4J RELATION COVERAGE: unchanged `search_character_relations()` and `trusted_edges` are still the only source for graph edges. No new query, edge, or event was added.
- APPROVED RELATION COVERAGE: the existing session ownership, NPC unlock, evidence acquisition, presentation and protected-content checks remain the gate. Public record relations continue to use `public_evidence_records()` and the existing Django approval check.
- PUBLIC PROJECTION: edges now carry display-only `relationType`, `confirmationStatus`, `temporalContext`, `incidentYear`, collected `evidenceIds`, unlocked statement-character links and exact public inference-history references. Internal document IDs and inference IDs are not returned.
- FRONTEND FILTER: person, relation type, confirmation status, 2016/2026 context, evidence-backed and statement-backed filters are available; clearing filters restores all currently public edges.

## RELATIONSHIP GRAPH

- DYNAMIC RELATIONS: graph requests include session revision and are invalidated on session/chapter/evidence changes. Stale responses are ignored.
- RELATION TYPES: conservative server labels cover classmate, teacher/student, work, foundation, family, meeting, planned meeting, accompaniment, evidence, co-mention and conflict where the approved relation text supports them; otherwise `documented_relation` is used.
- CONFIRMED FACT VS CLAIM: `VERIFIED_FACT`, `CHARACTER_CLAIM`, `PLANNED_EVENT`, `CO_MENTION` and `VERIFIED_CONFLICT` are distinct. Planned and co-mentioned records are not presented as actual meetings or personal relationships.
- TEMPORAL CONTEXT: only an explicit approved 2016/2026 `incident_year` is classified; other values remain `UNKNOWN`.
- EVIDENCE LINKS: selecting an edge or person exposes only evidence IDs already collected in the session and links to the existing evidence explorer.
- STATEMENT LINKS: only unlocked `asserted_by` character IDs on claim-backed approved edges are offered as interview links; source document IDs are excluded.
- INFERENCE LINKS: a link is created only when the edge evidence set exactly matches a server-recorded, public inference history entry. Player notes and LLM hypotheses are never converted into edges.
- DEDUPLICATION: public-record co-mentions are aggregated by person pair and source evidence, while trusted edge IDs remain distinct; no unrelated facts are merged.

## GRAPH UI

- NODE SELECTION: unlocked nodes remain selectable; locked NPCs stay masked and disabled.
- EDGE SELECTION: relation tags are keyboard-focusable buttons and open a detail panel with status, type, time, evidence and available navigation.
- ZOOM: 75–180% controls.
- PAN: pointer drag plus keyboard/button directional controls; reset and selected-person centering are available.
- FILTER: person, type, status, year, evidence-backed and claim-backed filters.
- DETAIL PANEL: evidence, interview, timeline and (when present) verified inference links reuse existing routes. No automatic question or evidence submission occurs.
- MOBILE: responsive toolbar and horizontally bounded graph canvas; mobile rendering still needs a real browser pass.

## SECURITY

- LOCKED NPC: hidden nodes and edges are filtered by the existing server visibility policy and client node projection.
- UNACQUIRED EVIDENCE: evidence IDs are calculated from found/resolved state; E26/E30 are excluded from generic relation evidence links.
- PROTECTED CONTENT: no private manifest, protected image, answer, source document ID or internal inference ID is exposed.
- SESSION OWNERSHIP: the existing owner-cookie check and read-only `Cache-Control: private, no-store` endpoint remain unchanged; repository state is rechecked before returning the graph.
- READ ONLY ARCHIVE: the graph endpoint and audit helper do not mutate GameState, Neo4j, Django, Qdrant or SQLite.

## PRIVATE AUDIT

- AWS READ ONLY SCRIPT: `backend/scripts/audit_relationship_graph_readonly.py` summarizes approved export counts and policy gaps without printing IDs or content. It was not run against AWS because AWS credentials/private runtime are unavailable here.
- CONTENT EXPANSION REQUIRED: none for this UI/projection work. If approved relations are insufficient, new relation content must go through a separate approval workflow.
- V0.24.0 CANDIDATE: visualization and public projection changes only; no manifest or operating release was changed.

## REGRESSION

- BACKEND PASSED: full pytest `7,139 passed`
- BACKEND FAILED: `0`
- BACKEND SKIPPED: `226`
- Focused relationship/security regression: `21 passed`; broader existing relation/public-policy set: `108 passed, 2 skipped`.
- FRONTEND TESTS: unified detective, evidence/reconstruction, cinematic UI and relationship graph contract checks PASS.
- FRONTEND BUILD: PASS (`npm run build`)
- BROWSER QA: BLOCKED — local mock browser access previously timed out; no rendered browser test is claimed as PASS.
- SPOILER CHECK: PASS (`npm run spoiler`)
- GIT DIFF CHECK: PASS (`git diff --check`)

## FINAL RESULT

- IMPLEMENTED: dynamic public relation metadata, safe evidence/statement/inference links, filters, edge detail selection, zoom/pan/reset and revision-aware refresh.
- PARTIAL: actual AWS aggregate audit and browser/mobile rendering remain unverified in this environment.
- BLOCKED: `git fetch origin` and local mock-browser access were unavailable because of network/port restrictions.
- REMAINING WORK: run the read-only audit in AWS Session Manager, perform real desktop/mobile browser QA, then review and commit locally.
- READY FOR PR: after the blocked browser/AWS checks are completed; no remote push, PR, merge or AWS deployment was performed.
- AWS MODIFICATIONS: none.

