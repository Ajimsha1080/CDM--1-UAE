"""The Arabic water and electricity workflow in docs/packs: it loads, and its rules propose what its reasons say."""

import os

import pytest

from cdm.workflows.packs import assess_case, load_pack

PACK = load_pack(os.path.join(os.path.dirname(__file__), "..", "docs", "packs", "uae_utility_service_request.json"))
NONE = {"safety_risk": "no", "meter_fault": "no", "bill_dispute": "no", "new_connection": "no", "documents_attached": "no"}


def _propose(records=None, **facts):
    return assess_case(PACK, "رسالة من متعامل", records or {}, {}, "t", caller_facts={**NONE, **facts})


def test_the_pack_is_in_formal_arabic_and_reviews_in_arabic():
    assert PACK.review_language == "ar"
    assert all(any("\u0600" <= ch <= "\u06ff" for ch in q) for q in PACK.questions.values())
    assert PACK.actions == ["send_inspection", "review_bill", "process_connection"]


@pytest.mark.parametrize("facts, records, action", [
    ({"safety_risk": "yes", "meter_fault": "yes"}, {}, "human_review"),
    ({"meter_fault": "yes"}, {"open_requests": 5}, "human_review"),
    ({"meter_fault": "yes"}, {}, "send_inspection"),
    ({"bill_dispute": "yes"}, {"disputed_amount": 120.0}, "review_bill"),
    ({"bill_dispute": "yes"}, {"disputed_amount": 900.0}, "human_review"),
    ({"new_connection": "yes"}, {}, "request_info"),
    ({"new_connection": "yes", "documents_attached": "yes"}, {"account_active": False}, "human_review"),
    ({"new_connection": "yes", "documents_attached": "yes"}, {"account_active": True}, "process_connection"),
    ({}, {}, "human_review"),
])
def test_each_rule_proposes_its_action(facts, records, action):
    assert _propose(records, **facts).action == action


def test_reasons_are_arabic_with_the_numbers_filled_in():
    reason = _propose({"disputed_amount": 900.0}, bill_dispute="yes").reasons[0]
    assert "900" in reason and "500" in reason and "درهم" in reason
