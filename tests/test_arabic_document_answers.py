"""What a person sees when they ask the cognitive engine an Arabic question about uploaded documents.

Found on real UAE government guides: the search found the passage, but only a question ending in the Latin '?' was
answered from it. With the Arabic '؟' the reply was "The recommended action is 'auto_resolve'"."""

import io
import json
import zipfile

import pytest

from cdm.cognitive.engine import CognitiveEngine
from cdm.cognitive.llm_layer import LLMCognition
from cdm.language import is_question
from cdm.llm.local_provider import MockLLMProvider
from cdm.retrieval.document_extractor import DocumentExtractor
from cdm.synthesis.document_retriever import DocumentKnowledgeRetriever

GUIDE = {"doc_id": "g1", "title": "دليل خدمات البلدية", "chunks": [
    "طلب استشارة قانونية. الإجراءات: تقديم الطلب ودفع الرسوم. رسوم الخدمة 1005 درهم. متوسط زمن الإنجاز 3 أيام.",
    "خدمة فحص العسل والمحليات. متوسط زمن إنجاز الخدمة 10 أيام عمل. رسوم الخدمة 200 درهم.",
    "خطوات تسجيل مركبة غذائية: تعبئة النموذج ثم فحص المركبة ثم استلام التصريح. رسوم الخدمة 50 درهم.",
]}
NOT_FOUND = "لم أجد في المستندات المتاحة معلومات تجيب عن هذا السؤال."


@pytest.fixture
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("CDM_DATA_DIR", str(tmp_path))
    e = CognitiveEngine(db_path=str(tmp_path / "m.db"))
    docs = DocumentKnowledgeRetriever(load_demo_documents=False)
    docs.index_document(GUIDE, tenant_id="t")
    e.answer_synthesizer.doc_retriever = docs
    e.llm_cognition = None
    return e


def _ask(engine, text, **kw):
    return engine.process(text=text, tenant_id="t", session_id=text[:20], **kw).answer


@pytest.mark.parametrize("question, value", [
    ("كم رسوم طلب استشارة قانونية؟", "1005"),  # formal
    ("أبا استشارة قانونية، بكم؟", "1005"),  # Emirati
    ("كم يستغرق فحص العسل؟", "10 أيام"),
    ("كم رسوم طلب استشارة قانونية", "1005"),  # no mark, as people type
    ("أبا استشارة قانونية، بكم", "1005"),
    ("ما هي خطوات تسجيل مركبة غذائية؟", "فحص المركبة"),  # "steps" asks about the guide, not for a plan of actions
])
def test_an_arabic_question_is_answered_from_the_documents(engine, question, value):
    answer = _ask(engine, question)
    assert value in answer and "auto_resolve" not in answer


@pytest.mark.parametrize("question", ["كم سعر تذكرة الطائرة إلى لندن؟", "وين أقرب صيدلية؟", "متى موعد عيد الأضحى"])
def test_a_question_nothing_answers_is_told_so_not_given_an_action(engine, question):
    assert _ask(engine, question) == NOT_FOUND


def test_an_english_question_nothing_answers_is_told_so(engine):
    answer = _ask(engine, "How much is a plane ticket to London?")
    assert "auto_resolve" not in answer and answer.startswith("No stored")


def test_a_case_with_actions_to_choose_from_still_gets_a_recommendation(engine):
    answer = _ask(engine, "العميل يطلب المساعدة، كم ننتظر؟", candidates=["call_back", "send_email"])
    assert "call_back" in answer or "send_email" in answer


def test_a_statement_is_not_a_question(engine):
    assert not is_question("أبا أرجع التلفون لأنه خربان")
    assert is_question("شو الحل") and is_question("كم الرسوم؟") and is_question("Is it open?")
    assert not is_question("Please close the case")


# --- The LLM's wording of a document answer --------------------------------------------------------------------------

class _Canned(MockLLMProvider):
    def __init__(self, answer):
        super().__init__(response_canned=json.dumps({"answer": answer}))


PASSAGES = [{"title": "دليل خدمات البلدية", "content": "طلب استشارة قانونية. رسوم الخدمة 1005 درهم."}]


@pytest.mark.parametrize("answer, ok", [
    ("رسوم طلب استشارة قانونية هي 1005 درهم وفقاً لدليل خدمات البلدية.", True),
    ("رسوم الخدمة ١٠٠٥ درهم.", True),
    ("رسوم الخدمة 900 درهم.", False),  # a number no passage has
    ("رسوم الخدمة 1005 درهم بس.", False),  # Emirati "only": replies are formal
    ("تمت الموافقة على طلبك، والرسوم 1005 درهم.", False),  # claims an approval
    ("", False),
])
def test_a_document_answer_keeps_to_the_documents(answer, ok):
    out = LLMCognition(_Canned(answer)).answer_from_documents("بكم الاستشارة؟", PASSAGES, "t")
    assert (out == (answer, True)) if ok else out is None


