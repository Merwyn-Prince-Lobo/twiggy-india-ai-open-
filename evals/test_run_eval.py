import json
import sys
from argparse import Namespace
from pathlib import Path
from typing import Any

import pytest

import run_eval


class FakeResponse:
    def __init__(self, payload: dict[str, Any] | None = None) -> None:
        self.status_code = 200
        self.is_success = True
        self._payload = payload or {}

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *_: Any) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self._payload

    def iter_lines(self) -> list[str]:
        return [
            "data: "
            + json.dumps(
                {
                    "type": "error",
                    "detail": "daily quota exhausted",
                    "provider_status_code": 429,
                    "rate_limit_period": "daily",
                    "retryable": False,
                }
            ),
            "",
        ]


class FakeClient:
    def __init__(self, **_: Any) -> None:
        self.token_requests = 0
        self.chat_requests = 0

    def __enter__(self) -> FakeClient:
        return self

    def __exit__(self, *_: Any) -> None:
        return None

    def post(self, *_: Any, **kwargs: Any) -> FakeResponse:
        del kwargs
        self.token_requests += 1
        return FakeResponse({"token": "test-token"})

    def stream(self, *_: Any, **kwargs: Any) -> FakeResponse:
        del kwargs
        self.chat_requests += 1
        return FakeResponse()


def test_model_specific_checkpoint_names_and_rejects_mixed_model(
    tmp_path: Path,
) -> None:
    first = run_eval._results_path_for_model("models/gemini-flash-lite")
    second = run_eval._results_path_for_model("models/gemini-flash")
    assert first != second

    checkpoint = tmp_path / "old.jsonl"
    checkpoint.write_text(
        json.dumps({"intent_id": 1, "model": "older-model"}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="fresh results file"):
        run_eval._read_latest_results(checkpoint, "new-model")


def test_daily_limit_stops_eval_and_writes_model_checkpoint(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    client = FakeClient()
    monkeypatch.setattr(run_eval.httpx2, "Client", lambda **_: client)
    monkeypatch.setattr(
        run_eval,
        "_load_intents",
        lambda: [
            {
                "id": 1,
                "profile": {"diet": "veg", "city": "Bengaluru"},
                "text": "Find dinner",
                "expect": {"diet_ok": True},
            },
            {
                "id": 2,
                "profile": {"diet": "veg", "city": "Bengaluru"},
                "text": "Find another dinner",
                "expect": {"diet_ok": True},
            },
        ],
    )
    monkeypatch.setattr(run_eval, "_load_dishes", lambda: {})
    results_path = tmp_path / "results-model-a.jsonl"
    args = Namespace(
        base_url="http://127.0.0.1:8000",
        limit=2,
        max_retries=4,
        model="model-a",
        requests_per_minute=5,
        results=results_path,
    )

    exit_code = run_eval._run(args)

    records = [
        json.loads(line)
        for line in results_path.read_text(encoding="utf-8").splitlines()
    ]
    assert exit_code == 2
    assert client.token_requests == 1
    assert client.chat_requests == 1
    assert records[0]["model"] == "model-a"
    assert records[0]["status"] == "daily_limit"


def test_eval_cli_documents_default_request_rate(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "argv", ["run_eval.py", "--help"])

    with pytest.raises(SystemExit) as exit_error:
        run_eval.main()

    assert exit_error.value.code == 0
    help_text = capsys.readouterr().out
    assert "--requests-per-minute" in help_text
    assert "default: 10" in help_text
