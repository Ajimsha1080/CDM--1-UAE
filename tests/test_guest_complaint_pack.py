"""The hotel guest complaint workflow prepared for a trial (trial/guest_complaint): what its rules propose."""

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.workflows import build_workflow_router
from cdm.learning.human_decisions import HumanDecisionStore
from cdm.workflows.pack_store import PackStore
from cdm.workflows.packs import extract_facts

PACK = json.loads((Path(__file__).parent.parent / "trial" / "guest_complaint" / "guest_complaint.json").read_text(encoding="utf-8"))
FULL = {"amount_paid": 450, "problem_confirmed": True, "complaints_last_year": 0}
CALM = {"problem_reported": "yes", "wants_money_back": "no", "told_staff_not_fixed": "no", "safety_or_health_risk": "no",
        "staff_misconduct": "no", "legal_or_media_threat": "no"}
ROOM = "الغرفة ما كانت نظيفة والمكيف صوته عالي"


@pytest.fixture
def complain(tmp_path):
    db = str(tmp_path / "h.db")
    app = FastAPI()
    who = {"tenant_id": "a", "role": "approver", "key_id": "k1"}
    app.include_router(build_workflow_router(lambda: who, HumanDecisionStore(db), PackStore(db), lambda t: None))
    client = TestClient(app)
    assert client.put("/v1/workflows/guest_complaint", json=PACK).status_code == 200

    def send(text=ROOM, records=None, **facts):
        r = client.post("/v1/workflows/guest_complaint/cases",
                        json={"text": text, "records": {**FULL, **(records or {})}, "facts": {**CALM, **facts}})
        assert r.status_code in (200, 201), r.text
        return r.json()

    send.client = client
    return send


@pytest.mark.parametrize("records, facts, action", [
    ({}, {}, "apologise"),
    ({}, {"told_staff_not_fixed": "yes"}, "discount"),
    ({}, {"wants_money_back": "yes"}, "send_to_manager"),
    ({}, {"safety_or_health_risk": "yes"}, "send_to_manager"),
    ({}, {"staff_misconduct": "yes"}, "send_to_manager"),
    ({}, {"legal_or_media_threat": "yes"}, "send_to_manager"),
    ({"amount_paid": 2001}, {"told_staff_not_fixed": "yes"}, "send_to_manager"),
    ({"amount_paid": 2000}, {"told_staff_not_fixed": "yes"}, "discount"),
    ({"complaints_last_year": 4}, {}, "send_to_manager"),
    ({"problem_confirmed": False}, {"told_staff_not_fixed": "yes"}, "human_review"),
    ({"problem_confirmed": None}, {}, "request_info"),
    ({"amount_paid": None}, {}, "request_info"),
    ({}, {"problem_reported": "unknown"}, "request_info"),
    ({}, {"problem_reported": "no"}, "human_review"),
    ({"problem_confirmed": None}, {"safety_or_health_risk": "yes"}, "send_to_manager"),  # danger does not wait for records
])
def test_what_the_rules_propose(complain, records, facts, action):
    case = complain(records=records, **facts)
    assert case["proposed_action"] == action and case["status"] == "pending"


@pytest.mark.parametrize("text", [
    "كان في دخان في الممر وما حد رد علينا",          # Emirati: smoke
    "انسرقت شنطتي من الغرفة",                        # stolen
    "أُصيب ابني بتسمم غذائي بعد العشاء في المطعم",      # formal: food poisoning
    "سرق أحدهم هاتفي من الغرفة",                      # stolen, another form
    "ولدي انجرح في المسبح",                          # hurt
    "بتصل بالشرطة إذا ما حليتوا الموضوع",              # police
    "سأتقدم بشكوى إلى حماية المستهلك",                 # consumer protection
    "There were bed bugs in our room",
    "My son was injured at the pool",
])
def test_danger_words_reach_a_manager_even_when_the_facts_missed_them(complain, text):
    assert complain(text)["proposed_action"] == "send_to_manager"


@pytest.mark.parametrize("text", [ROOM, "التكييف في الغرفة لا يعمل والاستقبال تأخر في الرد", "The room was noisy and the towels were old",
                                  "ريحة دخان السجائر في الغرفة وايد قوية"])  # cigarettes, not a fire
def test_everyday_complaints_are_not_sent_to_a_manager(complain, text):
    assert complain(text)["proposed_action"] == "apologise"


def test_no_rule_proposes_a_refund_but_a_person_can_choose_it(complain):
    """Every refund is a manager's own choice; the choice is kept as a decided case."""
    assert all(rule["action"] != "refund" for rule in PACK["rules"])
    case = complain(wants_money_back="yes")
    r = complain.client.post(f"/v1/workflows/guest_complaint/cases/{case['case_id']}/decision",
                             json={"action": "refund", "operator_id": "manager"})
    assert r.status_code == 200
    decided = complain.client.get(f"/v1/workflows/guest_complaint/cases/{case['case_id']}").json()
    assert decided["status"] == "decided"


def test_without_an_llm_and_without_facts_it_asks_for_information(complain):
    assert complain(**{k: "unknown" for k in CALM})["proposed_action"] == "request_info"


# --- Quotes the LLM copied with a correction ---------------------------------------------------------------------

TYPO = "حجزت غرفه مواجه للبحر لكني تفاجأت بأانها صغيره"  # as a real guest wrote it


class ScriptedLLM:
    """Gives its answers in turn and keeps what it was asked."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def _ask(self, system, user, schema, tenant_id):
        self.asked.append((system, set(schema.model_fields)))
        return self.answers.pop(0)


def _says(answer, evidence):
    return {"problem_reported": {"answer": answer, "evidence": evidence}}


def _read(llm):
    return extract_facts(llm, TYPO, PACK["questions"], "t")["problem_reported"]


def test_a_misquoted_answer_is_asked_once_more_and_kept_with_the_real_words():
    llm = ScriptedLLM(_says("yes", "لكنني تفاجأت بأنها صغيرة"), _says("yes", "لكني تفاجأت"))
    fact = _read(llm)
    assert (fact.answer.value, fact.evidence, fact.source) == ("yes", "لكني تفاجأت", "llm")
    assert llm.asked[1][1] == {"problem_reported"}  # only the misquoted question


@pytest.mark.parametrize("second", [
    _says("yes", "الغرفة ضيقة جداً"),  # still not the guest's words
    _says("no", "مواجه للبحر"),        # a real quote, but the answer changed
    _says("unknown", ""),
    None,                              # the LLM could not be reached
])
def test_a_second_answer_that_does_not_hold_is_not_used_and_not_asked_again(second):
    llm = ScriptedLLM(_says("yes", "لكنني تفاجأت"), second)
    assert _read(llm).answer.value == "unknown" and len(llm.asked) == 2


@pytest.mark.parametrize("first", [_says("yes", "تفاجأت"), _says("unknown", ""), _says("yes", ""), None])
def test_nothing_is_asked_twice_without_a_misquote(first):
    llm = ScriptedLLM(first)
    _read(llm)
    assert len(llm.asked) == 1
