"""Issue #182: Approved-content natural gameplay E2E."""

import json
import os
import secrets
import subprocess
import sys

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(
    0,
    str(ROOT / "backend/src"),
)


class Playthrough:

    def __init__(self, client, repository, name):

        self.client = client
        self.repository = repository

        self.report = {
            "scenario": name,
            "steps": [],
            "blockers": [],
            "events_acknowledged": [],
        }

        client.cookies.clear()

        response = client.post("/api/games")

        assert response.status_code == 201

        self.sid = response.json()["sessionId"]
        self.base = f"/api/games/{self.sid}"

        assert not self.state().evidence
        assert self.state().score == 0

    def state(self):
        # Read-only server audit.
        return self.repository.load_state(self.sid)

    def record(self, step, status, **data):

        row = {
            "step": step,
            "status": status,
            **data,
        }

        self.report["steps"].append(row)

        print(
            json.dumps(row, ensure_ascii=False),
            flush=True,
        )

    def request(
        self,
        method,
        path,
        *,
        label,
        payload=None,
        expected=200,
        allow_block=False,
    ):

        before = self.state()

        kwargs = (
            {"json": payload}
            if payload is not None
            else {}
        )

        response = self.client.request(
            method,
            self.base + path,
            **kwargs,
        )

        after = self.state()

        row = {
            "http_status": response.status_code,
            "chapter": after.current_chapter,
            "revision": after.revision,
            "score": after.score,
            "evidence": sorted(after.evidence),
        }

        if response.status_code == expected:

            self.record(
                label,
                "PASS",
                **row,
            )

            return response

        # Rejected requests must not mutate state.
        assert after == before, (
            f"Rejected request changed state: {label}"
        )

        self.record(
            label,
            "BLOCKED",
            **row,
        )

        self.report["blockers"].append({
            "step": label,
            "http_status": response.status_code,
        })

        if not allow_block:
            raise RuntimeError(
                f"{label}: HTTP {response.status_code}"
            )

        return None

    def post(
        self,
        path,
        label,
        *,
        extra=None,
        allow_block=False,
    ):

        return self.request(
            "POST",
            path,
            label=label,
            payload={
                "expectedRevision": self.state().revision,
                **(extra or {}),
            },
            allow_block=allow_block,
        )

    def denied(
        self,
        path,
        label,
        *,
        extra=None,
        statuses=(403, 404, 409),
    ):

        before = self.state()

        response = self.client.post(
            self.base + path,
            json={
                "expectedRevision": before.revision,
                **(extra or {}),
            },
        )

        assert response.status_code in statuses, (
            label,
            response.status_code,
        )

        assert self.state() == before

        self.record(
            label,
            "PASS_EXPECTED_DENIAL",
            http_status=response.status_code,
        )

    def advance(self, chapter, allow_block=False):

        result = self.post(
            "/chapter/advance",
            f"ADVANCE_{chapter}",
            extra={"targetChapter": chapter},
            allow_block=allow_block,
        )

        if result is not None:

            assert self.state().current_chapter == chapter

        return result is not None

    def select(self, npc):

        return self.request(
            "POST",
            f"/characters/{npc}/select",
            label=f"SELECT_{npc}",
        )

    def chat(self, question, evidence=None):

        body = {"question": question}

        if evidence:
            body["presentedEvidenceId"] = evidence

        return self.request(
            "POST",
            "/chat",
            label=f"CHAT_{evidence or 'NORMAL'}",
            payload=body,
            allow_block=True,
        )

    def collect(
        self,
        action,
        eid,
        *,
        npc=None,
        allow_block=False,
    ):

        if npc:
            self.select(npc)

        before = self.state()

        result = self.post(
            f"/investigations/{action}",
            f"COLLECT_{eid}",
            allow_block=allow_block,
        )

        if result is None:
            return False

        data = result.json()
        after = self.state()

        assert data["evidenceId"] == eid
        assert eid in after.evidence

        if eid not in before.evidence:

            assert data["created"] is True
            assert after.revision == before.revision + 1
            assert after.score > before.score

        else:

            assert data["created"] is False
            assert after == before

        assert data["score"] == after.score
        assert data["revision"] == after.revision

        return True

    def ack_events(self):

        result = self.request(
            "GET",
            "/story-events/pending",
            label="PENDING_EVENTS",
            allow_block=True,
        )

        if result is None:
            return

        for item in result.json()["items"]:

            key = item["eventKey"]

            detail = self.request(
                "GET",
                f"/story-events/{key}",
                label=f"EVENT_DETAIL_{key}",
                allow_block=True,
            )

            if detail is None:
                continue

            ack = self.request(
                "POST",
                f"/story-events/{key}/ack",
                label=f"EVENT_ACK_{key}",
                allow_block=True,
            )

            if ack is not None:

                self.report["events_acknowledged"].append(
                    key
                )

    def infer_delete(self):

        if not {"E20", "E26"}.issubset(
            self.state().evidence
        ):
            return

        result = self.post(
            "/inferences",
            "INFERENCE_E20_E26",
            extra={
                "evidenceIds": ["E20", "E26"]
            },
            allow_block=True,
        )

        if result is not None:

            accepted = result.json()["accepted"]

            self.record(
                "DELETE_INFERENCE_RESULT",
                "PASS" if accepted else "NOT_ACCEPTED",
                flag_exists=(
                    "INF_POST_EVENT_DELETE"
                    in self.state().flags
                ),
            )

            if accepted:

                assert (
                    "INF_POST_EVENT_DELETE"
                    in self.state().flags
                )

        self.ack_events()

    def ch02(self):

        self.collect(
            "inspect-e12-a", "E12",
            allow_block=True,
        )

        self.collect(
            "inspect-e13-a", "E13",
            allow_block=True,
        )

        self.collect(
            "inspect-e14-a", "E14",
            allow_block=True,
        )

        self.collect(
            "inspect-e15-a", "E15",
            npc="C05",
            allow_block=True,
        )

        self.collect(
            "inspect-e16-a", "E16",
            npc="C09",
            allow_block=True,
        )

        # Never inject a puzzle completion flag.
        self.collect(
            "inspect-e17-a", "E17",
            allow_block=True,
        )

        self.record(
            "FUND_GAP_PUZZLE_STATUS",
            "OBSERVED",
            verified=(
                "ACT_FUND_GAP_PUZZLE_VERIFIED"
                in self.state().flags
            ),
        )

        if {"E13", "E14"}.issubset(
            self.state().evidence
        ):

            self.select("C08")

            self.chat(
                "이 자료에 대해 설명해 주세요.",
                evidence="E14",
            )

            self.post(
                "/scene-completions/sc-0203",
                "SC0203_COMPLETE",
                allow_block=True,
            )

        self.collect(
            "inspect-e18-a", "E18",
            allow_block=True,
        )

    def ch03(self):

        self.collect(
            "inspect-e21-a", "E21",
            allow_block=True,
        )

        self.collect(
            "inspect-e22-a", "E22",
            npc="C04",
            allow_block=True,
        )

        self.collect(
            "inspect-sensor-record", "E23",
            allow_block=True,
        )

        self.collect(
            "inspect-e24-a", "E24",
            allow_block=True,
        )

        self.collect(
            "inspect-emergency-door-record", "E25",
            allow_block=True,
        )

        self.collect(
            "inspect-e26-a", "E26",
            allow_block=True,
        )

        self.infer_delete()

        self.collect(
            "inspect-e28-a", "E28",
            npc="C06",
            allow_block=True,
        )

        self.collect(
            "inspect-e27-a", "E27",
            allow_block=True,
        )

    def run(self, first, second):

        self.request(
            "POST",
            "/prologue/complete",
            label="PROLOGUE_COMPLETE",
        )

        self.advance("CH01")

        self.denied(
            "/chapter/advance",
            "LOCKED_CHAPTER",
            extra={"targetChapter": "CH04"},
        )

        self.denied(
            "/investigations/inspect-e20-a",
            "E20_WITHOUT_E19",
        )

        self.select("C01")
        self.chat("안녕하세요.")

        self.collect("inspect-e11-a", "E11")

        # Duplicate acquisition must not change score.
        self.collect("inspect-e11-a", "E11")

        self.collect("inspect-e19-a", "E19")
        self.collect("inspect-e20-a", "E20")

        self.ack_events()

        for chapter in (first, second):

            self.advance(chapter)

            if chapter == "CH02":
                self.ch02()
            else:
                self.ch03()

            self.ack_events()

        # Revisit CH03 after CH02 if necessary.
        if self.state().current_chapter != "CH03":
            self.advance("CH03")

        if "E27" not in self.state().evidence:

            self.collect(
                "inspect-e27-a", "E27",
                allow_block=True,
            )

        self.ack_events()

        if self.advance("CH04", allow_block=True):

            self.collect(
                "inspect-e29-a", "E29",
                allow_block=True,
            )

            self.ack_events()

        self.request(
            "GET",
            "/objectives",
            label="OBJECTIVES",
            allow_block=True,
        )

        self.request(
            "GET",
            "/evidence",
            label="EVIDENCE_LIST",
        )

        self.request(
            "GET",
            "",
            label="GAME_STATE",
        )

        final = self.state()

        self.report["final"] = {
            "chapter": final.current_chapter,
            "unlocked_chapters": final.unlocked_chapters,
            "evidence": sorted(final.evidence),
            "evidence_count": len(final.evidence),
            "score": final.score,
            "revision": final.revision,
            "e17": "E17" in final.evidence,
            "e26": "E26" in final.evidence,
            "e27": "E27" in final.evidence,
            "e28": "E28" in final.evidence,
            "e29": "E29" in final.evidence,
            "delete_inference": (
                "INF_POST_EVENT_DELETE" in final.flags
            ),
            "fund_gap_verified": (
                "ACT_FUND_GAP_PUZZLE_VERIFIED"
                in final.flags
            ),
        }

        assert "E07" not in final.evidence
        assert "E30" not in final.evidence

        return self.report


