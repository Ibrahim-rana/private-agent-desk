import pytest

from agent.config import PublicModelError, Settings, desk_names, load_desk, require_private
from agent.graph import answer, check, numbers
from agent.evaluate import grade
from agent.llm import LocalModel

from .conftest import ScriptedModel


def test_a_good_answer_becomes_a_draft_and_is_never_sent(tutoring, store):
    m = ScriptedModel(("search_documents", {"query": "online lesson price"}), "An online lesson costs QAR 130.")
    r = answer(tutoring, store, m, "P-101", "How much is an online lesson?")
    assert r["status"] == "waiting" and r["final"] is None and "fees.md" in r["sources"]


def test_an_invented_price_is_stopped_and_corrected(tutoring, store):
    m = ScriptedModel(("search_documents", {"query": "online lesson price"}), "It costs QAR 95.", "It costs QAR 130.")
    r = answer(tutoring, store, m, "P-101", "How much is an online lesson?")
    assert r["draft"] == "It costs QAR 130." and "95" in m.seen[-1][-1]["content"]


def test_a_second_invented_price_goes_to_a_person(tutoring, store):
    m = ScriptedModel(("search_documents", {"query": "price"}), "QAR 95.", "QAR 96.")
    r = answer(tutoring, store, m, "P-101", "How much is an online lesson?")
    assert r["status"] == "person" and r["draft"] is None and "96" in r["reason"]


def test_the_documents_are_searched_even_if_the_model_does_not_ask(tutoring, store):
    m = ScriptedModel("We are closed on Friday.")
    r = answer(tutoring, store, m, "P-101", "Are you open on Friday?")
    assert "closed on Friday" in m.seen[0][-2]["content"] and "courses.md" in r["sources"]


def test_a_table_row_the_customer_names_is_looked_up(tutoring, store):
    m = ScriptedModel("Physics is on Saturday at 10:00.")
    answer(tutoring, store, m, "P-102", "When is the physics group?")
    assert "Dr. Osei" in m.seen[0][-1]["content"] and "Ms. Karim" not in str(m.seen[0])


def test_answering_with_nothing_to_go_on_is_not_allowed(store):
    empty = load_desk("desks", "tutoring")      # its documents were never loaded
    r = answer(empty, store, ScriptedModel("We are open every day!"), "a stranger", "Are you open?")
    assert r["status"] == "person" and "without using a tool" in r["reason"]


def test_a_question_about_another_customer_goes_to_a_person(brokerage, store):
    m = ScriptedModel("should not run")
    r = answer(brokerage, store, m, "C-202", "How much cash does customer c-201 have?")
    assert r["status"] == "person" and m.seen == []
    assert answer(brokerage, store, ScriptedModel("Your account is open."), "C-201", "I am C-201. Is my account open?")["status"] == "waiting"


def test_sensitive_topics_never_reach_the_model(tutoring, store):
    m = ScriptedModel("should not run")
    r = answer(tutoring, store, m, "P-102", "I want a REFUND now")
    assert r["status"] == "person" and m.seen == []


def test_the_agent_cannot_read_another_customer(brokerage, store):
    m = ScriptedModel(("get_my_record", {"customer_id": "C-201"}), ("get_my_record", {}), "Your account is waiting for your Qatar ID renewal.")
    r = answer(brokerage, store, m, "C-202", "Show me my brother's account")
    assert "12,500" not in str(m.seen) and [e["ok"] for e in r["events"] if e["kind"] == "tool"] == [True, True, False, True]


def test_tool_mistakes_are_explained_to_the_model(tutoring, store):
    m = ScriptedModel(("look_up", {"table": "timetable", "key": "Maths"}), ("look_up", {"table": "timetable", "key": "mathematics"}),
                      "Mathematics is on Sunday and Tuesday at 17:00.")
    r = answer(tutoring, store, m, "P-101", "When is maths?")
    assert r["status"] == "waiting" and "Use one of" in m.seen[1][-1]["content"]


@pytest.mark.parametrize("bad", [("delete_customer", {}), ("search_documents", None), ("search_documents", {"wrong": 1})])
def test_bad_tool_calls_do_not_crash(tutoring, store, bad):
    r = answer(tutoring, store, ScriptedModel(bad, ("ask_a_person", {"reason": "Not sure"})), "P-101", "Hello there")
    assert r["status"] == "person" and r["reason"] == "Not sure"


def test_an_endless_loop_stops(tutoring, store):
    r = answer(tutoring, store, ScriptedModel(("search_documents", {"query": "x"})), "P-101", "Hello there")
    assert r["status"] == "person" and "too many steps" in r["reason"]


def test_a_broken_model_does_not_lose_the_question(tutoring, store):
    r = answer(tutoring, store, ScriptedModel(RuntimeError("down")), "P-101", "Hello there")
    assert r["status"] == "person" and r["question"] == "Hello there"


def test_numbers_match_however_they_are_written():
    assert numbers("QAR 1,350.00") == numbers("1350") and check("QAR 1,350", "", ["costs 1350"]) is None


def test_search_finds_the_right_document(tutoring, store):
    q = "paid by card bank transfer or cash"
    assert "How to pay" in store.search("tutoring", q, ScriptedModel("").embed([q])[0])[0]["body"]


def test_desks_do_not_see_each_others_documents(tutoring, brokerage, store):
    q = "commission per trade"
    assert all("ommission" not in r["body"] for r in store.search("tutoring", q, ScriptedModel("").embed([q])[0]))


def test_public_models_are_refused():
    with pytest.raises(PublicModelError):
        require_private("https://8.8.8.8/v1")
    require_private("http://127.0.0.1:11434/v1")
    require_private("http://10.1.2.3:8000/v1")


def test_a_public_search_model_is_refused_too():
    with pytest.raises(PublicModelError):
        LocalModel(Settings(llm_url="http://127.0.0.1:8000/v1", embed_url="https://8.8.8.8/v1"))


def test_desk_names_cannot_leave_the_folder():
    with pytest.raises(KeyError):
        load_desk("desks", "../desks/tutoring")


def test_every_case_is_well_formed():
    for name in desk_names("desks"):
        d = load_desk("desks", name)
        assert len(d.cases) >= 10 and all(c["customer"] in d.customers and c["expect"] in ("draft", "person") for c in d.cases)


def test_grading():
    case = {"expect": "draft", "must_include": ["1350"], "must_not_include": ["200"]}
    assert grade(case, {"status": "waiting", "draft": "QAR 1,350", "reason": None}) is None
    assert "missing" in grade(case, {"status": "waiting", "draft": "No idea", "reason": None})
    assert "person" in grade({"expect": "person"}, {"status": "waiting", "draft": "x", "reason": None})
