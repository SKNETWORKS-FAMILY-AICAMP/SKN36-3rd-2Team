# STEP 19-16-1. E26 Audit Contract

## 1. Access Contract

| Section | Content | Policy |
|---|---|---|
| A | Deletion request account | Normal investigation |
| B | Access history | Explicit permission required |
| C | Restricted information | Deny by default |

## 2. Invariants

- Single evidence ID: E26.
- No duplicate evidence score.
- Evidence acquisition does not grant B/C access.
- Requester, reader and deletion authority are distinct.
- Deletion request is not proof of actual deletion.
- SC-0306 compares E20 with E26-A.
- E27 and E29 retain independent unlock conditions.
- Shared access policy across RAG, MCP, NPC and API.
- Unknown permissions must fail closed.
- B/C permissions require source verification.

## 3. Source References

### Story and Evidence

Total: 60

| File | Line | Matched keyword |
|---|---:|---|
| `backend/django_service/apps/content/test_issue121_import_reviewed_story_events.py` | 133 | E29 |
| `backend/django_service/apps/content/tests.py` | 2737 | E29 |
| `backend/src/backend.egg-info/SOURCES.txt` | 209 | E27 |
| `backend/src/backend.egg-info/SOURCES.txt` | 210 | E27 |
| `backend/src/backend.egg-info/SOURCES.txt` | 219 | E29 |
| `backend/src/backend.egg-info/SOURCES.txt` | 220 | E29 |
| `backend/src/backend.egg-info/SOURCES.txt` | 221 | E29 |
| `backend/src/crimescene/api/expanded_npc_acquisition_runtime.py` | 46 | E26 |
| `backend/src/crimescene/api/expanded_npc_acquisition_runtime.py` | 149 | E26 |
| `backend/src/crimescene/api/expanded_npc_release.py` | 157 | E26 |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 149 | E26 |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 187 | E26 |
| `backend/src/crimescene/api/expanded_release_runtime.py` | 26 | E26 |
| `backend/src/crimescene/api/investigation_http.py` | 92 | E20 |
| `backend/src/crimescene/api/investigation_http.py` | 95 | E20 |
| `backend/src/crimescene/api/investigation_http.py` | 97 | E20 |
| `backend/src/crimescene/ingest/expanded_dataset.py` | 38 | E26 |
| `backend/src/crimescene/retriever/expanded_graph_publication.py` | 51 | E26 |
| `backend/src/crimescene/scenario/content_compiler.py` | 34 | E20 |
| `backend/src/crimescene/scenario/content_compiler.py` | 40 | E26 |
| `backend/src/crimescene/scenario/content_compiler.py` | 41 | E27 |
| `backend/src/crimescene/scenario/content_compiler.py` | 43 | E29 |
| `backend/src/crimescene/scenario/content_compiler.py` | 199 | E20 |
| `backend/src/crimescene/scenario/content_compiler.py` | 243 | E26 |
| `backend/src/crimescene/scenario/content_compiler.py` | 246 | E20 |
| `backend/src/crimescene/scenario/content_compiler.py` | 249 | E27 |
| `backend/src/crimescene/scenario/content_compiler.py` | 252 | E26 |
| `backend/src/crimescene/scenario/content_compiler.py` | 262 | E29 |
| `backend/src/crimescene/scenario/content_compiler.py` | 265 | E26 |
| `backend/src/crimescene/trigger/published_npc_acquisition.py` | 48 | E26 |
| `backend/tests/README.md` | 37 | E27 |
| `backend/tests/README.md` | 38 | E27 |
| `backend/tests/README.md` | 47 | E29 |
| `backend/tests/README.md` | 48 | E29 |
| `backend/tests/README.md` | 49 | E29 |
| `backend/tests/test_chunk_models.py` | 15 | E29 |
| `backend/tests/test_expanded_ending_http.py` | 22 | E27 |
| `backend/tests/test_expanded_ending_http.py` | 25 | E20, E26 |
| `backend/tests/test_hybrid_access.py` | 23 | E29 |
| `backend/tests/test_hybrid_access.py` | 24 | E29 |
| `backend/tests/test_hybrid_access.py` | 25 | E29 |
| `backend/tests/test_hybrid_access.py` | 26 | E29 |
| `backend/tests/test_hybrid_chunker.py` | 14 | E29 |
| `backend/tests/test_hybrid_chunker.py` | 15 | E29 |
| `backend/tests/test_issue120_story_event_queue.py` | 81 | E20 |
| `backend/tests/test_issue29_accusation.py` | 47 | E29 |
| `backend/tests/test_issue29_accusation_service.py` | 52 | E29 |
| `backend/tests/test_issue29_accusation_service.py` | 55 | E29 |
| `backend/tests/test_issue29_real_truth.py` | 77 | E29 |
| `backend/tests/test_issue29_real_truth.py` | 139 | E29 |
| `backend/tests/test_npc_knowledge_chunker.py` | 15 | E29 |
| `backend/tests/test_npc_knowledge_chunker.py` | 16 | E29 |
| `backend/tests/test_player_document_chunker.py` | 13 | E29 |
| `backend/tests/test_player_document_chunker.py` | 14 | E29 |
| `backend/tests/test_qdrant_point_storage.py` | 19 | E29 |
| `backend/tests/test_qdrant_point_storage.py` | 21 | E29 |
| `backend/tests/test_qdrant_points.py` | 16 | E29 |
| `docs/day1/01-codebase-analysis.md` | 140 | E27 |
| `docs/day1/01-codebase-analysis.md` | 141 | E27 |
| `frontend/package-lock.json` | 903 | E20 |

### Access Policy

Total: 505

