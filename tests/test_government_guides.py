"""Finding the answer in long service guides, as found on real UAE government guides in Arabic.

Asked what one service costs, the first passage found was another service's fee: a service's name stood in one passage
and its fee in another. See scripts/uae_government_docs_check.py.
"""

import pytest

from cdm.retrieval.document_extractor import DocumentExtractor, _repair_stretched_letters
from cdm.synthesis.document_retriever import DocumentKnowledgeRetriever, DocumentPassage, _official_forms

FILLER = "\n".join(f"- تعبئة نموذج الطلب وإرفاق كافة المستندات رقم {i} ومراجعة الطلب من قبل الفريق المختص" for i in range(9))


def _service(name, fee):
    return f"اسم الخدمة {name}\nوصف الخدمة خدمة تقدمها الهيئة\n{FILLER}\nرسوم الحصول على الخدمة {fee} درهم"


def _search(text):
    r = DocumentKnowledgeRetriever(load_demo_documents=False)
    r.index_document({"doc_id": "G", "title": "دليل الخدمات",
                      "chunks": [c.content for c in DocumentExtractor.chunk_text(text)]}, tenant_id="t")
    return lambda q: r.retrieve(q, tenant_id="t")


GUIDE = "\n".join([_service("تسجيل منافذ بيع شرائح الهاتف", "2,500"), _service("التظلم على قرار الهيئة", "2,000"),
                   _service("ترخيص مزودي خدمات الثقة", "9,000")])


def test_each_passage_names_its_service_and_holds_one_service_only():
    chunks = [c.content for c in DocumentExtractor.chunk_text(GUIDE)]
    fee = [c for c in chunks if "2,000" in c]
    assert fee and all("التظلم على قرار الهيئة" in c and "2,500" not in c and "9,000" not in c for c in fee)


def test_a_fee_question_finds_that_service_in_formal_arabic_and_in_emirati():
    ask = _search(GUIDE)
    for question in ("ما رسوم التظلم على قرار الهيئة؟", "أبا أتظلم على قرار الهيئة، بكم؟"):
        assert "2,000" in ask(question)[0].content, question
    assert "2,500" in ask("كم رسوم تسجيل محل يبيع شرايح تلفونات؟")[0].content


@pytest.mark.parametrize("question, service", [
    ("عندي شركة وأبا أعتمد العقود، بكم؟", "اعتماد عقود الشركات"),  # 'وأبا' is 'أبا'; a verb finds its noun
    ("أبا أورد أكل، كم الرسوم؟", "توريد مواد غذائية"),
    ("أبا أكنسل رخصتي التجارية، بكم؟", "إلغاء رخصة اقتصادية"),  # a possessive, and the official word
    ("أبا أستخرج بطاقة يديدة، بكم؟", "إصدار بطاقة جديدة")])
def test_an_everyday_question_finds_the_service_under_its_official_name(question, service):
    others = ["تفتيش المباني", "تأجير المعدات الثقيلة"]
    ask = _search("\n".join(_service(name, fee) for name, fee in zip([*others, service], ("700", "800", "900"))))
    found = ask(question)
    assert found and service in found[0].content and "900" in found[0].content


def test_verb_rules_do_not_read_a_formal_noun_as_a_verb():
    """'إجازة' (a holiday) was read as a verb and matched 'جاز'."""
    assert _official_forms("اجاز", verbs=False) == [] and "جاز" in _official_forms("اجاز", verbs=True)


def test_a_similar_service_is_noticed_when_the_question_names_the_other_in_everyday_words():
    docs = [DocumentPassage(passage_id=str(i), doc_id="G", title="دليل", source_repository="", content=f"شهادات صحية: {name}\n{fee} درهم")
            for i, (name, fee) in enumerate([("شهادة المنشآت التجارية", 500), ("شهادة توريد مواد غذائية", 50)])]
    said = "رسوم شهادة المنشآت التجارية 500 درهم."
    others, _ = DocumentKnowledgeRetriever.unmentioned_services("أبا أورد أكل، بكم الشهادة؟", said, docs)
    assert others == ["شهادة توريد مواد غذائية"]
    assert DocumentKnowledgeRetriever.unmentioned_services("كم رسوم شهادة المنشآت التجارية؟", said, docs)[0] == []


def test_a_table_of_contents_is_not_indexed():
    contents = "\n".join(f"خدمة رقم {i} {'.' * 40} {i + 10}" for i in range(6))
    chunks = [c.content for c in DocumentExtractor.chunk_text(f"{contents}\nالمقدمة\nهذا الدليل يشرح الخدمات.")]
    assert chunks and not any("....." in c for c in chunks) and any("يشرح الخدمات" in c for c in chunks)


def test_pages_without_name_lines_are_named_by_their_own_title():
    pages = [f"الخدمات الأخرى\n{i}\nدليل الخدمات\n{title}\nوصف الخدمة\n{FILLER}\nرسوم الخدمة {fee} درهم"
             for i, (title, fee) in enumerate([("القطع الدائم للعداد", 100), ("تغيير اسم المالك", 50), ("نقل خطوط المياه", 300)])]
    fee = [c.content for c in DocumentExtractor.chunk_text("\n\n".join(pages)) if "رسوم الخدمة 50 درهم" in c.content]
    assert fee and all("تغيير اسم المالك" in c for c in fee)


def test_a_code_comment_is_not_a_heading():
    text = "# Install\nRun this:\n```\n# a comment\npip install x\n```\nThen start it."
    assert len(DocumentExtractor.chunk_text(text)) == 1


