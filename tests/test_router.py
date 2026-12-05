from __future__ import annotations

import pytest

from app import router


def test_short_prompt_goes_cheap():
    tier, reason = router.choose("rules", [{"role": "user", "content": "What is 2+2?"}])
    assert tier == "cheap"
    assert reason == "short prompt, no hard keywords"


def test_hard_keyword_goes_strong_with_keyword_in_reason():
    tier, reason = router.choose(
        "rules",
        [{"role": "user", "content": "Please analyze this sales trend"}],
    )
    assert tier == "strong"
    assert "analyze" in reason


def test_code_and_long_prompt_reasons():
    tier_code, reason_code = router.choose(
        "rules",
        [{"role": "user", "content": "Fix this:\ndef foo():\n    return 1"}],
    )
    assert tier_code == "strong"
    assert reason_code == "code present"

    tier_long, reason_long = router.choose(
        "rules",
        [{"role": "user", "content": "a" * 1501}],
    )
    assert tier_long == "strong"
    assert reason_long == "long prompt"


def test_ignores_system_prompt_and_observations():
    messages = [
        {"role": "system", "content": "Think step by step and debug everything."},
        {"role": "user", "content": "What is 17 * 23?"},
        {"role": "assistant", "content": '{"tool": "calculator", "input": "17*23"}'},
        {"role": "user", "content": "Observation: analyze and compare total combined 391"},
    ]
    tier, reason = router.choose("rules", messages)
    assert tier == "cheap"
    assert reason == "short prompt, no hard keywords"


def test_forced_policies_and_unknown_policy():
    msgs = [{"role": "user", "content": "hi"}]
    assert router.choose("always_cheap", msgs) == ("cheap", "forced")
    assert router.choose("always_strong", msgs) == ("strong", "forced")
    with pytest.raises(ValueError):
        router.choose("bad_policy", msgs)
