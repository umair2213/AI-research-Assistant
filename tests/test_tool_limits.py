from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from agents.tool_loop import ToolBox

runs = []


@tool
def alpha(q: str) -> str:
    """alpha"""
    runs.append(("alpha", q))
    return f"result for {q}"


@tool
def beta(q: str) -> str:
    """beta"""
    runs.append(("beta", q))
    return f"result for {q}"


@tool
def broken(q: str) -> str:
    """broken"""
    runs.append(("broken", q))
    raise ValueError("no")


def ask(box, name, q):
    calls = [{"name": name, "args": {"q": q}, "id": f"id-{len(runs)}-{q}"}]
    return box.run(AIMessage(content="", tool_calls=calls))[-1].content


def box():
    runs.clear()
    return ToolBox("researcher", [alpha, beta, broken])


def test_three_in_a_row_then_another_tool():
    b = box()
    for q in "123":
        ask(b, "alpha", q)
    assert "3 times in a row" in ask(b, "alpha", "4")
    ask(b, "beta", "x")
    assert "result for 4" in ask(b, "alpha", "4")
    assert [n for n, _ in runs] == ["alpha"] * 3 + ["beta", "alpha"]


def test_five_calls_in_total():
    b = box()
    for q in "123":
        ask(b, "alpha", q)
    ask(b, "beta", "x")
    for q in "45":
        ask(b, "alpha", q)
    ask(b, "beta", "y")
    assert "switched off" in ask(b, "alpha", "6")
    assert sum(n == "alpha" for n, _ in runs) == 5


def test_repeat_returns_earlier_result_without_running():
    b = box()
    ask(b, "alpha", "1")
    assert "result for 1" in ask(b, "alpha", "1")
    assert len(runs) == 1


def test_repeat_within_one_turn_runs_once():
    b = box()
    calls = [{"name": "alpha", "args": {"q": "1"}, "id": i} for i in ("a", "b")]
    answers = b.run(AIMessage(content="", tool_calls=calls))[1:]
    assert len(runs) == 1 and all("result for 1" in m.content for m in answers)


def test_failed_call_may_be_tried_once_more():
    b = box()
    ask(b, "broken", "1")
    ask(b, "broken", "1")
    assert "failed twice" in ask(b, "broken", "1")
    assert len(runs) == 2


def test_refused_call_neither_counts_nor_ends_a_streak():
    b = box()
    ask(b, "broken", "1")
    ask(b, "broken", "1")
    for q in "123":
        ask(b, "alpha", q)
    assert "failed twice" in ask(b, "broken", "1")
    assert "3 times in a row" in ask(b, "alpha", "4")
    assert b._calls["broken"] == 2
