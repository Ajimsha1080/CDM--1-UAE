"""Words no list foresaw: the LLM picks from the documents' own services, and staff correct a miss once."""

import json

import pytest
from fastapi.testclient import TestClient

from cdm.cognitive.engine import CognitiveEngine
from cdm.cognitive.llm_layer import LLMCognition
from cdm.retrieval.question_store import MAX_MISSED, QuestionStore
from cdm.synthesis.document_retriever import DocumentKnowledgeRetriever

GUIDE = {"doc_id": "g", "title": "دليل الكهرباء", "chunks": [
    "طلب تقسيط المبالغ المستحقة\nوصف الخدمة وشروطها", "طلب تقسيط المبالغ المستحقة\nرسوم الخدمة 35 درهم",
    "طلب نقل العداد\nرسوم الخدمة 90 درهم", "إلغاء الاشتراك الدائم\nرسوم الخدمة 70 درهم"]}
QUESTION = "مصروفي ما يكفي الشهر وأبا حل، بكم؟"  # shares no word with the service it needs
SERVICE = "طلب تقسيط المبالغ المستحقة"


class _Picker(LLMCognition):
    """Picks the service named `pick` from the list it is shown; answers with the first passage."""

    def __init__(self, pick=None):
        self.pick, self.sent = pick, []

    def extract_entities(self, text, tenant_id):
        return []

    def advise(self, *a, **kw):
        return None

    def phrase_answer(self, *a, **kw):
        return None

    def _ask(self, system, user, schema, tenant_id):
        fields = json.loads(user)
        self.sent.append(fields)
        if "PASSAGES" in fields:
            first = fields["PASSAGES"][0]["content"]
            fee = next((f for f in ("35", "90", "70") if f"{f} درهم" in first), None)
            return {"answer": f"الرسوم {fee} درهم." if fee else "الوثائق لا تجيب.", "answered": bool(fee)}
        return {"questions": [], "services": [int(n) for n, s in fields.get("GUIDE_SERVICES", {}).items() if s == self.pick] + [999]}


@pytest.fixture
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("CDM_DATA_DIR", str(tmp_path))
    e = CognitiveEngine(db_path=str(tmp_path / "m.db"))
    docs = DocumentKnowledgeRetriever(load_demo_documents=False)
    docs.index_document(GUIDE, tenant_id="t")
    e.answer_synthesizer.doc_retriever = docs
    e.llm_cognition = None
    e.question_store = QuestionStore(str(tmp_path / "q.db"))
    return e


def _ask(engine, text, tenant="t"):
    return engine.process(text=text, tenant_id=tenant, session_id="s").answer


def test_the_llm_picks_a_service_that_shares_no_word_with_the_question(engine):
    engine.llm_cognition = llm = _Picker(SERVICE)
    assert "35" in _ask(engine, QUESTION)
    assert len(llm.sent) == 2  # the pick comes with the rewording, not in a call of its own
    assert engine.question_store.missed("t") == []


def test_nothing_is_forced_when_no_service_fits_and_the_question_is_kept(engine):
    engine.llm_cognition = _Picker(None)
    assert "درهم" not in _ask(engine, QUESTION)
    _ask(engine, QUESTION)
    assert [(m["question"], m["times"]) for m in engine.question_store.missed("t")] == [(QUESTION, 2)]


def _correct(engine, question=QUESTION, service=SERVICE, tenant="t"):
    engine.question_store.correct(tenant, question, "g", service, by="k")
    engine.answer_synthesizer.doc_retriever.correct_questions(tenant, engine.question_store.corrections(tenant))


def test_a_corrected_question_is_answered_without_an_llm_and_leaves_the_missed_list(engine):
    _ask(engine, QUESTION)
    assert len(engine.question_store.missed("t")) == 1
    _correct(engine)
    assert "35" in _ask(engine, QUESTION) and engine.question_store.missed("t") == []


