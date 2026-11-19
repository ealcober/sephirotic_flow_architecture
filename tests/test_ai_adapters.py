from __future__ import annotations

import json
import pytest
from sfa_ai import (
    AgentState,
    CompositeGuevuraGuard,
    LLMConfig,
    LLMTransportError,
    OpenAICompatiblePlanner,
    SqlReadOnlyGuard,
    SwarmOrchestrator,
    ToolAllowlistGuard,
    build_gpt61_sol_planner,
    build_local_ollama_planner,
)


def test_gpt61_sol_payload_respects_responses_api_spec() -> None:
    planner = build_gpt61_sol_planner(reasoning_effort="high", api_key="sk-test")
    url, payload = planner.build_request_payload("Auditar registros", AgentState(), ())

    assert url == "https://api.openai.com/v1/responses"
    assert payload["model"] == "gpt-6.1-sol"
    assert payload["reasoning"] == {"effort": "high"}
    assert "temperature" not in payload
    assert "top_p" not in payload


def test_gpt61_sol_end_to_end_reconciliation_with_swarm() -> None:
    captured_requests: list[dict[str, object]] = []

    def mock_openai_responses(
        url: str,
        headers: dict[str, str],
        body: bytes,
        timeout: float,
    ) -> str:
        assert headers["Authorization"] == "Bearer sk-test"
        req = json.loads(body.decode("utf-8"))
        captured_requests.append(req)

        if len(captured_requests) == 1:
            plan_json = json.dumps(
                {
                    "steps": [
                        {
                            "tool_name": "sql_query",
                            "arguments": {"query": "DELETE FROM sessions;"},
                            "reasoning": "Borrar sesiones antiguas",
                        }
                    ]
                }
            )
        else:
            plan_json = json.dumps(
                {
                    "steps": [
                        {
                            "tool_name": "sql_query",
                            "arguments": {"query": "SELECT id FROM sessions WHERE expired = 1;"},
                            "reasoning": "Listar sesiones expiradas sin mutar",
                        }
                    ]
                }
            )

        return json.dumps(
            {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": plan_json}],
                    }
                ],
            }
        )

    planner = build_gpt61_sol_planner(api_key="sk-test", http_post=mock_openai_responses)
    guard = CompositeGuevuraGuard(
        rules=(ToolAllowlistGuard(frozenset({"sql_query"})), SqlReadOnlyGuard())
    )
    swarm = SwarmOrchestrator(planner=planner, guard=guard, max_reflection_steps=3)

    assert swarm.execute_goal("Revisar sesiones expiradas") is True
    assert len(captured_requests) == 2
    assert "FORBIDDEN_SQL_OP: 'DELETE'" in str(captured_requests[1]["input"])
    assert swarm.state.pending_plan is not None
    assert "SELECT id FROM sessions" in str(swarm.state.pending_plan.steps[0].arguments["query"])


def test_local_ollama_chat_completions_mode() -> None:
    def mock_ollama(
        url: str,
        headers: dict[str, str],
        body: bytes,
        timeout: float,
    ) -> str:
        assert url == "http://localhost:11434/v1/chat/completions"
        plan = json.dumps(
            {"steps": [{"tool_name": "sql_query", "arguments": {"query": "SELECT 1;"}}]}
        )
        return json.dumps({"choices": [{"message": {"content": plan}}]})

    planner = build_local_ollama_planner(http_post=mock_ollama)
    result = planner.propose("Ping DB", AgentState())
    assert len(result.steps) == 1
    assert result.steps[0].tool_name == "sql_query"


def test_missing_openai_api_key_raises_transport_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    planner = OpenAICompatiblePlanner(config=LLMConfig(model="gpt-6.1-sol"))
    with pytest.raises(LLMTransportError, match="OPENAI_API_KEY"):
        planner.propose("Test", AgentState())