def test_the_engine_words_document_answers_with_the_llm_and_keeps_the_passage_if_it_fails(engine):
    engine.llm_cognition = LLMCognition(_Canned("رسوم طلب استشارة قانونية هي 1005 درهم."))
    assert _ask(engine, "كم رسوم طلب استشارة قانونية؟") == "رسوم طلب استشارة قانونية هي 1005 درهم."
    engine.llm_cognition = LLMCognition(_Canned("الرسوم 7777 درهم."))
    assert "1005" in _ask(engine, "كم رسوم طلب استشارة قانونية؟ ")


class _Guided(LLMCognition):
    """Answers only when a passage holds the value, as a careful LLM does; puts one Emirati question in formal Arabic."""

    def __init__(self, value, formal=None):
        self.value, self.formal, self.searched = value, formal, 0

    def extract_entities(self, text, tenant_id):
        return []

    def advise(self, *a, **kw):
        return None

    def _ask(self, system, user, schema, tenant_id):
        fields = json.loads(user)
        if "PASSAGES" in fields:
            held = any(self.value in p["content"] for p in fields["PASSAGES"])
            return {"answer": f"الرسوم {self.value} درهم." if held else "الوثائق لا تجيب.", "answered": held}
        self.searched += 1
        return {"questions": ["سؤال لا يطابق شيئا", self.formal]} if self.formal else None


def test_the_fee_in_the_next_piece_of_the_same_service_is_read(engine):
    name = "تأجير معدات ثقيلة"
    engine.answer_synthesizer.doc_retriever.index_document({"doc_id": "g2", "title": "دليل", "chunks": [
        "خدمة أخرى\nرسوم الخدمة 900", f"{name}\nإيجار معدات ثقيلة مثل الرافعة، ودفع الرسوم", f"{name}\n255 لكل ساعة",
        "تصريح مظلة\nمجاني"]}, tenant_id="t")
    found = engine.answer_synthesizer.doc_retriever.retrieve("كم رسوم تأجير معدات ثقيلة رافعة؟", top_k=1, tenant_id="t")
    joined = engine.answer_synthesizer.doc_retriever.with_neighbours([p.model_dump() for p in found], "t")[0]["content"]
    assert "255" in joined and "900" not in joined and "مجاني" not in joined  # never another service's


def test_an_emirati_question_the_search_misses_is_searched_again_in_formal_arabic(engine):
    engine.llm_cognition = llm = _Guided("50", formal="كم رسوم تسجيل مركبة غذائية؟")
    result = engine.process(text="عندي فود ترك، بكم؟", tenant_id="t", session_id="s")
    assert result.answer == "الرسوم 50 درهم." and llm.searched == 1
    assert "مركبة غذائية" in result.retrieved_passages[0]["content"]


def test_the_second_search_is_made_once_and_only_when_needed(engine):
    engine.llm_cognition = llm = _Guided("1005")
    assert "1005" in _ask(engine, "كم رسوم طلب استشارة قانونية؟") and llm.searched == 0
    engine.llm_cognition = llm = _Guided("77", formal="كم سعر الذهب؟")
    assert _ask(engine, "بكم الذهب؟") == NOT_FOUND and llm.searched == 1


def test_a_similar_service_does_not_answer_an_emirati_question(engine):
    """Found on the Fujairah guide: 'selling in front of the restaurant' was given the fee of another Ramadan permit."""
    docs = engine.answer_synthesizer.doc_retriever
    docs.index_document({"doc_id": "g3", "title": "دليل", "chunks": [
        "تصريح بيع في رمضان نهارا. رسوم الخدمة 1000 درهم.", "تصريح عرض الوجبات أمام المنشآت الغذائية. رسوم الخدمة 100 درهم."]},
        tenant_id="t")
    question = "أبا أبيع جدام المطعم في رمضان، بكم التصريح؟"
    assert not any("100 درهم" in p.content for p in docs.retrieve(question, tenant_id="t"))
    engine.llm_cognition = llm = _Guided("100 درهم", formal="كم رسوم تصريح عرض الوجبات أمام المنشآت الغذائية؟")
    seen = []
    llm.answer_from_documents = lambda q, ps, t: seen.append([p["content"] for p in ps]) or ("الرسوم 100 درهم.", True)
    assert _ask(engine, question) == "الرسوم 100 درهم."
    assert len(seen) == 1 and "أمام المنشآت" in seen[0][0]  # the right service is there before anything is answered