def test_the_llm_sees_corrections_as_examples_and_is_told_the_confirmed_service(engine):
    _correct(engine)
    engine.llm_cognition = llm = _Picker(None)
    assert "35" in _ask(engine, QUESTION)
    assert llm.sent[-1]["SERVICE"] == SERVICE
    llm.sent.clear()
    _ask(engine, "ما عندي فلوس هالشهر وأبا مساعدة، بكم؟")
    assert llm.sent[0]["STAFF_EXAMPLES"] == [{"question": QUESTION, "service": SERVICE}]


def test_a_question_that_differs_in_one_word_is_not_taken_for_the_corrected_one(engine):
    docs = engine.answer_synthesizer.doc_retriever
    _correct(engine, "أبا أنقل العداد من البيت، بكم؟", "طلب نقل العداد")
    assert docs.corrected_service("بكم أنقل العداد من البيت؟", "t")["service"] == "طلب نقل العداد"
    assert docs.corrected_service("أبا أكنسل العداد من البيت، بكم؟", "t") is None


def test_corrections_and_missed_questions_stay_with_their_tenant(engine):
    _correct(engine)
    docs = engine.answer_synthesizer.doc_retriever
    docs.index_document(GUIDE, tenant_id="other")
    assert docs.corrected_service(QUESTION, "other") is None and docs.corrected_service(QUESTION, None) is None
    assert engine.question_store.corrections("other") == [] and docs.service_names("nobody") == []


def test_emails_and_long_numbers_are_not_kept_and_the_list_is_bounded(tmp_path, monkeypatch):
    store = QuestionStore(str(tmp_path / "q.db"))
    store.record_missed("t", "رقمي 050 123 4567 وايميلي a.b@c.ae ورسوم 500")
    assert store.missed("t")[0]["question"] == "رقمي *** وايميلي *** ورسوم 500"
    monkeypatch.setattr("cdm.retrieval.question_store.MAX_MISSED", 3)
    for i in range(6):
        store.record_missed("t", f"سؤال {i}")
    assert len(store.missed("t")) == 3 < MAX_MISSED


def test_staff_correct_a_missed_question_through_the_api_and_it_survives_a_restart():
    import api.main as main_module

    question = "مصروفي ما يكفي هالشهر وأبا حل ثاني، بكم؟"
    guide = "\n".join(f"اسم الخدمة {name}\nوصف الخدمة خدمة تقدمها الشركة للمتعاملين\nرسوم الحصول على الخدمة {fee} درهم"
                      for name, fee in (("تقسيط المبالغ المستحقة", 35), ("نقل العداد", 90), ("فحص العداد", 70)))
    with TestClient(main_module.app) as client:
        headers = {"Authorization": "Bearer " + main_module.KEY_MANAGER.generate_key("test_corrections_tenant")[0]}
        doc = client.post("/v1/documents/upload", headers=headers, files={"file": ("g.txt", guide.encode())}, data={"title": "دليل"}).json()
        try:
            listed = client.get("/v1/documents/services", headers=headers).json()
            service = next(s for s in listed if s["name"] == "تقسيط المبالغ المستحقة" and s["doc_id"] == doc["doc_id"])
            body = {"question": question, "doc_id": service["doc_id"], "service": service["service"]}
            url = "/v1/documents/questions/corrections"
            assert client.post(url, headers=headers, json={**body, "service": "خدمة غير موجودة"}).status_code == 404
            assert client.post(url, headers=headers, json=body).status_code == 200
            assert client.post(url, json=body).status_code in (401, 403)
            assert next(c for c in client.get(url, headers=headers).json() if c["question"] == question)["works"]
            with TestClient(main_module.app) as restarted:
                hits = restarted.post("/v1/documents/search", headers=headers, json={"query": question}).json()
                assert "تقسيط" in hits[0]["content"]
        finally:
            assert client.delete("/v1/documents/questions", headers=headers, params={"question": question}).status_code == 200
            client.delete(f"/v1/documents/{doc['doc_id']}", headers=headers)
