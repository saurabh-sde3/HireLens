"""The Bedrock provider, with the network call replaced by a fake."""
import json
from types import SimpleNamespace

import pytest

from app.services import ai


class FakeMessages:
    def __init__(self, payload, stop_reason="end_turn"):
        self.payload = payload
        self.stop_reason = stop_reason
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(stop_reason=self.stop_reason,
                               content=[SimpleNamespace(type="text", text=json.dumps(self.payload))])


def _provider(payload, stop_reason="end_turn"):
    p = ai.BedrockProvider.__new__(ai.BedrockProvider)
    p.model = "anthropic.claude-opus-5-5"
    p.client = SimpleNamespace(messages=FakeMessages(payload, stop_reason))
    p.use_embeddings = False
    return p


def test_jd_extraction_request_and_parse():
    payload = {"title": "X", "must_have_skills": ["python", "Django or FastAPI"], "nice_to_have_skills": ["k8s"],
               "min_years_experience": 4, "education_level": "bachelor", "location": "Pune", "work_mode": "remote",
               "responsibilities": [], "summary": "Backend role"}
    p = _provider(payload)
    out = ai.clean_jd_profile(p.extract_jd("some jd text", "Backend Engineer"))
    call = p.client.messages.calls[0]
    assert call["model"] == "anthropic.claude-opus-5-5"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert out["title"] == "Backend Engineer"
    assert out["must_have_skills"] == ["Python", "Django / FastAPI"]
    assert out["nice_to_have_skills"] == ["Kubernetes"]
    assert out["source"] == "ai"


def test_refusal_raises_ai_error():
    p = _provider({}, stop_reason="refusal")
    with pytest.raises(ai.AIError):
        p.extract_resume("resume text")


def test_pipeline_falls_back_to_rules_on_final_attempt():
    from app.services.pipeline import _with_fallback

    def boom():
        raise ai.AIError("down")

    with pytest.raises(ai.AIError):
        _with_fallback(boom, lambda: "rules", final_attempt=False)
    assert _with_fallback(boom, lambda: "rules", final_attempt=True) == "rules"