| File | Line | Matched keyword |
|---|---:|---|
| `backend/django_service/apps/content/access_policy.py` | 33 | visibility |
| `backend/django_service/apps/content/access_policy.py` | 82 | visibility |
| `backend/django_service/apps/content/admin.py` | 411 | permission |
| `backend/django_service/apps/content/admin.py` | 415 | permission |
| `backend/django_service/apps/content/admin.py` | 419 | permission |
| `backend/django_service/apps/content/admin.py` | 429 | visibility |
| `backend/django_service/apps/content/admin.py` | 434 | visibility |
| `backend/django_service/apps/content/models.py` | 134 | visibility |
| `backend/django_service/apps/content/models.py` | 174 | visibility |
| `backend/django_service/apps/content/models.py` | 176 | visibility |
| `backend/django_service/apps/content/models.py` | 177 | visibility |
| `backend/django_service/apps/content/models.py` | 226 | visibility |
| `backend/django_service/apps/content/models.py` | 233 | visibility |
| `backend/django_service/apps/content/permissions.py` | 7 | permission |
| `backend/django_service/apps/content/permissions.py` | 10 | permission |
| `backend/django_service/apps/content/permissions.py` | 15 | permission |
| `backend/django_service/apps/content/release_views.py` | 11 | access_policy |
| `backend/django_service/apps/content/release_views.py` | 13 | permission |
| `backend/django_service/apps/content/release_views.py` | 18 | permission |
| `backend/django_service/apps/content/release_views.py` | 141 | visibility |
| `backend/django_service/apps/content/test_issue121_api_integration.py` | 1 | authorization |
| `backend/django_service/apps/content/test_issue121_api_integration.py` | 49 | visibility |
| `backend/django_service/apps/content/test_issue121_api_integration.py` | 59 | visibility |
| `backend/django_service/apps/content/test_issue121_api_integration.py` | 297 | visibility |
| `backend/django_service/apps/content/test_issue121_import_reviewed_story_events.py` | 12 | access_policy |
| `backend/django_service/apps/content/test_issue121_import_story_events_v3.py` | 13 | access_policy |
| `backend/django_service/apps/content/test_story_event_approval.py` | 7 | access_policy |
| `backend/django_service/apps/content/tests.py` | 908 | permission |
| `backend/django_service/apps/content/tests.py` | 1195 | visibility |
| `backend/django_service/apps/content/tests.py` | 1216 | visibility |
| `backend/django_service/apps/content/tests.py` | 1293 | visibility |
| `backend/django_service/apps/content/tests.py` | 1294 | visibility |
| `backend/django_service/apps/content/tests.py` | 1720 | visibility |
| `backend/django_service/apps/content/tests.py` | 1732 | visibility |
| `backend/django_service/apps/content/tests.py` | 1743 | visibility |
| `backend/django_service/apps/content/tests.py` | 1749 | visibility |
| `backend/django_service/apps/content/tests.py` | 1750 | visibility |
| `backend/django_service/apps/content/tests.py` | 1802 | visibility |
| `backend/django_service/apps/content/tests.py` | 1809 | visibility |
| `backend/django_service/apps/content/tests.py` | 1824 | visibility |
| `backend/django_service/apps/content/tests.py` | 1826 | visibility |
| `backend/django_service/apps/content/tests.py` | 1865 | visibility |
| `backend/django_service/apps/content/tests.py` | 1867 | visibility |
| `backend/django_service/apps/content/tests.py` | 3157 | access_policy |
| `backend/django_service/apps/content/tests.py` | 3169 | AccessPolicy |
| `backend/django_service/apps/content/tests.py` | 3198 | visibility |
| `backend/django_service/apps/content/tests.py` | 3265 | visibility |
| `backend/django_service/apps/content/tests.py` | 3377 | visibility |
| `backend/django_service/apps/content/tests.py` | 3590 | visibility |
| `backend/django_service/apps/content/tests.py` | 3624 | visibility |
| `backend/django_service/apps/content/tests.py` | 3634 | visibility |
| `backend/django_service/apps/content/tests.py` | 3671 | visibility |
| `backend/django_service/apps/content/tests.py` | 3681 | visibility |
| `backend/django_service/apps/content/tests.py` | 3691 | visibility |
| `backend/django_service/apps/content/views.py` | 9 | permission |
| `backend/django_service/apps/content/views.py` | 13 | permission |
| `backend/django_service/apps/content/views.py` | 15 | access_policy |
| `backend/django_service/apps/content/views.py` | 25 | access_policy |
| `backend/django_service/apps/content/views.py` | 32 | permission |
| `backend/django_service/apps/content/views.py` | 61 | permission |
| `backend/django_service/apps/content/views.py` | 89 | permission |
| `backend/django_service/apps/content/views.py` | 137 | permission |
| `backend/django_service/apps/content/views.py` | 163 | permission |
| `backend/django_service/apps/content/views.py` | 215 | permission |
| `backend/django_service/apps/content/views.py` | 252 | permission |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 31 | visibility |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 32 | visibility |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 33 | visibility |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 131 | visibility |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 133 | visibility |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 152 | visibility |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 203 | visibility |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 204 | visibility |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 217 | visibility |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 230 | visibility |
| `backend/django_service/apps/content/management/commands/import_case001_scenes.py` | 244 | visibility |
| `backend/django_service/apps/content/migrations/0004_extended_content_models.py` | 126 | visibility |
| `backend/django_service/apps/content/migrations/0004_extended_content_models.py` | 136 | visibility |
| `backend/django_service/config/health.py` | 3 | permission |
| `backend/django_service/config/health.py` | 12 | permission |
| `backend/django_service/config/settings.py` | 144 | ???, ?? ??, ?? ??, ?? ??, ?? ?? |
| `backend/django_service/config/settings.py` | 149 | permission |
| `backend/django_service/config/settings.py` | 150 | permission |
| `backend/scripts/audit_case001_trigger_security.py` | 23 | access_policy |
| `backend/scripts/evaluate_issue24_e2e.py` | 27 | access_policy |
| `backend/scripts/evaluate_npc_persona.py` | 22 | access_policy |
| `backend/scripts/evaluate_npc_rag_e2e.py` | 52 | access_policy |
| `backend/src/backend.egg-info/SOURCES.txt` | 104 | access_policy |
| `backend/src/backend.egg-info/SOURCES.txt` | 132 | access_policy |
| `backend/src/backend.egg-info/SOURCES.txt` | 141 | access_policy |
| `backend/src/backend.egg-info/SOURCES.txt` | 258 | access_policy |
| `backend/src/crimescene/agents/deduction_agent.py` | 163 | permission |
| `backend/src/crimescene/agents/deduction_agent.py` | 177 | permission |
| `backend/src/crimescene/agents/deduction_agent.py` | 183 | permission |
| `backend/src/crimescene/agents/deduction_agent.py` | 192 | permission |
| `backend/src/crimescene/agents/deduction_documents.py` | 60 | permission |
| `backend/src/crimescene/agents/deduction_relations.py` | 44 | permission |
| `backend/src/crimescene/agents/hint_agent.py` | 141 | permission |
| `backend/src/crimescene/agents/hint_agent.py` | 155 | permission |
| `backend/src/crimescene/agents/mcp_deduction.py` | 16 | permission |
| `backend/src/crimescene/agents/mcp_deduction.py` | 47 | permission |
| `backend/src/crimescene/agents/mcp_deduction.py` | 51 | permission |
| `backend/src/crimescene/agents/mcp_deduction.py` | 84 | permission |
| `backend/src/crimescene/agents/mcp_deduction.py` | 118 | permission |
| `backend/src/crimescene/agents/mcp_hint.py` | 21 | permission |
| `backend/src/crimescene/agents/mcp_hint.py` | 55 | permission |
| `backend/src/crimescene/agents/mcp_hint.py` | 90 | permission |
| `backend/src/crimescene/agents/mcp_orchestrator.py` | 29 | permission |
| `backend/src/crimescene/agents/mcp_orchestrator.py` | 108 | permission |
| `backend/src/crimescene/agents/mcp_orchestrator.py` | 139 | permission |
| `backend/src/crimescene/agents/mcp_orchestrator.py` | 147 | permission |
| `backend/src/crimescene/agents/mcp_orchestrator.py` | 162 | permission |
| `backend/src/crimescene/agents/mcp_orchestrator.py` | 173 | permission |
| `backend/src/crimescene/agents/mcp_orchestrator.py` | 195 | permission |
| `backend/src/crimescene/agents/mcp_orchestrator.py` | 332 | permission |
| `backend/src/crimescene/agents/mcp_orchestrator.py` | 339 | permission |
| `backend/src/crimescene/agents/mcp_orchestrator.py` | 350 | permission |
| `backend/src/crimescene/agents/npc_agent.py` | 18 | AccessPolicy, access_policy |
| `backend/src/crimescene/agents/npc_agent.py` | 61 | AccessPolicy |
| `backend/src/crimescene/agents/npc_agent.py` | 123 | permission |
| `backend/src/crimescene/agents/npc_agent.py` | 130 | permission |
| `backend/src/crimescene/agents/orchestrator.py` | 60 | permission |
| `backend/src/crimescene/agents/orchestrator.py` | 62 | permission |
| `backend/src/crimescene/agents/orchestrator.py` | 97 | permission |
| `backend/src/crimescene/agents/orchestrator.py` | 104 | permission |
| `backend/src/crimescene/agents/orchestrator.py` | 112 | permission |
| `backend/src/crimescene/agents/orchestrator.py` | 121 | permission |
| `backend/src/crimescene/agents/orchestrator.py` | 126 | permission |
| `backend/src/crimescene/agents/orchestrator.py` | 166 | permission |
| `backend/src/crimescene/agents/tool_router.py` | 14 | permission |
| `backend/src/crimescene/agents/tool_router.py` | 46 | permission |
| `backend/src/crimescene/agents/tool_router.py` | 75 | permission |
| `backend/src/crimescene/agents/tool_router.py` | 207 | permission |
| `backend/src/crimescene/api/agent_http.py` | 27 | permission |
| `backend/src/crimescene/api/agent_http.py` | 307 | permission |
| `backend/src/crimescene/api/app.py` | 74 | AccessPolicy, access_policy |
| `backend/src/crimescene/api/app.py` | 333 | AccessPolicy |
| `backend/src/crimescene/api/app.py` | 909 | permission |
| `backend/src/crimescene/api/app.py` | 1209 | permission |
| `backend/src/crimescene/api/app.py` | 1454 | permission |
| `backend/src/crimescene/api/app.py` | 1650 | permission |
| `backend/src/crimescene/api/app.py` | 2207 | permission |
| `backend/src/crimescene/api/chat_bootstrap.py` | 29 | access_policy |
| `backend/src/crimescene/api/chat_bootstrap.py` | 38 | AccessPolicy, access_policy |
| `backend/src/crimescene/api/chat_bootstrap.py` | 49 | AccessPolicy |
| `backend/src/crimescene/api/chat_bootstrap.py` | 112 | AccessPolicy |
| `backend/src/crimescene/api/django_content_client.py` | 427 | ???, ?? ??, ?? ??, ?? ??, ?? ?? |
| `backend/src/crimescene/api/expanded_acquisition_runtime.py` | 29 | permission |
| `backend/src/crimescene/api/expanded_acquisition_runtime.py` | 112 | permission |
| `backend/src/crimescene/api/expanded_chat_bootstrap.py` | 74 | permission |
| `backend/src/crimescene/api/expanded_chat_bootstrap.py` | 79 | permission |
| `backend/src/crimescene/api/expanded_ending_http.py` | 90 | permission |
| `backend/src/crimescene/api/expanded_npc_acquisition_runtime.py` | 48 | permission |
| `backend/src/crimescene/api/expanded_npc_acquisition_runtime.py` | 51 | permission |
| `backend/src/crimescene/api/expanded_npc_acquisition_runtime.py` | 147 | permission |
| `backend/src/crimescene/api/expanded_npc_acquisition_runtime.py` | 150 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 7 | AccessPolicy, access_policy |
| `backend/src/crimescene/api/expanded_npc_release.py` | 87 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 103 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 112 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 129 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 135 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 147 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 168 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 173 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 176 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 179 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 182 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 193 | permission |
| `backend/src/crimescene/api/expanded_npc_release.py` | 198 | AccessPolicy |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 147 | permission |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 150 | permission |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 185 | permission |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 188 | permission |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 241 | permission |
| `backend/src/crimescene/api/expanded_rag_binding.py` | 24 | permission |
| `backend/src/crimescene/api/expanded_rag_binding.py` | 42 | permission |
| `backend/src/crimescene/api/expanded_release_runtime.py` | 20 | AccessPolicy, access_policy |
| `backend/src/crimescene/api/expanded_release_runtime.py` | 95 | permission |
| `backend/src/crimescene/api/expanded_release_runtime.py` | 145 | permission |
| `backend/src/crimescene/api/expanded_release_runtime.py` | 156 | permission |
| `backend/src/crimescene/api/expanded_release_runtime.py` | 171 | permission |
| `backend/src/crimescene/api/expanded_release_runtime.py` | 179 | permission |
| `backend/src/crimescene/api/expanded_release_runtime.py` | 187 | AccessPolicy |
| `backend/src/crimescene/api/inference_http.py` | 152 | permission |
| `backend/src/crimescene/api/investigation_http.py` | 487 | permission |
| `backend/src/crimescene/api/investigation_http.py` | 850 | permission |
| `backend/src/crimescene/api/story_event_delivery_service.py` | 115 | permission |
| `backend/src/crimescene/api/story_event_http.py` | 288 | permission |
| `backend/src/crimescene/api/story_event_queue.py` | 3 | permission |
| `backend/src/crimescene/api/story_event_queue.py` | 43 | permission |
| `backend/src/crimescene/chat/npc_chat_runtime.py` | 115 | permission |
| `backend/src/crimescene/chat/npc_persona.py` | 67 | permission |
| `backend/src/crimescene/chat/npc_rag_service.py` | 200 | permission |
| `backend/src/crimescene/chat/npc_rag_service.py` | 219 | permission |
| `backend/src/crimescene/chat/npc_reaction.py` | 129 | permission |
| `backend/src/crimescene/chat/npc_session.py` | 165 | permission |
| `backend/src/crimescene/chat/npc_session.py` | 411 | permission |
| `backend/src/crimescene/chat/npc_session.py` | 418 | permission |
| `backend/src/crimescene/chat/npc_session.py` | 432 | permission |
| `backend/src/crimescene/chat/npc_session_repository.py` | 255 | permission |
| `backend/src/crimescene/db/data_pipeline.py` | 30 | access_policy |
| `backend/src/crimescene/ingest/case001_dataset.py` | 18 | access_policy |
| `backend/src/crimescene/ingest/chunk_models.py` | 6 | access_policy |
| `backend/src/crimescene/ingest/expanded_dataset.py` | 16 | access_policy |
| `backend/src/crimescene/ingest/expanded_dataset.py` | 22 | AccessPolicy, access_policy |
| `backend/src/crimescene/ingest/expanded_dataset.py` | 78 | AccessPolicy |
| `backend/src/crimescene/ingest/expanded_dataset.py` | 82 | AccessPolicy |
| `backend/src/crimescene/ingest/expanded_dataset.py` | 224 | AccessPolicy |
| `backend/src/crimescene/ingest/expanded_dataset.py` | 277 | AccessPolicy |
| `backend/src/crimescene/mcp/client.py` | 35 | permission |
| `backend/src/crimescene/mcp/client.py` | 118 | permission |
| `backend/src/crimescene/mcp/client.py` | 214 | permission |
| `backend/src/crimescene/mcp/context.py` | 40 | permission |
| `backend/src/crimescene/mcp/context.py` | 49 | permission |
| `backend/src/crimescene/mcp/context.py` | 73 | permission |
| `backend/src/crimescene/mcp/context.py` | 79 | permission |
| `backend/src/crimescene/mcp/context.py` | 87 | permission |
| `backend/src/crimescene/mcp/evidence_tools.py` | 112 | permission |
| `backend/src/crimescene/mcp/npc_tools.py` | 35 | permission |
| `backend/src/crimescene/mcp/npc_tools.py` | 38 | permission |
| `backend/src/crimescene/mcp/npc_tools.py` | 41 | permission |
| `backend/src/crimescene/mcp/npc_tools.py` | 44 | permission |
| `backend/src/crimescene/mcp/server.py` | 164 | permission |
| `backend/src/crimescene/mcp/server.py` | 167 | permission |
| `backend/src/crimescene/mcp/server.py` | 220 | permission |
| `backend/src/crimescene/mcp/server.py` | 223 | permission |
| `backend/src/crimescene/retriever/expanded_graph_publication.py` | 81 | permission |
| `backend/src/crimescene/retriever/graph_search.py` | 13 | AccessPolicy, access_policy |
| `backend/src/crimescene/retriever/graph_search.py` | 97 | AccessPolicy |
| `backend/src/crimescene/retriever/versioned_retrieval.py` | 49 | permission |
| `backend/src/crimescene/retriever/versioned_retrieval.py` | 64 | permission |
| `backend/src/crimescene/scenario/README.md` | 10 | access_policy |
| `backend/src/crimescene/scenario/accusation.py` | 72 | permission |
| `backend/src/crimescene/scenario/accusation.py` | 75 | permission |
| `backend/src/crimescene/scenario/accusation.py` | 78 | permission |
| `backend/src/crimescene/scenario/accusation.py` | 122 | permission |
| `backend/src/crimescene/scenario/accusation.py` | 132 | permission |
| `backend/src/crimescene/scenario/accusation.py` | 136 | permission |
| `backend/src/crimescene/scenario/accusation.py` | 146 | permission |
| `backend/src/crimescene/scenario/accusation.py` | 152 | permission |
| `backend/src/crimescene/scenario/accusation_service.py` | 119 | permission |
| `backend/src/crimescene/scenario/acquisition_policy.py` | 8 | AccessPolicy, access_policy |
| `backend/src/crimescene/scenario/acquisition_policy.py` | 31 | AccessPolicy |
| `backend/src/crimescene/scenario/chapter_progress.py` | 127 | permission |
| `backend/src/crimescene/scenario/chapter_progress.py` | 130 | permission |
| `backend/src/crimescene/scenario/chapter_progress.py` | 135 | permission |
| `backend/src/crimescene/scenario/chapter_progress.py` | 138 | permission |
| `backend/src/crimescene/scenario/chapter_progress.py` | 143 | permission |
| `backend/src/crimescene/scenario/chapter_progress.py` | 158 | permission |
| `backend/src/crimescene/scenario/chapter_progress.py` | 167 | permission |
| `backend/src/crimescene/scenario/chapter_progress.py` | 170 | permission |
| `backend/src/crimescene/scenario/chapter_progress.py` | 178 | permission |
| `backend/src/crimescene/scenario/content_compiler.py` | 15 | AccessPolicy, access_policy |
| `backend/src/crimescene/scenario/content_compiler.py` | 110 | AccessPolicy |
| `backend/src/crimescene/scenario/content_compiler.py` | 440 | access_policy |
| `backend/src/crimescene/scenario/evidence_acquisition.py` | 11 | AccessPolicy, access_policy |
| `backend/src/crimescene/scenario/evidence_acquisition.py` | 58 | AccessPolicy |
| `backend/src/crimescene/scenario/evidence_acquisition.py` | 94 | AccessPolicy |
| `backend/src/crimescene/scenario/evidence_acquisition.py` | 113 | AccessPolicy |
| `backend/src/crimescene/scenario/evidence_acquisition.py` | 136 | AccessPolicy |
| `backend/src/crimescene/scenario/evidence_collection.py` | 95 | permission |
| `backend/src/crimescene/scenario/evidence_collection.py` | 98 | permission |
| `backend/src/crimescene/scenario/evidence_collection.py` | 101 | permission |
| `backend/src/crimescene/scenario/evidence_collection.py` | 131 | permission |
| `backend/src/crimescene/scenario/evidence_collection.py` | 136 | permission |
| `backend/src/crimescene/scenario/evidence_collection.py` | 155 | permission |
| `backend/src/crimescene/scenario/evidence_collection.py` | 167 | permission |
| `backend/src/crimescene/scenario/evidence_service.py` | 63 | permission |
| `backend/src/crimescene/scenario/evidence_service.py` | 69 | permission |
| `backend/src/crimescene/scenario/evidence_service.py` | 78 | permission |
| `backend/src/crimescene/scenario/expanded_ending.py` | 112 | permission |
| `backend/src/crimescene/scenario/expanded_ending.py` | 138 | permission |
| `backend/src/crimescene/scenario/game_progress.py` | 146 | permission |
| `backend/src/crimescene/scenario/game_progress.py` | 149 | permission |
| `backend/src/crimescene/scenario/investigation_progress.py` | 161 | permission |
| `backend/src/crimescene/scenario/investigation_progress.py` | 164 | permission |
| `backend/src/crimescene/scenario/investigation_progress.py` | 167 | permission |
| `backend/src/crimescene/scenario/npc_access.py` | 7 | AccessPolicy, access_policy |
| `backend/src/crimescene/scenario/npc_access.py` | 11 | AccessPolicy |
| `backend/src/crimescene/scenario/npc_access.py` | 106 | AccessPolicy |
| `backend/src/crimescene/scenario/npc_content_compiler.py` | 14 | AccessPolicy, access_policy |
| `backend/src/crimescene/scenario/npc_content_compiler.py` | 135 | AccessPolicy |
| `backend/src/crimescene/scenario/policy_evaluator.py` | 3 | AccessPolicy, access_policy |
| `backend/src/crimescene/scenario/policy_evaluator.py` | 36 | AccessPolicy |
| `backend/src/crimescene/scenario/policy_evaluator.py` | 41 | AccessPolicy |
| `backend/src/crimescene/scenario/story_context.py` | 95 | permission |
| `backend/src/crimescene/scenario/loaders/README.md` | 10 | access_policy |
| `backend/src/crimescene/scenario/loaders/access_policy_loader.py` | 6 | access_policy |
| `backend/src/crimescene/scenario/loaders/access_policy_loader.py` | 7 | AccessPolicy |
| `backend/src/crimescene/scenario/loaders/access_policy_loader.py` | 8 | AccessPolicy |
| `backend/src/crimescene/scenario/loaders/access_policy_loader.py` | 30 | AccessPolicy |
| `backend/src/crimescene/scenario/loaders/access_policy_loader.py` | 69 | AccessPolicy |
| `backend/src/crimescene/scenario/loaders/case_truth_loader.py` | 24 | permission |
| `backend/src/crimescene/scenario/schemas/README.md` | 10 | access_policy |
| `backend/src/crimescene/scenario/schemas/access_policy.py` | 16 | AccessPolicy |
| `backend/src/crimescene/scenario/schemas/access_policy.py` | 50 | AccessPolicy |
| `backend/src/crimescene/trigger/atomic_dialogue.py` | 21 | AccessPolicy, access_policy |
| `backend/src/crimescene/trigger/atomic_dialogue.py` | 55 | permission |
| `backend/src/crimescene/trigger/atomic_dialogue.py` | 57 | permission |
| `backend/src/crimescene/trigger/atomic_dialogue.py` | 59 | permission |
| `backend/src/crimescene/trigger/atomic_dialogue.py` | 575 | permission |
| `backend/src/crimescene/trigger/atomic_dialogue.py` | 603 | AccessPolicy |
| `backend/src/crimescene/trigger/case001_dialogue.py` | 15 | AccessPolicy, access_policy |
| `backend/src/crimescene/trigger/case001_dialogue.py` | 36 | AccessPolicy |
| `backend/src/crimescene/trigger/case001_dialogue.py` | 71 | AccessPolicy |
| `backend/src/crimescene/trigger/case001_dialogue.py` | 109 | AccessPolicy |
| `backend/src/crimescene/trigger/case001_dialogue.py` | 133 | permission |
| `backend/src/crimescene/trigger/evidence_presentation.py` | 85 | permission |
| `backend/src/crimescene/trigger/evidence_presentation.py` | 89 | permission |
| `backend/src/crimescene/trigger/evidence_presentation.py` | 107 | permission |
| `backend/src/crimescene/trigger/evidence_presentation.py` | 113 | permission |
| `backend/src/crimescene/trigger/evidence_presentation.py` | 116 | permission |
| `backend/src/crimescene/trigger/published_npc_acquisition.py` | 49 | permission |
| `backend/src/crimescene/trigger/published_npc_acquisition.py` | 55 | permission |
| `backend/src/crimescene/trigger/published_npc_acquisition.py` | 67 | permission |
| `backend/src/crimescene/trigger/published_npc_acquisition.py` | 74 | permission |
| `backend/src/crimescene/trigger/published_npc_acquisition.py` | 120 | permission |
| `backend/src/crimescene/trigger/published_npc_acquisition.py` | 128 | permission |
| `backend/tests/README.md` | 67 | authorization |
| `backend/tests/README.md` | 81 | access_policy |
| `backend/tests/test_acquisition_policy.py` | 9 | AccessPolicy, access_policy |
| `backend/tests/test_acquisition_policy.py` | 14 | AccessPolicy |
| `backend/tests/test_agent_contracts.py` | 43 | permission |
| `backend/tests/test_agent_integration.py` | 294 | permission |
| `backend/tests/test_agent_mcp_integration.py` | 334 | permission |
| `backend/tests/test_agent_orchestrator.py` | 163 | permission |
| `backend/tests/test_agent_orchestrator.py` | 182 | permission |
| `backend/tests/test_agent_orchestrator.py` | 197 | permission |
| `backend/tests/test_agent_orchestrator.py` | 250 | permission |
| `backend/tests/test_agent_orchestrator.py` | 375 | permission |
| `backend/tests/test_agent_orchestrator.py` | 427 | permission |
| `backend/tests/test_agent_orchestrator.py` | 452 | permission |
| `backend/tests/test_agent_orchestrator.py` | 500 | permission |
| `backend/tests/test_agent_tool_router.py` | 16 | permission |
| `backend/tests/test_agent_tool_router.py` | 136 | permission |
| `backend/tests/test_agent_tool_router.py` | 166 | permission |
| `backend/tests/test_agent_tool_router.py` | 401 | permission |
| `backend/tests/test_authorized_hybrid_search.py` | 24 | AccessPolicy, access_policy |
| `backend/tests/test_authorized_hybrid_search.py` | 34 | AccessPolicy |
| `backend/tests/test_authorized_hybrid_search.py` | 300 | authorization |
| `backend/tests/test_authorized_multisource_context.py` | 18 | AccessPolicy, access_policy |
| `backend/tests/test_authorized_multisource_context.py` | 24 | AccessPolicy |
| `backend/tests/test_authorized_multisource_context.py` | 247 | authorization |
| `backend/tests/test_case001_dialogue.py` | 8 | AccessPolicy, access_policy |
| `backend/tests/test_case001_dialogue.py` | 16 | AccessPolicy |
| `backend/tests/test_day5_gameplay_flow.py` | 36 | AccessPolicy, access_policy |
| `backend/tests/test_day5_gameplay_flow.py` | 48 | AccessPolicy |
| `backend/tests/test_day6_live_service_integration.py` | 215 | access_control |
| `backend/tests/test_deduction_agent.py` | 103 | permission |
| `backend/tests/test_deduction_documents.py` | 18 | AccessPolicy, access_policy |
| `backend/tests/test_deduction_documents.py` | 73 | AccessPolicy |
| `backend/tests/test_deduction_documents.py` | 158 | permission |
| `backend/tests/test_evidence_presentation.py` | 6 | AccessPolicy, access_policy |
| `backend/tests/test_evidence_presentation.py` | 78 | AccessPolicy |
| `backend/tests/test_evidence_presentation.py` | 122 | permission |
| `backend/tests/test_evidence_presentation.py` | 127 | permission |
| `backend/tests/test_evidence_presentation.py` | 138 | permission |
| `backend/tests/test_evidence_presentation.py` | 148 | permission |
| `backend/tests/test_evidence_presentation.py` | 156 | permission |
| `backend/tests/test_evidence_presentation.py` | 161 | permission |
| `backend/tests/test_evidence_presentation.py` | 261 | permission |
| `backend/tests/test_extended_evidence_collection.py` | 12 | AccessPolicy, access_policy |
| `backend/tests/test_extended_evidence_collection.py` | 17 | access_policy |
| `backend/tests/test_extended_evidence_collection.py` | 18 | AccessPolicy |
| `backend/tests/test_extended_evidence_collection.py` | 57 | access_policy |
| `backend/tests/test_extended_evidence_collection.py` | 63 | access_policy |
| `backend/tests/test_extended_evidence_collection.py` | 96 | access_policy |
| `backend/tests/test_extended_evidence_collection.py` | 153 | permission |
| `backend/tests/test_extended_evidence_collection.py` | 163 | permission |
| `backend/tests/test_extended_evidence_collection.py` | 175 | permission |
| `backend/tests/test_extended_evidence_collection.py` | 193 | permission |
| `backend/tests/test_hint_agent.py` | 199 | permission |
| `backend/tests/test_hybrid_access.py` | 12 | AccessPolicy, access_policy |
| `backend/tests/test_hybrid_access.py` | 35 | AccessPolicy |
| `backend/tests/test_issue120_chapter_unlock.py` | 57 | permission |
| `backend/tests/test_issue120_chapter_unlock.py` | 69 | permission |
| `backend/tests/test_issue120_chapter_unlock.py` | 76 | permission |
| `backend/tests/test_issue120_chapter_unlock.py` | 83 | permission |
| `backend/tests/test_issue120_chapter_unlock.py` | 93 | permission |
| `backend/tests/test_issue120_chapter_unlock.py` | 100 | permission |
| `backend/tests/test_issue120_evidence_gate_api.py` | 13 | AccessPolicy, access_policy |
| `backend/tests/test_issue120_evidence_gate_api.py` | 43 | AccessPolicy |
| `backend/tests/test_issue120_npc_card_bridge.py` | 14 | AccessPolicy, access_policy |
| `backend/tests/test_issue120_npc_card_bridge.py` | 47 | AccessPolicy |
| `backend/tests/test_issue120_story_event_delivery_service.py` | 131 | permission |
| `backend/tests/test_issue120_story_event_delivery_service.py` | 146 | permission |
| `backend/tests/test_issue120_story_event_queue.py` | 89 | permission |
| `backend/tests/test_issue120_story_event_queue.py` | 103 | permission |
| `backend/tests/test_issue27_game_progress.py` | 85 | permission |
| `backend/tests/test_issue27_game_progress.py` | 183 | permission |
| `backend/tests/test_issue27_game_progress.py` | 220 | permission |
| `backend/tests/test_issue28_atomic_flags.py` | 13 | AccessPolicy, access_policy |
| `backend/tests/test_issue28_atomic_flags.py` | 58 | AccessPolicy |
| `backend/tests/test_issue28_evidence_collection.py` | 12 | AccessPolicy, access_policy |
| `backend/tests/test_issue28_evidence_collection.py` | 41 | AccessPolicy |
| `backend/tests/test_issue28_evidence_collection.py` | 101 | permission |
| `backend/tests/test_issue28_evidence_collection.py` | 119 | permission |
| `backend/tests/test_issue28_evidence_collection.py` | 128 | permission |
| `backend/tests/test_issue28_evidence_service.py` | 18 | AccessPolicy, access_policy |
| `backend/tests/test_issue28_evidence_service.py` | 40 | AccessPolicy |
| `backend/tests/test_issue28_evidence_service.py` | 132 | permission |
| `backend/tests/test_issue28_evidence_service.py` | 146 | permission |
| `backend/tests/test_issue28_flag_event_integration.py` | 97 | permission |
| `backend/tests/test_issue28_rag_access.py` | 11 | AccessPolicy, access_policy |
| `backend/tests/test_issue28_rag_access.py` | 23 | AccessPolicy |
| `backend/tests/test_issue28_rag_access.py` | 147 | permission |
| `backend/tests/test_issue28_real_progression.py` | 21 | AccessPolicy, access_policy |
| `backend/tests/test_issue28_real_progression.py` | 122 | AccessPolicy |
| `backend/tests/test_issue29_accusation.py` | 139 | permission |
| `backend/tests/test_issue29_accusation_service.py` | 164 | permission |
| `backend/tests/test_issue30_full_game_flow.py` | 12 | AccessPolicy, access_policy |
| `backend/tests/test_issue30_full_game_flow.py` | 40 | AccessPolicy |
| `backend/tests/test_issue33_npc_scenario.py` | 17 | AccessPolicy, access_policy |
| `backend/tests/test_issue33_npc_scenario.py` | 96 | AccessPolicy |
| `backend/tests/test_issue33_npc_scenario.py` | 211 | permission |
| `backend/tests/test_issue63_evidence_api.py` | 11 | AccessPolicy, access_policy |
| `backend/tests/test_issue63_evidence_api.py` | 43 | AccessPolicy |
| `backend/tests/test_issue63_evidence_api.py` | 52 | AccessPolicy |
| `backend/tests/test_issue63_evidence_policy_loader.py` | 8 | AccessPolicy, access_policy |
| `backend/tests/test_issue63_evidence_policy_loader.py` | 24 | AccessPolicy |
| `backend/tests/test_issue63_real_acquisition_setup.py` | 15 | access_policy |
| `backend/tests/test_issue63_real_acquisition_setup.py` | 51 | permission |
| `backend/tests/test_issue63_real_acquisition_setup.py` | 67 | permission |
| `backend/tests/test_issue63_real_acquisition_setup.py` | 88 | permission |
| `backend/tests/test_issue65_evidence_available_api.py` | 10 | AccessPolicy, access_policy |
| `backend/tests/test_issue65_evidence_available_api.py` | 34 | AccessPolicy |
| `backend/tests/test_issue65_evidence_reaction.py` | 1 | authorization |
| `backend/tests/test_mcp_agent_orchestrator.py` | 27 | permission |
| `backend/tests/test_mcp_agent_orchestrator.py` | 296 | permission |
| `backend/tests/test_mcp_agent_orchestrator.py` | 356 | permission |
| `backend/tests/test_mcp_agent_orchestrator.py` | 394 | permission |
| `backend/tests/test_mcp_agent_orchestrator.py` | 425 | permission |
| `backend/tests/test_mcp_client.py` | 14 | permission |
| `backend/tests/test_mcp_client.py` | 226 | permission |
| `backend/tests/test_mcp_client.py` | 254 | permission |
| `backend/tests/test_mcp_context.py` | 70 | permission |
| `backend/tests/test_mcp_context.py` | 80 | permission |
| `backend/tests/test_mcp_context.py` | 90 | permission |
| `backend/tests/test_mcp_deduction_agent.py` | 17 | permission |
| `backend/tests/test_mcp_deduction_agent.py` | 259 | permission |
| `backend/tests/test_mcp_deduction_agent.py` | 283 | permission |
| `backend/tests/test_mcp_deduction_agent.py` | 325 | permission |
| `backend/tests/test_mcp_deduction_agent.py` | 341 | permission |
| `backend/tests/test_mcp_hint_agent.py` | 20 | permission |
| `backend/tests/test_mcp_hint_agent.py` | 261 | permission |
| `backend/tests/test_mcp_hint_agent.py` | 322 | permission |
| `backend/tests/test_mcp_hint_agent.py` | 338 | permission |
| `backend/tests/test_mcp_npc_tools.py` | 19 | AccessPolicy, access_policy |
| `backend/tests/test_mcp_npc_tools.py` | 30 | AccessPolicy |
| `backend/tests/test_npc_access_policy.py` | 4 | access_policy |
| `backend/tests/test_npc_agent_adapter.py` | 64 | permission |
| `backend/tests/test_npc_agent_integration.py` | 25 | AccessPolicy, access_policy |
| `backend/tests/test_npc_agent_integration.py` | 249 | AccessPolicy |
| `backend/tests/test_npc_behavior.py` | 8 | AccessPolicy, access_policy |
| `backend/tests/test_npc_behavior.py` | 35 | AccessPolicy |
| `backend/tests/test_npc_behavior.py` | 208 | permission |
| `backend/tests/test_npc_behavior.py` | 270 | access_policy |
| `backend/tests/test_npc_persona.py` | 124 | permission |
| `backend/tests/test_npc_persona_case001.py` | 14 | access_policy |
| `backend/tests/test_npc_persona_case001.py` | 276 | permission |
| `backend/tests/test_npc_presearch_access.py` | 16 | AccessPolicy, access_policy |
| `backend/tests/test_npc_presearch_access.py` | 23 | AccessPolicy |
| `backend/tests/test_npc_rag_service.py` | 157 | permission |
| `backend/tests/test_npc_rag_service.py` | 175 | permission |
| `backend/tests/test_npc_reaction.py` | 151 | permission |
| `backend/tests/test_npc_response_gate.py` | 162 | authorization |
| `backend/tests/test_npc_response_gate.py` | 193 | authorization |
| `backend/tests/test_npc_session.py` | 148 | permission |
| `backend/tests/test_npc_session.py` | 168 | permission |
| `backend/tests/test_npc_session_persistence.py` | 194 | permission |
| `backend/tests/test_npc_session_repository.py` | 111 | permission |
| `backend/tests/test_npc_statement_progression.py` | 5 | AccessPolicy, access_policy |
| `backend/tests/test_npc_statement_progression.py` | 10 | AccessPolicy |
| `backend/tests/test_npc_trigger.py` | 7 | AccessPolicy, access_policy |
| `backend/tests/test_npc_trigger.py` | 43 | AccessPolicy |
| `backend/tests/test_qdrant_points.py` | 88 | access_policy |
| `backend/tests/test_query_entity_extractor.py` | 112 | permission |
| `backend/tests/test_query_entity_extractor.py` | 217 | permission |
| `backend/tests/test_rag_access.py` | 6 | access_policy |
| `backend/tests/test_rag_access.py` | 73 | AccessPolicy |
| `backend/tests/test_rag_chunk_integration.py` | 16 | access_policy |
| `backend/tests/test_versioned_chapter_progress.py` | 13 | AccessPolicy, access_policy |
| `backend/tests/test_versioned_chapter_progress.py` | 109 | permission |
| `backend/tests/test_versioned_chapter_progress.py` | 118 | permission |
| `backend/tests/test_versioned_chapter_progress.py` | 127 | permission |
| `backend/tests/test_versioned_chapter_progress.py` | 154 | AccessPolicy |
| `docs/day2/06-content-admin.md` | 82 | permission |
| `docs/day2/06-content-admin.md` | 83 | permission |
| `docs/day2/06-content-admin.md` | 84 | permission |
| `docs/day3/01-content-mapping.md` | 112 | visibility |
| `docs/day3/02-content-storage-design.md` | 25 | visibility |
| `docs/day3/07-erd.md` | 62 | visibility |
| `docs/day3/07-erd.md` | 239 | visibility |
| `docs/day4/01-agent-architecture.md` | 75 | authorization |
| `docs/day6/06-security-review.md` | 25 | authorization |
| `frontend/src/components/EndingsDialog.tsx` | 41 | ??? |
| `frontend/src/components/RainCanvas.tsx` | 59 | visibility |
| `frontend/src/components/RainCanvas.tsx` | 67 | visibility |
| `frontend/src/components/RainCanvas.tsx` | 71 | visibility |
| `frontend/src/data/endingScenes.ts` | 31 | ??? |
| `frontend/src/data/endingScenes.ts` | 39 | ??? |
| `frontend/src/screens/Accuse/Accuse.tsx` | 89 | ??? |
| `frontend/src/screens/Chat/Chat.tsx` | 334 | ??? |
| `frontend/src/screens/Relations/Relations.tsx` | 383 | ??? |

