"""Stage 6 tests for LangSmith observability config and integration_design.md."""

from pathlib import Path

from app.graph import graph
from app.services.observability import configure_langsmith


def test_langsmith_config_loaded_from_env_without_exposing_secrets(monkeypatch):
    secret = "lsv2_pt_test_secret_value_12345"
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", secret)
    monkeypatch.setenv("LANGSMITH_PROJECT", "shramii-test-project")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com")

    status = configure_langsmith()

    assert status["tracing_enabled"] is True
    assert status["api_key_configured"] is True
    assert status["project"] == "shramii-test-project"
    assert status["endpoint"] == "https://api.smith.langchain.com"
    assert secret not in str(status)


def test_workflow_works_with_langsmith_tracing_disabled(monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)

    status = configure_langsmith()
    assert status["tracing_enabled"] is False

    result = graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "raw_call_response": "7",
            "transcript": [],
        }
    )
    assert result["customer_choice"] == "invalid"
    assert result["final_decision"] == "no_action"


def test_integration_design_contains_required_sections():
    doc_path = Path("docs/integration_design.md")
    assert doc_path.exists()
    content = doc_path.read_text(encoding="utf-8")

    for required in (
        "External System Architecture",
        "API Design",
        "Webhook Design",
        "Database Mapping",
        "Failure Handling",
        "Security and Privacy",
        "uq_active_technician_slot",
        "conversation_transcripts",
    ):
        assert required in content
