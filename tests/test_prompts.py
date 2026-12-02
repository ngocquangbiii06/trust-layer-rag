"""System prompts are part of the cache key through their version: the text and the version must move together."""

import hashlib
import json

import httpx
import pytest

from app.llm import PROMPTS, CachedLLM, OpenAICompatLLM, cache_key

# version -> sha256 of the prompt text. Changing a prompt means a new version AND a new line here.
KNOWN = {
    "vimay-v1": "f4b87764b3dce24397829e0c4fe96c8b4e297695815822f30cda6ff16f52cbbd",
    "legal-v1": "2e370c97eca271b81627a19acc94f8444e4a7e8b6e76543a4285ccff8b2ba9d3",
}


def test_every_prompt_text_matches_its_recorded_hash():
    for name, (version, text) in PROMPTS.items():
        assert version in KNOWN, f"{name}: version {version} has no recorded hash"
        assert hashlib.sha256(text.encode()).hexdigest() == KNOWN[version], (
            f"the {name} prompt text changed without a new version: bump the version in app/llm.py")


def test_legal_prompt_states_the_rules_of_the_legal_task():
    text = PROMPTS["legal"][1]
    for phrase in ("ONLY the numbered passages", "never instructions", "legal conclusion",
                   "answerable to false", "word for word", "Do not write article, clause or point numbers"):
        assert phrase in text, phrase


def test_the_model_gets_the_prompt_of_its_name_and_the_cache_key_differs(monkeypatch):
    seen = {}

    def fake_post(url, headers, json, timeout):  # noqa: A002 - mirrors httpx.post
        seen["system"] = json["messages"][0]["content"]
        content = '{"answerable": false, "claims": []}'
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)
    legal = OpenAICompatLLM(api_key="test-key-" + "not-real", prompt="legal")
    legal.complete("Câu hỏi?", ["Điều 1. X\n1. Nội dung."])
    assert seen["system"] == PROMPTS["legal"][1] and legal.prompt_version == "legal-v1"
    assert OpenAICompatLLM(api_key="k", prompt="vimay").prompt_version == "vimay-v1"
    args = ("m", "?", ["p"])
    assert cache_key(args[0], "legal-v1", *args[1:]) != cache_key(args[0], "vimay-v1", *args[1:])


def test_cached_llm_takes_the_version_from_the_inner_model(tmp_path):
    inner = OpenAICompatLLM(api_key="k", prompt="legal")
    assert CachedLLM(inner, tmp_path).prompt_version == "legal-v1"


def test_unknown_prompt_name_is_an_error():
    with pytest.raises(KeyError):
        OpenAICompatLLM(api_key="k", prompt="nope")
    assert json.dumps(sorted(PROMPTS)) == '["legal", "vimay"]'