### Integration

Total: 348

| File | Line | Matched keyword |
|---|---:|---|
| `README.md` | 274 | retriever |
| `backend/django_service/apps/content/tests.py` | 2654 | get_evidence |
| `backend/django_service/apps/content/tests.py` | 2750 | get_evidence |
| `backend/django_service/apps/content/tests.py` | 2822 | get_evidence |
| `backend/django_service/apps/content/management/commands/import_case001_objectives.py` | 35 | get_evidence |
| `backend/django_service/apps/content/management/commands/import_case001_objectives.py` | 133 | get_evidence |
| `backend/django_service/apps/content/management/commands/import_case001_objectives.py` | 200 | get_evidence |
| `backend/django_service/apps/content/management/commands/import_case001_objectives.py` | 216 | get_evidence |
| `backend/scripts/audit_case001_trigger_security.py` | 15 | retriever |
| `backend/scripts/audit_case001_trigger_security.py` | 18 | retriever |
| `backend/scripts/audit_case001_trigger_security.py` | 19 | retriever |
| `backend/scripts/audit_case001_trigger_security.py` | 22 | retriever |
| `backend/scripts/build_retrieval_eval_provisional.py` | 9 | retriever |
| `backend/scripts/create_retrieval_eval_draft.py` | 13 | retriever |
| `backend/scripts/evaluate_issue24_e2e.py` | 24 | retriever |
| `backend/scripts/evaluate_issue24_e2e.py` | 25 | retriever |
| `backend/scripts/evaluate_issue24_e2e.py` | 26 | retriever |
| `backend/scripts/evaluate_npc_rag_e2e.py` | 51 | retriever |
| `backend/scripts/run_retrieval_eval.py` | 13 | retriever |
| `backend/scripts/run_retrieval_eval.py` | 14 | retriever |
| `backend/scripts/run_retrieval_eval.py` | 15 | retriever |
| `backend/scripts/run_retrieval_eval.py` | 16 | retriever |
| `backend/scripts/run_retrieval_eval.py` | 19 | retriever |
| `backend/scripts/run_retrieval_eval.py` | 23 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 17 | npc_agent |
| `backend/src/backend.egg-info/SOURCES.txt` | 79 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 80 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 81 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 82 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 83 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 84 | evidence_search, retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 85 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 86 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 87 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 88 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 89 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 90 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 91 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 92 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 93 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 94 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 95 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 96 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 97 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 98 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 99 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 100 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 101 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 102 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 186 | evidence_search |
| `backend/src/backend.egg-info/SOURCES.txt` | 187 | retriever |
| `backend/src/backend.egg-info/SOURCES.txt` | 259 | npc_agent |
| `backend/src/backend.egg-info/SOURCES.txt` | 260 | npc_agent |
| `backend/src/backend.egg-info/SOURCES.txt` | 289 | retriever |
| `backend/src/crimescene/README.md` | 22 | retriever |
| `backend/src/crimescene/agents/deduction_agent.py` | 23 | retriever |
| `backend/src/crimescene/agents/deduction_relations.py` | 8 | retriever |
| `backend/src/crimescene/agents/hint_agent.py` | 20 | retriever |
| `backend/src/crimescene/api/app.py` | 24 | npc_agent |
| `backend/src/crimescene/api/app.py` | 50 | retriever |
| `backend/src/crimescene/api/app.py` | 1371 | npc_agent |
| `backend/src/crimescene/api/app.py` | 1420 | npc_agent |
| `backend/src/crimescene/api/app.py` | 1616 | get_evidence |
| `backend/src/crimescene/api/app.py` | 1677 | get_evidence |
| `backend/src/crimescene/api/app.py` | 1701 | get_evidence |
| `backend/src/crimescene/api/app.py` | 1713 | get_evidence |
| `backend/src/crimescene/api/app.py` | 1800 | evidence_detail |
| `backend/src/crimescene/api/app.py` | 1811 | get_evidence |
| `backend/src/crimescene/api/app.py` | 1919 | get_evidence |
| `backend/src/crimescene/api/app.py` | 2004 | get_evidence |
| `backend/src/crimescene/api/app.py` | 2170 | get_evidence |
| `backend/src/crimescene/api/chat_bootstrap.py` | 27 | retriever |
| `backend/src/crimescene/api/django_content_client.py` | 332 | get_evidence |
| `backend/src/crimescene/api/expanded_chat_bootstrap.py` | 25 | retriever |
| `backend/src/crimescene/api/expanded_chat_bootstrap.py` | 26 | retriever |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 179 | get_evidence |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 197 | get_evidence |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 204 | get_evidence |
| `backend/src/crimescene/api/expanded_progression_runtime.py` | 259 | get_evidence |
| `backend/src/crimescene/api/expanded_release_runtime.py` | 161 | get_evidence |
| `backend/src/crimescene/api/investigation_http.py` | 426 | get_evidence |
| `backend/src/crimescene/api/investigation_http.py` | 803 | get_evidence |
| `backend/src/crimescene/chat/npc_chat_runtime.py` | 28 | retriever |
| `backend/src/crimescene/chat/npc_chat_runtime.py` | 32 | retriever |
| `backend/src/crimescene/chat/npc_history_context.py` | 9 | retriever |
| `backend/src/crimescene/chat/npc_history_context.py` | 12 | retriever |
| `backend/src/crimescene/chat/npc_history_display.py` | 9 | retriever |
| `backend/src/crimescene/chat/npc_natural_reply.py` | 6 | retriever |
| `backend/src/crimescene/chat/npc_natural_reply.py` | 9 | retriever |
| `backend/src/crimescene/chat/npc_natural_reply.py` | 10 | retriever |
| `backend/src/crimescene/chat/npc_rag_service.py` | 19 | retriever |
| `backend/src/crimescene/chat/npc_rag_service.py` | 20 | retriever |
| `backend/src/crimescene/chat/npc_rag_service.py` | 23 | retriever |
| `backend/src/crimescene/chat/npc_rag_service.py` | 27 | retriever |
| `backend/src/crimescene/chat/npc_session.py` | 27 | retriever |
| `backend/src/crimescene/chat/npc_session.py` | 28 | retriever |
| `backend/src/crimescene/mcp/evidence_tools.py` | 11 | retriever |
| `backend/src/crimescene/mcp/evidence_tools.py` | 101 | get_evidence |
| `backend/src/crimescene/mcp/server.py` | 26 | retriever |
| `backend/src/crimescene/mcp/server.py` | 29 | retriever |
| `backend/src/crimescene/retriever/README.md` | 1 | retriever |
| `backend/src/crimescene/retriever/README.md` | 14 | evidence_search |
| `backend/src/crimescene/retriever/README.md` | 15 | retriever |
| `backend/src/crimescene/retriever/README.md` | 26 | retriever |
| `backend/src/crimescene/retriever/authorized_hybrid_search.py` | 12 | retriever |
| `backend/src/crimescene/retriever/authorized_hybrid_search.py` | 15 | retriever |
| `backend/src/crimescene/retriever/authorized_hybrid_search.py` | 16 | retriever |
| `backend/src/crimescene/retriever/authorized_multisource_context.py` | 9 | retriever |
| `backend/src/crimescene/retriever/authorized_multisource_context.py` | 10 | retriever |
| `backend/src/crimescene/retriever/authorized_multisource_context.py` | 11 | retriever |
| `backend/src/crimescene/retriever/authorized_multisource_context.py` | 16 | retriever |
| `backend/src/crimescene/retriever/expanded_graph_publication.py` | 3 | evidence_search, retriever |
| `backend/src/crimescene/retriever/graph_context_builder.py` | 6 | retriever |
| `backend/src/crimescene/retriever/graph_context_builder.py` | 10 | retriever |
| `backend/src/crimescene/retriever/graph_context_builder.py` | 11 | retriever |
| `backend/src/crimescene/retriever/graph_evidence_search.py` | 8 | retriever |
| `backend/src/crimescene/retriever/graph_retriever.py` | 1 | retriever |
| `backend/src/crimescene/retriever/graph_retriever.py` | 8 | evidence_search, retriever |
| `backend/src/crimescene/retriever/graph_retriever.py` | 12 | retriever |
| `backend/src/crimescene/retriever/graph_search.py` | 8 | retriever |
| `backend/src/crimescene/retriever/hybrid_search.py` | 9 | retriever |
| `backend/src/crimescene/retriever/hybrid_search.py` | 12 | retriever |
| `backend/src/crimescene/retriever/hybrid_search.py` | 13 | retriever |
| `backend/src/crimescene/retriever/hybrid_search.py` | 17 | retriever |
| `backend/src/crimescene/retriever/multisource_rrf.py` | 8 | retriever |
| `backend/src/crimescene/retriever/multisource_rrf.py` | 9 | evidence_search, retriever |
| `backend/src/crimescene/retriever/multisource_rrf.py` | 10 | retriever |
| `backend/src/crimescene/retriever/multisource_rrf.py` | 11 | retriever |
| `backend/src/crimescene/retriever/multisource_rrf.py` | 12 | retriever |
| `backend/src/crimescene/retriever/multisource_search.py` | 12 | retriever |
| `backend/src/crimescene/retriever/multisource_search.py` | 13 | retriever |
| `backend/src/crimescene/retriever/multisource_search.py` | 14 | retriever |
| `backend/src/crimescene/retriever/multisource_search.py` | 15 | retriever |
| `backend/src/crimescene/retriever/multisource_search.py` | 19 | retriever |
| `backend/src/crimescene/retriever/multisource_search.py` | 23 | retriever |
| `backend/src/crimescene/retriever/multisource_search.py` | 26 | retriever |
| `backend/src/crimescene/retriever/multisource_search.py` | 27 | retriever |
| `backend/src/crimescene/retriever/npc_graph_knowledge_guard.py` | 6 | evidence_search, retriever |
| `backend/src/crimescene/retriever/npc_graph_knowledge_guard.py` | 7 | retriever |
| `backend/src/crimescene/retriever/npc_graph_knowledge_guard.py` | 12 | retriever |
| `backend/src/crimescene/retriever/npc_graph_knowledge_guard.py` | 13 | retriever |
| `backend/src/crimescene/retriever/npc_output_guard.py` | 8 | retriever |
| `backend/src/crimescene/retriever/npc_output_guard.py` | 11 | retriever |
| `backend/src/crimescene/retriever/npc_presearch_access.py` | 12 | retriever |
| `backend/src/crimescene/retriever/npc_presearch_access.py` | 13 | retriever |
| `backend/src/crimescene/retriever/npc_presearch_access.py` | 14 | retriever |
| `backend/src/crimescene/retriever/npc_presearch_access.py` | 15 | retriever |
| `backend/src/crimescene/retriever/npc_response_gate.py` | 8 | retriever |
| `backend/src/crimescene/retriever/npc_response_gate.py` | 12 | retriever |
| `backend/src/crimescene/retriever/npc_response_gate.py` | 13 | retriever |
| `backend/src/crimescene/retriever/npc_response_gate.py` | 14 | retriever |
| `backend/src/crimescene/retriever/npc_response_gate.py` | 17 | retriever |
| `backend/src/crimescene/retriever/query_entity_extractor.py` | 7 | retriever |
| `backend/src/crimescene/retriever/query_entity_extractor.py` | 10 | retriever |
| `backend/src/crimescene/retriever/query_graph_retriever.py` | 8 | retriever |
| `backend/src/crimescene/retriever/query_graph_retriever.py` | 11 | evidence_search, retriever |
| `backend/src/crimescene/retriever/query_graph_retriever.py` | 14 | retriever |
| `backend/src/crimescene/retriever/query_graph_retriever.py` | 18 | retriever |
| `backend/src/crimescene/retriever/query_graph_retriever.py` | 22 | retriever |
| `backend/src/crimescene/retriever/query_graph_retriever.py` | 90 | retriever |
| `backend/src/crimescene/retriever/query_graph_retriever.py` | 99 | retriever |
| `backend/src/crimescene/retriever/retrieval_benchmark.py` | 16 | retriever |
| `backend/src/crimescene/retriever/retrieval_benchmark.py` | 17 | retriever |
| `backend/src/crimescene/retriever/retrieval_benchmark.py` | 20 | retriever |
| `backend/src/crimescene/retriever/rrf_fusion.py` | 7 | retriever |
| `backend/src/crimescene/retriever/rrf_fusion.py` | 10 | retriever |
| `backend/src/crimescene/retriever/search_comparison.py` | 11 | retriever |
| `backend/src/crimescene/retriever/search_comparison.py` | 15 | retriever |
| `backend/src/crimescene/retriever/search_comparison.py` | 16 | retriever |
| `backend/src/crimescene/retriever/search_comparison.py` | 19 | retriever |
| `backend/src/crimescene/retriever/search_comparison.py` | 23 | retriever |
| `backend/src/crimescene/retriever/sparse_search.py` | 16 | retriever |
| `backend/src/crimescene/scenario/investigation_progress.py` | 46 | get_evidence |
| `backend/src/crimescene/scenario/investigation_progress.py` | 59 | get_evidence |
| `backend/src/crimescene/scenario/investigation_progress.py` | 61 | get_evidence |
| `backend/src/crimescene/scenario/investigation_progress.py` | 65 | get_evidence |
| `backend/src/crimescene/scenario/investigation_progress.py` | 126 | get_evidence |
| `backend/src/crimescene/trigger/atomic_dialogue.py` | 18 | retriever |
| `backend/src/crimescene/trigger/atomic_dialogue.py` | 19 | retriever |
| `backend/src/crimescene/trigger/published_npc_acquisition.py` | 130 | get_evidence |
| `backend/tests/README.md` | 29 | evidence_search |
| `backend/tests/README.md` | 30 | retriever |
| `backend/tests/README.md` | 110 | retriever |
| `backend/tests/test_agent_http.py` | 127 | get_evidence |
| `backend/tests/test_agent_integration.py` | 12 | npc_agent |
| `backend/tests/test_agent_integration.py` | 19 | retriever |
| `backend/tests/test_agent_integration.py` | 98 | npc_agent |
| `backend/tests/test_agent_integration.py` | 161 | npc_agent |
| `backend/tests/test_agent_tool_router.py` | 160 | search_evidence |
| `backend/tests/test_atomic_dialogue.py` | 10 | retriever |
| `backend/tests/test_atomic_dialogue.py` | 11 | retriever |
| `backend/tests/test_authorized_hybrid_search.py` | 21 | retriever |
| `backend/tests/test_authorized_hybrid_search.py` | 22 | retriever |
| `backend/tests/test_authorized_hybrid_search.py` | 680 | unlock_evidence |
| `backend/tests/test_authorized_multisource_context.py` | 11 | retriever |
| `backend/tests/test_authorized_multisource_context.py` | 14 | retriever |
| `backend/tests/test_authorized_multisource_context.py` | 15 | retriever |
| `backend/tests/test_authorized_multisource_context.py` | 16 | retriever |
| `backend/tests/test_case001_dialogue.py` | 6 | retriever |
| `backend/tests/test_day5_gameplay_flow.py` | 27 | retriever |
| `backend/tests/test_day5_gameplay_flow.py` | 28 | retriever |
| `backend/tests/test_day6_live_service_integration.py` | 22 | retriever |
| `backend/tests/test_day6_live_service_integration.py` | 25 | evidence_search, retriever |
| `backend/tests/test_day6_live_service_integration.py` | 28 | retriever |
| `backend/tests/test_day6_live_service_integration.py` | 32 | retriever |
| `backend/tests/test_day6_live_service_integration.py` | 35 | retriever |
| `backend/tests/test_day6_live_service_integration.py` | 38 | retriever |
| `backend/tests/test_day6_live_service_integration.py` | 248 | evidence_search |
| `backend/tests/test_day6_live_service_integration.py` | 505 | get_evidence |
| `backend/tests/test_dense_search.py` | 18 | retriever |
| `backend/tests/test_django_content_client.py` | 228 | get_evidence |
| `backend/tests/test_django_content_client.py` | 258 | get_evidence |
| `backend/tests/test_django_content_client.py` | 271 | get_evidence |
| `backend/tests/test_django_content_client.py` | 291 | get_evidence |
| `backend/tests/test_graph_context_builder.py` | 5 | retriever |
| `backend/tests/test_graph_context_builder.py` | 8 | evidence_search, retriever |
| `backend/tests/test_graph_context_builder.py` | 9 | retriever |
| `backend/tests/test_graph_context_builder.py` | 10 | retriever |
| `backend/tests/test_graph_evidence_search.py` | 7 | evidence_search, retriever |
| `backend/tests/test_graph_retriever.py` | 1 | retriever |
| `backend/tests/test_graph_retriever.py` | 7 | retriever |
| `backend/tests/test_graph_retriever.py` | 8 | evidence_search, retriever |
| `backend/tests/test_graph_retriever.py` | 9 | retriever |
| `backend/tests/test_graph_retriever.py` | 10 | retriever |
| `backend/tests/test_graph_retriever.py` | 39 | evidence_search |
| `backend/tests/test_graph_retriever.py` | 50 | evidence_search |
| `backend/tests/test_graph_retriever.py` | 53 | evidence_search |
| `backend/tests/test_graph_retriever.py` | 59 | evidence_search |
| `backend/tests/test_graph_retriever.py` | 78 | evidence_search |
| `backend/tests/test_graph_retriever.py` | 105 | evidence_search |
| `backend/tests/test_graph_retriever.py` | 117 | evidence_search |
| `backend/tests/test_graph_retriever.py` | 131 | evidence_search |
| `backend/tests/test_graph_search.py` | 5 | retriever |
| `backend/tests/test_hybrid_search.py` | 8 | retriever |
| `backend/tests/test_hybrid_search.py` | 9 | retriever |
| `backend/tests/test_hybrid_search.py` | 10 | retriever |
| `backend/tests/test_hybrid_search.py` | 11 | retriever |
| `backend/tests/test_inference_http.py` | 42 | get_evidence |
| `backend/tests/test_inference_http.py` | 48 | get_evidence |
| `backend/tests/test_issue120_story_event_client.py` | 160 | evidence_unlock |
| `backend/tests/test_issue25_atomic_social.py` | 10 | retriever |
| `backend/tests/test_issue28_atomic_flags.py` | 6 | retriever |
| `backend/tests/test_issue28_atomic_flags.py` | 7 | retriever |
| `backend/tests/test_issue32_graph_policy.py` | 8 | retriever |
| `backend/tests/test_issue63_chat_history_api.py` | 7 | retriever |
| `backend/tests/test_issue63_runtime_binding.py` | 7 | npc_agent |
| `backend/tests/test_issue63_runtime_binding.py` | 12 | retriever |
| `backend/tests/test_issue63_runtime_binding.py` | 13 | retriever |
| `backend/tests/test_issue63_runtime_binding.py` | 80 | npc_agent |
| `backend/tests/test_issue65_npc_history_display.py` | 4 | retriever |
| `backend/tests/test_korean_bm25.py` | 9 | retriever |
| `backend/tests/test_mcp_deduction_agent.py` | 120 | search_evidence |
| `backend/tests/test_mcp_evidence_tools.py` | 16 | retriever |
| `backend/tests/test_mcp_evidence_tools.py` | 35 | get_evidence |
| `backend/tests/test_mcp_evidence_tools.py` | 222 | evidence_search |
| `backend/tests/test_mcp_evidence_tools.py` | 287 | evidence_search |
| `backend/tests/test_multisource_rrf.py` | 7 | retriever |
| `backend/tests/test_multisource_rrf.py` | 8 | evidence_search, retriever |
| `backend/tests/test_multisource_rrf.py` | 9 | retriever |
| `backend/tests/test_multisource_rrf.py` | 10 | retriever |
| `backend/tests/test_multisource_rrf.py` | 14 | retriever |
| `backend/tests/test_multisource_rrf.py` | 15 | retriever |
| `backend/tests/test_multisource_search.py` | 8 | retriever |
| `backend/tests/test_multisource_search.py` | 9 | retriever |
| `backend/tests/test_multisource_search.py` | 10 | retriever |
| `backend/tests/test_multisource_search.py` | 11 | retriever |
| `backend/tests/test_multisource_search.py` | 12 | retriever |
| `backend/tests/test_npc_agent_adapter.py` | 12 | npc_agent |
| `backend/tests/test_npc_agent_adapter.py` | 16 | retriever |
| `backend/tests/test_npc_agent_adapter.py` | 43 | npc_agent |
| `backend/tests/test_npc_agent_adapter.py` | 48 | npc_agent |
| `backend/tests/test_npc_agent_adapter.py` | 61 | npc_agent |
| `backend/tests/test_npc_agent_adapter.py` | 75 | npc_agent |
| `backend/tests/test_npc_agent_adapter.py` | 109 | npc_agent |
| `backend/tests/test_npc_agent_integration.py` | 22 | retriever |
| `backend/tests/test_npc_agent_integration.py` | 23 | retriever |
| `backend/tests/test_npc_agent_integration.py` | 69 | npc_agent |
| `backend/tests/test_npc_agent_integration.py` | 152 | npc_agent |
| `backend/tests/test_npc_chat_runtime.py` | 15 | retriever |
| `backend/tests/test_npc_chat_runtime.py` | 19 | retriever |
| `backend/tests/test_npc_graph_knowledge_guard.py` | 7 | evidence_search, retriever |
| `backend/tests/test_npc_graph_knowledge_guard.py` | 8 | retriever |
| `backend/tests/test_npc_graph_knowledge_guard.py` | 9 | retriever |
| `backend/tests/test_npc_graph_knowledge_guard.py` | 10 | retriever |
| `backend/tests/test_npc_graph_knowledge_guard.py` | 13 | retriever |
| `backend/tests/test_npc_history_context.py` | 9 | retriever |
| `backend/tests/test_npc_history_context.py` | 13 | retriever |
| `backend/tests/test_npc_history_context.py` | 16 | retriever |
| `backend/tests/test_npc_natural_reply.py` | 5 | retriever |
| `backend/tests/test_npc_natural_reply.py` | 9 | retriever |
| `backend/tests/test_npc_natural_reply.py` | 10 | retriever |
| `backend/tests/test_npc_output_guard.py` | 7 | retriever |
| `backend/tests/test_npc_output_guard.py` | 11 | retriever |
| `backend/tests/test_npc_output_guard.py` | 14 | retriever |
| `backend/tests/test_npc_presearch_access.py` | 10 | retriever |
| `backend/tests/test_npc_presearch_access.py` | 14 | retriever |
| `backend/tests/test_npc_presearch_access.py` | 141 | evidence_unlock |
| `backend/tests/test_npc_rag_service.py` | 12 | retriever |
| `backend/tests/test_npc_rag_service.py` | 13 | retriever |
| `backend/tests/test_npc_rag_service.py` | 17 | retriever |
| `backend/tests/test_npc_reaction.py` | 10 | retriever |
| `backend/tests/test_npc_response_gate.py` | 8 | retriever |
| `backend/tests/test_npc_response_gate.py` | 9 | retriever |
| `backend/tests/test_npc_response_gate.py` | 13 | retriever |
| `backend/tests/test_npc_response_gate.py` | 14 | retriever |
| `backend/tests/test_npc_response_gate.py` | 17 | retriever |
| `backend/tests/test_npc_response_gate.py` | 18 | retriever |
| `backend/tests/test_npc_session.py` | 6 | retriever |
| `backend/tests/test_npc_session.py` | 7 | retriever |
| `backend/tests/test_npc_session_persistence.py` | 9 | retriever |
| `backend/tests/test_npc_session_persistence.py` | 10 | retriever |
| `backend/tests/test_query_entity_extractor.py` | 5 | retriever |
| `backend/tests/test_query_entity_extractor.py` | 248 | retriever |
| `backend/tests/test_query_graph_retriever.py` | 7 | retriever |
| `backend/tests/test_query_graph_retriever.py` | 8 | evidence_search, retriever |
| `backend/tests/test_query_graph_retriever.py` | 11 | retriever |
| `backend/tests/test_query_graph_retriever.py` | 14 | retriever |
| `backend/tests/test_query_graph_retriever.py` | 17 | retriever |
| `backend/tests/test_retrieval_benchmark.py` | 8 | retriever |
| `backend/tests/test_retrieval_benchmark.py` | 9 | retriever |
| `backend/tests/test_retrieval_benchmark.py` | 14 | retriever |
| `backend/tests/test_retrieval_benchmark.py` | 15 | retriever |
| `backend/tests/test_retrieval_benchmark.py` | 16 | retriever |
| `backend/tests/test_retrieval_eval_dataset.py` | 11 | retriever |
| `backend/tests/test_retrieval_metrics.py` | 7 | retriever |
| `backend/tests/test_rrf_fusion.py` | 7 | retriever |
| `backend/tests/test_rrf_fusion.py` | 8 | retriever |
| `backend/tests/test_rrf_fusion.py` | 12 | retriever |
| `backend/tests/test_search_comparison.py` | 8 | retriever |
| `backend/tests/test_search_comparison.py` | 9 | retriever |
| `backend/tests/test_search_comparison.py` | 10 | retriever |
| `backend/tests/test_sparse_search.py` | 19 | retriever |
| `backend/tests/test_sparse_search.py` | 20 | retriever |
| `docs/architecture/01-system-overview.md` | 202 | retriever |
| `docs/architecture/03-module-interfaces.md` | 24 | retriever |
| `docs/architecture/03-module-interfaces.md` | 143 | retriever |
| `docs/architecture/03-module-interfaces.md` | 152 | retriever |
| `docs/architecture/03-module-interfaces.md` | 279 | retriever |
| `docs/architecture/03-module-interfaces.md` | 280 | retriever |
| `docs/day1/01-codebase-analysis.md` | 35 | retriever |
| `docs/day1/01-codebase-analysis.md` | 106 | retriever |
| `docs/day1/01-codebase-analysis.md` | 107 | retriever |
| `docs/day1/02-django-architecture.md` | 126 | retriever |
| `docs/day1/02-django-architecture.md` | 367 | search_evidence |
| `docs/day1/03-api-contract-v3.md` | 512 | search_evidence |
| `docs/day3/06-architecture.md` | 160 | get_evidence |
| `docs/day4/01-agent-architecture.md` | 31 | retriever |
| `docs/day4/02-agent-mcp-architecture.md` | 62 | npc_agent |
