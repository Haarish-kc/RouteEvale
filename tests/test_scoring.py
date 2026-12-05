from __future__ import annotations

from evals.scoring import last_number, score


def test_last_number_strips_commas_and_trailing_period():
    assert last_number("1,250.50") == 1250.5
    assert last_number("The total is 1,250.50.") == 1250.5
    assert last_number("no numbers here") is None


def test_correct_answer_with_no_tools_fails_tools_ok():
    task = {
        "expected": 300,
        "required_tools": ["lookup", "calculator"],
        "min_steps": 3,
    }
    result = {
        "answer": "300",
        "tools_used": [],
        "steps": 1,
        "error": None,
    }
    scored = score(task, result)
    assert scored["answer_ok"] is True
    assert scored["tools_ok"] is False
    assert scored["steps_ok"] is True
    assert scored["passed"] is False