CERTIFICATES = {"doc_id": "g4", "title": "دليل", "chunks": [
    "شهادات صحية: الشهادة الصحية للمنشآت الغذائية\nتقديم الطلب ودفع الرسوم", "شهادات صحية: الشهادة الصحية للمنشآت الغذائية\n500 درهم",
    "شهادات صحية: شهادة توريد\nللمواد الغذائية", "شهادات صحية: شهادة توريد\n50 درهم", "خدمات أخرى: مظلة\n77 درهم"]}


def test_the_services_listed_beside_the_one_found_are_read_too(engine):
    """Found on the Fujairah guide: asked about supplying food, it gave the certificate fee of a food business."""
    docs = engine.answer_synthesizer.doc_retriever
    docs.index_document(CERTIFICATES, tenant_id="t")
    seen = []
    engine.llm_cognition = llm = _Guided("500", formal="كم رسوم الشهادة الصحية للمنشآت الغذائية؟")
    llm.answer_from_documents = lambda q, ps, t: seen.append(" ".join(p["content"] for p in ps)) or ("500 أو 50 درهم؟", True)
    result = engine.process(text="كم رسوم الشهادة الصحية للمنشآت الغذائية؟", tenant_id="t", session_id="s")
    assert "500 درهم" in seen[0] and "50 درهم" in seen[0].replace("500 درهم", "") and "77" not in seen[0]
    assert any("شهادة توريد" in p["content"] for p in result.retrieved_passages)  # both fees can be checked


@pytest.mark.parametrize("question, reply, added", [
    ("أبا أورد أكل، بكم الشهادة الصحية؟", "رسوم الشهادة الصحية للمنشآت الغذائية 500 درهم.", True),
    ("كم رسوم الشهادة الصحية للمنشآت الغذائية؟", "رسوم الشهادة الصحية للمنشآت الغذائية 500 درهم.", False),  # named it
    ("أبا أورد أكل، بكم الشهادة الصحية؟", "الشهادة الصحية للمنشآت الغذائية 500 درهم، وشهادة توريد 50 درهم. أيهما تحتاج؟", False)])
def test_an_answer_for_one_of_several_services_names_the_others(engine, question, reply, added):
    """The LLM does not always ask which service is meant; the names of the others do not depend on it."""
    engine.answer_synthesizer.doc_retriever.index_document(CERTIFICATES, tenant_id="t")
    engine.llm_cognition = llm = _Guided("500", formal="كم رسوم الشهادة الصحية للمنشآت الغذائية؟")
    llm.answer_from_documents = lambda q, ps, t: (reply, True)
    llm.service_values = lambda q, services, t: {}  # no list comes back
    answer = _ask(engine, question)
    assert answer.startswith(reply) and ("خدمات مشابهة" in answer and "شهادة توريد" in answer) is added


def test_every_fee_is_shown_when_the_question_does_not_say_which_service(engine):
    engine.answer_synthesizer.doc_retriever.index_document(CERTIFICATES, tenant_id="t")
    engine.llm_cognition = llm = _Guided("500", formal="كم رسوم الشهادة الصحية للمنشآت الغذائية؟")
    llm.answer_from_documents = lambda q, ps, t: ("رسوم الشهادة الصحية للمنشآت الغذائية 500 درهم.", True)

    def ask(system, user, schema, tenant_id):
        fields = json.loads(user)
        if "SERVICES" not in fields:
            return {"questions": ["كم رسوم الشهادة الصحية للمنشآت الغذائية؟"]}
        assert "\\u0" not in user and "77" not in user  # Arabic as letters; this group's services only
        return {"services": [{"number": s["number"], "value": "50 درهم" if "توريد" in s["service"] else "500 درهم"}
                             for s in fields["SERVICES"]]}

    llm._ask = ask
    answer = _ask(engine, "أبا أورد أكل، بكم الشهادة الصحية؟")
    assert "الشهادة الصحية للمنشآت الغذائية: 500 درهم" in answer and "شهادة توريد: 50 درهم" in answer
    assert answer.endswith("أي خدمة تحتاج؟")


def test_a_service_never_gets_another_services_fee():
    llm = LLMCognition.__new__(LLMCognition)
    llm._ask = lambda *a: {"services": [{"number": 1, "value": "500 درهم"}, {"number": 2, "value": "500 درهم"},
                                        {"number": 9, "value": "50 درهم"}, {"number": 2, "value": ""}]}
    assert llm.service_values("بكم؟", {"أ": "رسوم 500 درهم", "ب": "رسوم 50 درهم"}, "t") == {"أ": "500 درهم"}