def main():

    branch = subprocess.check_output(
        ["git", "branch", "--show-current"],
        cwd=ROOT,
        text=True,
    ).strip()

    assert branch == "test/182-natural-gameplay-e2e"

    output_dir = ROOT / ".local/day8_gameplay"

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    output = output_dir / (
        f"natural-gameplay-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    )

    report = {
        "issue": 182,
        "release": "v0.15.0",
        "isolated_database": True,
        "scenarios": [],
    }

    def save():

        output.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    with TemporaryDirectory(
        prefix="case001-day8-e2e-"
    ) as temp:

        # Configure the isolated database before importing app.
        db = Path(temp) / "game.sqlite3"

        os.environ.update({
            "CRIMESCENE_EXPANDED_DB_PATH": str(db),
            "CRIMESCENE_EXPANDED_RELEASE_VERSION": "v0.15.0",
            "CRIMESCENE_REQUIRE_EXPANDED_TRUTH": "false",
            "CRIMESCENE_SESSION_SECRET": secrets.token_urlsafe(48),
            "CRIMESCENE_COOKIE_SECURE": "false",
            "CRIMESCENE_ALLOW_LOCAL_TEST_SPEECH": "false",
        })

        from crimescene.api.expanded_main import (
            app,
            repository,
            DB_PATH,
        )

        assert DB_PATH == db.resolve()

        save()

        with TestClient(app) as client:

            assert app.state.expanded_runtime_ready

            report["truth_ready"] = (
                app.state.expanded_truth_ready
            )

            print(
                "EXPANDED TRUTH READY:",
                report["truth_ready"],
            )

            print(
                "PUZZLE RELATED API ROUTES:",
                sorted(
                    route_path
                    for route_path in app.openapi()["paths"]
                    if any(
                        word in route_path.lower()
                        for word in (
                            "puzzle",
                            "fund",
                            "accounting",
                        )
                    )
                ),
            )

            for first, second in (
                ("CH02", "CH03"),
                ("CH03", "CH02"),
            ):

                name = f"{first}_FIRST"

                print("\nSCENARIO:", name)

                run = Playthrough(
                    client,
                    repository,
                    name,
                )

                try:

                    run.run(first, second)

                    run.report["execution_complete"] = True

                except Exception as exc:

                    run.report["execution_complete"] = False
                    run.report["error"] = type(exc).__name__

                    print(
                        "SCENARIO ERROR:",
                        type(exc).__name__,
                        str(exc),
                    )

                finally:

                    report["scenarios"].append(
                        run.report
                    )

                    save()

    print("\n[GAMEPLAY SUMMARY]")

    for scenario in report["scenarios"]:

        print(json.dumps({
            "scenario": scenario["scenario"],
            "execution_complete": scenario[
                "execution_complete"
            ],
            "final": scenario.get("final"),
            "blockers": scenario["blockers"],
            "events_acknowledged": scenario[
                "events_acknowledged"
            ],
        }, ensure_ascii=False, indent=2))

    print("RESULT FILE:", output)
    print("EXISTING GAME DATABASE WRITES: 0")
    print("MANUAL EVIDENCE INJECTIONS: 0")
    print("CONTENT APPROVAL CHANGES: 0")


if __name__ == "__main__":
    main()