def test_stretched_letters_are_read_as_the_word():
    assert _repair_stretched_letters("خدمات مؤسسة رسوم: خسسدمسسات رسسسسوم للحصسسسول") == "خدمات مؤسسة رسوم: خدمات رسوم للحصول"
    # A text without such runs is left exactly as it is
    assert _repair_stretched_letters("تأسست المؤسسة") == "تأسست المؤسسة"


class _Encoder:
    """An encoder that calls unrelated texts 0.2 alike, far below ModernBERT's 0.88, and one passage close."""
    use_neural = True

    def embed_with_metadata(self, text):
        if "quokka" in text:
            return [1.0, 0.0, 0.0], "transformer"
        if "marsupial" in text:
            return [0.9, 0.4358899, 0.0], "transformer"
        return [0.2, 0.0, 0.9797959], "transformer"


def test_meaning_search_counts_with_an_encoder_whose_scores_run_low():
    r = DocumentKnowledgeRetriever(embedder=_Encoder(), load_demo_documents=False)
    r._min_similarity = 0.7
    r.index_document({"doc_id": "A", "title": "Zoo", "chunks": ["The marsupial enclosure opens daily."]}, tenant_id="t")
    r.index_document({"doc_id": "B", "title": "Tax", "chunks": ["Invoices are archived yearly."]}, tenant_id="t")
    assert [p.doc_id for p in r.retrieve("quokka", tenant_id="t")] == ["A"]


def test_the_meaning_floor_follows_the_encoder():
    r = DocumentKnowledgeRetriever(embedder=_Encoder(), load_demo_documents=False)
    r.vector_store._embed_text = lambda t: ([1.0, 0.0] if len(t) % 2 else [0.2, 0.9797959], "transformer_mean_pool")
    assert r._meaning_floor() <= 0.88


def _form(service):
    """A service's form as its PDF gives it: many pieces, all named after the service, one of them with the fee."""
    return [f"{service}\n{body}" for body in (
        "وصف الخدمة تتيح هذه الخدمة للمتعاملين تقديم الطلب", "إجراءات الخدمة تعبئة النموذج ومراجعة الطلب",
        "قنوات تقديم الخدمة الموقع الإلكتروني", "مدة إنجاز الخدمة5 أيام عمل", "رسوم الخدمة300 درهم",
        "المستندات المطلوبة نسخة من الهوية")]


def _index(chunks):
    r = DocumentKnowledgeRetriever(load_demo_documents=False)
    r.index_document({"doc_id": "G", "title": "دليل الخدمات", "chunks": chunks}, tenant_id="t")
    return lambda q: r.retrieve(q, tenant_id="t")


def test_of_a_services_pieces_the_one_with_the_fact_asked_for_comes_first():
    ask = _index(_form("تصريح حفر بئر") + _form("تصريح شطب موقف"))
    for question, fact in (("كم رسوم تصريح حفر بئر؟", "300"), ("أبا تصريح حفر بئر، بكم؟", "300"),
                           ("كم يستغرق تصريح حفر بئر؟", "5 أيام"), ("كم يوم ياخذ تصريح حفر بئر؟", "5 أيام"),
                           ("ما المستندات المطلوبة لتصريح حفر بئر؟", "الهوية")):
        first = ask(question)[0].content
        assert "حفر بئر" in first and fact in first, question


def test_an_arabic_question_on_a_subject_no_document_covers_finds_nothing():
    ask = _index(_form("تصريح حفر بئر") + _form("تصريح شطب موقف"))
    for question in ("كم رسوم تذكرة القطار؟", "متى تبدأ الإجازة الصيفية للمدارس؟", "كم سعر الشقة؟"):
        assert ask(question) == [], question


def test_the_docker_image_turns_the_dialect_reader_on_with_its_text_encoder(monkeypatch):
    from pathlib import Path

    from cdm.learning.general_scorer import dialect_reading_enabled

    assert "\nENV CDM_NETWORK_DIALECT_READING=1\n" in Path("Dockerfile").read_text(encoding="utf-8")
    monkeypatch.setenv("CDM_NETWORK_DIALECT_READING", "0")
    assert not dialect_reading_enabled()


def test_a_wrapped_form_label_does_not_name_the_pages_after_it():
    """In the Fujairah guide a label stood alone on its line; every page after it was named 'sub-' and lost its service."""
    def page(main, sub, fee, wrapped=False):
        named = f"{sub}\nاسم الخدمة الفرعية" if wrapped else f"{sub} اسم الخدمة الفرعية"
        steps = "\n".join(f"• خطوة رقم {i} من إجراءات هذه الخدمة لدى البلدية" for i in range(14))
        return f"FM-01\nبطاقة الخدمة\n{main} اسم الخدمة الرئيسية\n{named}\n{steps}\n{fee} درهم رسوم الخدمة"

    text = "\n\n".join([page("طلب أرض", "طلب أرض سكنية", 10, wrapped=True), page("البطاقات الصحية", "بطاقة صحية جديدة", 50),
                        page("البطاقات الصحية", "تجديد البطاقة الصحية", 30), page("طلب حفرة تجريبية", "طلب حفرة تجريبية", 1000)])
    fees = {}
    for c in DocumentExtractor.chunk_text(text):
        for fee in ("10", "50", "30", "1000"):
            if f"\n{fee} درهم" in c.content:
                fees[fee] = c.content.split("\n", 1)[0]
    assert fees == {"10": "طلب أرض: طلب أرض سكنية", "50": "البطاقات الصحية: بطاقة صحية جديدة",
                    "30": "البطاقات الصحية: تجديد البطاقة الصحية", "1000": "طلب حفرة تجريبية"}
