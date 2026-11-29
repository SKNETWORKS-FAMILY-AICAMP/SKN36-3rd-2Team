"""Issue #183: expanded live service integration."""

import json
import os
import secrets

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from evaluate_day8_natural_gameplay import (
    ROOT,
    Playthrough,
)


def main():

    output_dir = ROOT / ".local/day8_service_integration"
    output_dir.mkdir(parents=True, exist_ok=True)

    output = output_dir / (
        f"expanded-live-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    )

    report = {
        "content_version": "case001_1120",
        "release": "v0.15.0",
        "checks": [],
    }

    def record(name, **data):

        row = {
            "check": name,
            **data,
        }

        report["checks"].append(row)

        print(json.dumps(
            row,
            ensure_ascii=False,
        ), flush=True)

    try:

        with TemporaryDirectory(
            prefix="case001-day8-live-"
        ) as temp:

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

            with TestClient(app) as client:

                assert app.state.expanded_runtime_ready

                record(
                    "EXPANDED_STARTUP",
                    status="PASS",
                    truth_ready=app.state.expanded_truth_ready,
                    puzzle_ready=app.state.fund_gap_puzzle_ready,
                )

                game = Playthrough(
                    client,
                    repository,
                    "EXPANDED_LIVE",
                )

                game.request(
                    "POST",
                    "/prologue/complete",
                    label="PROLOGUE_COMPLETE",
                )

                game.advance("CH01")

                def verify_agents(label):

                    before = game.state()

                    requests = {
                        "deduction": {
                            "message": "현재 확보한 증거를 분석해 주세요.",
                        },
                        "hint": {
                            "level": 2,
                        },
                        "assist": {
                            "message": "현재 증거를 바탕으로 다음 조사 방향을 알려 주세요.",
                            "level": 2,
                        },
                    }

                    for endpoint, body in requests.items():

                        response = client.post(
                            game.base + f"/agents/{endpoint}",
                            json={
                                "expectedRevision": before.revision,
                                **body,
                            },
                        )

                        record(
                            f"{label}_{endpoint.upper()}",
                            http_status=response.status_code,
                            state_unchanged=game.state() == before,
                        )

                        assert response.status_code == 200, (
                            endpoint,
                            response.status_code,
                        )

                        data = response.json()

                        assert data["revision"] == before.revision
                        assert game.state() == before

                        items = (
                            [data["deduction"], data["hint"]]
                            if endpoint == "assist"
                            else [data]
                        )

                        for item in items:

                            assert item["text"].strip()
                            assert isinstance(
                                item["sourceIds"], list
                            )

                            assert item["revision"] == before.revision

                        record(
                            f"{label}_{endpoint.upper()}_RESULT",
                            status="PASS",
                            results=[
                                {
                                    "agentType": item["agentType"],
                                    "status": item["status"],
                                    "sourceIds": item["sourceIds"],
                                }
                                for item in items
                            ],
                        )

                # Empty evidence scope.
                verify_agents("EMPTY")

                game.collect("inspect-e11-a", "E11")
                game.collect("inspect-e19-a", "E19")
                game.collect("inspect-e20-a", "E20")

                # Collected evidence scope.
                verify_agents("COLLECTED")

                game.select("C01")

                response = game.chat(
                    "이 사건에 대해 이야기해 주세요."
                )

                assert response is not None
                assert response.json()["display_text"].strip()

                record(
                    "NPC_CHAT",
                    status="PASS",
                    http_status=response.status_code,
                )

                # Reject stale revision.
                before = game.state()

                response = client.post(
                    game.base + "/agents/hint",
                    json={
                        "expectedRevision": before.revision - 1,
                        "level": 2,
                    },
                )

                assert response.status_code == 409
                assert game.state() == before

                record(
                    "AGENT_STALE_REVISION",
                    status="PASS",
                )

                # Reject another player's session access.
                outsider = TestClient(app)

                try:

                    assert outsider.post(
                        "/api/games"
                    ).status_code == 201

                    response = outsider.post(
                        game.base + "/agents/hint",
                        json={
                            "expectedRevision": before.revision,
                            "level": 2,
                        },
                    )

                    assert response.status_code == 404

                finally:

                    outsider.close()

                assert game.state() == before

                record(
                    "AGENT_SESSION_ISOLATION",
                    status="PASS",
                )

                game.advance("CH02")

                game.collect("inspect-e12-a", "E12")
                game.collect("inspect-e13-a", "E13")

                before = game.state()

                response = client.get(
                    game.base + "/puzzles/fund-gap"
                )

                expected = (
                    200
                    if app.state.fund_gap_puzzle_ready
                    else 503
                )

                assert response.status_code == expected
                assert game.state() == before

                record(
                    "PUZZLE_APPROVAL_GATE",
                    status="PASS",
                    http_status=response.status_code,
                )

                report["final"] = {
                    "chapter": before.current_chapter,
                    "revision": before.revision,
                    "score": before.score,
                    "evidence": sorted(before.evidence),
                }

                report["gameplay_steps"] = game.report["steps"]

            assert not app.state.expanded_runtime_ready

            record(
                "RUNTIME_SHUTDOWN",
                status="PASS",
            )

        report["execution_complete"] = True

    except Exception as exc:

        report["execution_complete"] = False
        report["error_type"] = type(exc).__name__

        raise

    finally:

        output.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        print("RESULT FILE:", output)


if __name__ == "__main__":
    main()
