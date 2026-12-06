"""Writers' room debate (shorts/daily/debate.py): rival editor bar, one rewrite, fail closed."""
from daily import debate

TOPIC = {"question": "Why is every lighthouse dressed differently?"}
FACTS = [{"claim": "Patterns let sailors tell lighthouses apart by day."}]


class Editor:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def generate_json(self, *a, **k):
        self.calls += 1
        return self.answers.pop(0)


def score(n, acc=10, fix=()):
    s = {c: n for c in debate.CRITERIA}
    s["accuracy"] = acc
    return {"scores": s, "must_fix": list(fix), "verdict": ""}


def test_bar_is_high_and_accuracy_must_be_perfect():
    assert debate.MIN_SCORE >= 8 and debate.MIN_AVG >= 8.5
    assert debate.passes(score(9))[0]
    assert not debate.passes(score(9, acc=9))[0]
    assert not debate.passes(score(7))[0]
    assert not debate.passes(score(10, fix=["cut line 3"]))[0]


def test_pass_first_time_needs_no_rewrite():
    ed = Editor(score(9))
    out, rec = debate.run(ed, None, TOPIC, FACTS, {"v": 1}, {}, lambda n: (_ for _ in ()).throw(AssertionError))
    assert out == {"v": 1} and ed.calls == 1 and rec["rounds"][0]["pass"]


def test_one_rewrite_on_notes_then_pass():
    seen = []
    ed = Editor(score(6, fix=["hook is slow"]), score(9))
    out, rec = debate.run(ed, None, TOPIC, FACTS, {"v": 1}, {}, lambda n: (seen.append(n), ({"v": 2}, [], {}))[1])
    assert out == {"v": 2} and "hook is slow" in seen[0] and len(rec["rounds"]) == 2


def test_still_weak_after_rewrite_is_dropped():
    ed = Editor(score(6), score(7))
    out, rec = debate.run(ed, None, TOPIC, FACTS, {"v": 1}, {}, lambda n: ({"v": 2}, [], {}))
    assert out is None and "below the editor's bar" in rec["dropped"]


def test_rewrite_failing_lint_is_dropped():
    ed = Editor(score(6))
    out, rec = debate.run(ed, None, TOPIC, FACTS, {"v": 1}, {}, lambda n: ({"v": 2}, ["too long"], {}))
    assert out is None and "lint" in rec["dropped"]


def test_plan_fails_closed_without_an_editor(monkeypatch):
    for k in ("OPENAI_API_KEY", "GEMINI_API_KEY", "GH_MODELS_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    assert debate.editor_client() is None
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    assert isinstance(debate.editor_client(), debate.OpenAIEditor)
    import inspect
    from daily import run_daily
    assert "nothing ships unreviewed" in inspect.getsource(run_daily.plan)
