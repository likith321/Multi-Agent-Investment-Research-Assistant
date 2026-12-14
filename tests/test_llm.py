"""Offline provider selection, request shape, and error-handling checks."""
import sys
from types import SimpleNamespace

import pytest

from utils import llm


@pytest.fixture
def config_file(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    monkeypatch.setattr(llm, "ENV_PATH", path)
    monkeypatch.setattr(llm, "load_dotenv", lambda *a, **kw: None)
    for name in ("GROQ_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "GROQ_MODEL"):
        monkeypatch.delenv(name, raising=False)
    return path


@pytest.mark.parametrize("content, expected", [
    ("GROQ_API_KEY=groq-test\nGEMINI_API_KEY=\n", ("groq", "groq-test")),
    ("GROQ_API_KEY=\nGEMINI_API_KEY=gemini-test\n", ("gemini", "gemini-test")),
    ("GROQ_API_KEY=groq-test\nGEMINI_API_KEY=gemini-test\n", ("groq", "groq-test")),
    ("GOOGLE_API_KEY=alias-test\n", ("gemini", "alias-test")),
])
def test_provider_from_key(config_file, content, expected):
    config_file.write_text(content)
    assert llm._get_provider_and_key() == expected


def test_removed_key_does_not_use_stale_environment(config_file, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "old-key")
    config_file.write_text("GEMINI_API_KEY=gemini-test\n")
    assert llm._get_provider_and_key() == ("gemini", "gemini-test")
    config_file.write_text("GROQ_API_KEY=\nGEMINI_API_KEY=\n")
    with pytest.raises(RuntimeError, match="not configured"):
        llm._get_provider_and_key()


def test_environment_only_configuration(config_file, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "deployment-key")
    assert llm._get_provider_and_key() == ("groq", "deployment-key")


def test_switches_without_restart(config_file):
    config_file.write_text("GROQ_API_KEY=groq-test\nGEMINI_API_KEY=gemini-test\n")
    assert llm._get_provider_and_key()[0] == "groq"
    config_file.write_text("GROQ_API_KEY=\nGEMINI_API_KEY=gemini-test\n")
    assert llm._get_provider_and_key()[0] == "gemini"


@pytest.mark.parametrize("provider", ["groq", "gemini"])
def test_dispatch_keeps_temperature(monkeypatch, provider):
    monkeypatch.setattr(llm, "_get_provider_and_key", lambda: (provider, "test-key"))
    calls = []
    def fake(prompt, key, temperature):
        calls.append((prompt, key, temperature))
        return "  analysis  "
    monkeypatch.setattr(llm, "ask_" + provider, fake)
    assert llm.ask_llm("evidence", temperature=0.0) == "analysis"
    assert calls == [("evidence", "test-key", 0.0)]


@pytest.mark.parametrize("content, reason, succeeds", [
    ("report", "stop", True),
    ("", "stop", False),
    ("partial JSON", "length", False),
])
def test_groq_request_and_output(monkeypatch, content, reason, succeeds):
    calls = {}
    class FakeGroq:
        def __init__(self, **kwargs):
            calls["client"] = kwargs
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def create(self, **kwargs):
            calls["request"] = kwargs
            return SimpleNamespace(choices=[SimpleNamespace(
                finish_reason=reason, message=SimpleNamespace(content=content))])
    monkeypatch.setitem(sys.modules, "groq", SimpleNamespace(Groq=FakeGroq))
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    if succeeds:
        assert llm.ask_groq("evidence", "test-key", 0.0) == "report"
    else:
        with pytest.raises(RuntimeError):
            llm.ask_groq("evidence", "test-key", 0.0)
    assert calls["client"]["max_retries"] == 1
    assert calls["request"]["model"] == "openai/gpt-oss-120b"
    assert calls["request"]["temperature"] == 0.0
    assert calls["request"]["include_reasoning"] is False


@pytest.mark.parametrize("status, expected", [(401, "authentication"), (429, "usage limit"), (404, "model is unavailable"), (503, "request failed")])
def test_errors_hide_keys_and_provider(monkeypatch, status, expected):
    class ProviderError(Exception):
        status_code = status
    def fail(*args):
        raise ProviderError("Groq Gemini secret-test-key request-url")
    monkeypatch.setattr(llm, "_ask_llm", fail)
    with pytest.raises(RuntimeError) as caught:
        llm.ask_llm("evidence")
    text = str(caught.value)
    assert expected in text
    assert "secret-test-key" not in text
    assert "Groq" not in text and "Gemini" not in text