def test_another_tenants_services_are_never_added(engine):
    docs = engine.answer_synthesizer.doc_retriever
    docs.index_document(CERTIFICATES, tenant_id="other")
    found = docs.retrieve("كم رسوم الشهادة الصحية للمنشآت الغذائية؟", tenant_id="other")
    assert docs.sister_services(found[:1], "other") and docs.sister_services(found[:1], "t") == []


def test_a_very_long_group_is_not_listed(engine):
    docs = engine.answer_synthesizer.doc_retriever
    docs.index_document({"doc_id": "g5", "title": "دليل", "chunks": [f"فحص عينات: عينة {i}\n{i} درهم" for i in range(20)]}, tenant_id="t")
    assert docs.sister_services([p for p in docs.passages if p.doc_id == "g5"][:1], "t") == []


@pytest.mark.parametrize("env, warned", [
    ({"CDM_LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "k"}, True), ({"GROQ_API_KEY": "k"}, True),
    ({"CDM_LLM_PROVIDER": "none", "ANTHROPIC_API_KEY": "k"}, False), ({}, False)])
def test_a_key_without_the_reading_switch_is_warned_about(monkeypatch, caplog, env, warned):
    for name in ("CDM_LLM_PROVIDER", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "CDM_LLM_COGNITION"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with caplog.at_level("WARNING"):
        assert LLMCognition.from_env() is None
    assert ("CDM_LLM_COGNITION=1" in caplog.text) is warned


def test_readiness_shows_whether_the_llm_answers(monkeypatch):
    """Found when the AI account ran out of credit: every call failed and nothing but the log said so."""
    import api.main as main_module

    class Provider:
        error = RuntimeError("Your credit balance is too low")

        def complete(self, **kw):
            if self.error:
                raise self.error
            return type("Reply", (), {"parsed_json": {"questions": []}})()

    provider = Provider()
    llm = LLMCognition(provider)
    monkeypatch.setattr(main_module, "runtime_model", object())
    monkeypatch.setattr(main_module, "runtime_cognitive_engine", type("Engine", (), {"llm_cognition": llm})())
    assert main_module.readiness_check()["llm_reading"] == "on"
    assert llm.formal_questions("بكم؟", "t") == [] and main_module.readiness_check()["llm_reading"] == "failing"
    provider.error = None
    llm.formal_questions("بكم؟", "t")
    assert main_module.readiness_check()["llm_reading"] == "on"
    main_module.runtime_cognitive_engine.llm_cognition = None
    assert main_module.readiness_check()["llm_reading"] == "off"


def test_docker_compose_passes_the_llm_settings():
    with open("docker-compose.yml", encoding="utf-8") as f:
        text = f.read()
    for name in ("ANTHROPIC_API_KEY", "CDM_LLM_COGNITION", "CDM_LLM_PROVIDER", "CDM_MAX_UPLOAD_MB"):
        assert f"- {name}=${{{name}:-" in text
    assert "CDM_LLM_MODEL=${CDM_LLM_MODEL:-}" in text  # one provider's model name is not another's default


# --- Upload size -----------------------------------------------------------------------------------------------------

def test_documents_may_be_larger_than_other_requests():
    from fastapi.testclient import TestClient

    import api.main as main

    client = TestClient(main.app)
    size = str(5 * 1048576)
    assert client.post("/v1/decisions", headers={"content-length": size}, json={}).status_code == 413
    assert client.post(main.UPLOAD_PATH, headers={"content-length": size}, json={}).status_code != 413
    over = client.post(main.UPLOAD_PATH, headers={"content-length": str(main.MAX_UPLOAD_BYTES * 2)}, json={})
    assert over.status_code == 413 and f"{main.MAX_UPLOAD_MB} MB" in over.json()["detail"]


@pytest.mark.parametrize("value", ["0", "51", "ten"])
def test_the_upload_limit_is_bounded(monkeypatch, value):
    import api.main as main

    monkeypatch.setenv("CDM_MAX_UPLOAD_MB", value)
    with pytest.raises(RuntimeError, match="CDM_MAX_UPLOAD_MB"):
        main._upload_limit_mb()


def test_a_docx_that_unpacks_to_too_much_is_refused(monkeypatch):
    monkeypatch.setattr("cdm.retrieval.document_extractor._MAX_UNPACKED_BYTES", 1000)
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", "a" * 5000)
    with pytest.raises(ValueError, match="too large once unpacked"):
        DocumentExtractor.extract_from_bytes(packed.getvalue(), "x.docx")
