"""Answers a question about a service without trusting anyone's reading of it.

The search and the LLM only suggest which service is meant; the person asking confirms it. The fee, time and documents
then come from a list that staff have checked, never from an LLM's wording. What is not settled goes to staff."""

import hashlib
import time
from typing import Any, Dict, List, Optional, Tuple

from cdm.language import fold_text, has_arabic
from cdm.security.prompt_injection import find_injection_signals

MAX_CHOICES = 3
_TEXT = {  # (Arabic, English)
    "one": ("هل تقصد هذه الخدمة؟", "Do you mean this service?"),
    "several": ("أي خدمة تقصد؟", "Which service do you mean?"),
    "none": ("لا شيء مما سبق", "None of these"),
    "handoff": ("لا توجد إجابة مؤكدة لهذا السؤال. حُفظ سؤالك ليراجعه أحد الموظفين.",
                "There is no confirmed answer to this question. It was saved for a member of staff to review."),
    "fee": ("الرسوم", "Fee"), "duration": ("المدة", "Time"), "documents": ("المستندات المطلوبة", "Documents needed"),
    "source": ("المصدر: {title}. راجعه الموظفون بتاريخ {date}.", "Source: {title}. Checked by staff on {date}."),
}
FACT_FIELDS = ("fee", "duration", "documents")
# Words a service's own pages carry in a guide (its fee, channels, documents ...). A name whose pages have none of them
# is often an introduction or a heading; but some guides list real services without them, so it is only shown last.
SERVICE_PARTS = tuple(fold_text(w) for w in (
    "رسوم الخدمة", "الرسوم", "قنوات تقديم الخدمة", "المستندات المطلوبة", "الوثائق المطلوبة", "وصف الخدمة",
    "متطلبات الخدمة", "شروط الخدمة", "خطوات الخدمة", "مخرج الخدمة", "زمن انجاز", "مدة انجاز",
    "service fee", "required documents", "service channels"))


class ServiceAnswers:
    """`engine`: the running CognitiveEngine; `store`: its QuestionStore."""

    def __init__(self, engine: Any, store: Any):
        self.engine, self.store = engine, store

    @property
    def docs(self) -> Any:
        return self.engine.answer_synthesizer.doc_retriever

    def service_text(self, tenant_id: str, doc_id: str, service: str) -> str:
        """What the document says about one service; empty when the tenant has no such service in that document."""
        return "\n".join(p.content for p in self.docs.passages if (p.tenant_id, p.doc_id) == (tenant_id, doc_id)
                         and "\n" in p.content and p.content.split("\n", 1)[0] == service)

    def _hash(self, tenant_id: str, doc_id: str, service: str) -> str:
        return hashlib.sha256(self.service_text(tenant_id, doc_id, service).encode()).hexdigest()

    def save_fact(self, tenant_id: str, doc_id: str, service: str, values: Dict[str, str], by: str) -> Dict[str, Any]:
        return self.store.save_fact(tenant_id, doc_id, service, values, self._hash(tenant_id, doc_id, service), by)

    def facts(self, tenant_id: str) -> List[Dict[str, Any]]:
        """Every service with what staff checked. status: checked, changed (the document's text is no longer the one
        that was checked: not shown to anyone until it is checked again) or unchecked. details: its pages carry a
        service's usual parts (a fee, channels, documents ...); without them it may be an introduction or a heading."""
        saved = {(f["doc_id"], f["service"]): f for f in self.store.facts(tenant_id)}
        texts: Dict[Tuple[str, str], List[str]] = {}
        for p in self.docs.passages:
            if p.tenant_id == tenant_id and "\n" in p.content:
                texts.setdefault((p.doc_id, p.content.split("\n", 1)[0]), []).append(p.content)
        out = []
        for doc_id, service in self.docs.service_names(tenant_id):
            fact = saved.get((doc_id, service))
            same = fact and fact["text_hash"] == hashlib.sha256("\n".join(texts[doc_id, service]).encode()).hexdigest()
            out.append({"doc_id": doc_id, "service": service, "name": self.docs.plain_name(service),
                        "status": "checked" if same else "changed" if fact else "unchecked",
                        **{k: fact[k] if fact else "" for k in FACT_FIELDS}, "checked_at": fact["checked_at"] if fact else None,
                        "details": any(w in fold_text(" ".join(texts[doc_id, service])) for w in SERVICE_PARTS)})
        return out

    def choices(self, question: str, tenant_id: str) -> List[Tuple[str, str]]:
        """Up to three services the question may be about: what staff said, then what the LLM picked by meaning, or,
        without a pick, what the word search found."""
        services = self.docs.service_names(tenant_id)
        taught = self.docs.corrected_service(question, tenant_id)
        found = [s for s in services if taught and s[1] == taught["service"]][:1]
        wordings: List[str] = []
        llm = self.engine.cognition_for(tenant_id)
        if not found and llm is not None and services and has_arabic(question) and not find_injection_signals(question):
            examples = [(c["question"], self.docs.plain_name(c["service"])) for c in self.docs.corrections.get(tenant_id, [])[:30]]
            wordings, picked = llm.official_question(question, [self.docs.plain_name(n) for _, n in services], examples, tenant_id)
            found = [services[n] for n in picked]
        if not found:
            known = set(services)
            for asked in [*wordings, question]:
                for p in self.docs.retrieve(asked, top_k=2 * MAX_CHOICES, tenant_id=tenant_id):
                    at = (p.doc_id, p.content.split("\n", 1)[0])
                    if p.tenant_id == tenant_id and at in known:
                        found.append(at)
        return list(dict.fromkeys(found))[:MAX_CHOICES]

    def ask(self, question: str, tenant_id: str, chosen: Optional[Tuple[str, str]] = None, none_fit: bool = False) -> Dict[str, Any]:
        """confirm: services to choose from. answer: the checked facts of the chosen one. handoff: saved for staff."""
        say = {k: v[0 if has_arabic(question) else 1] for k, v in _TEXT.items()}

        def handoff(reason: str) -> Dict[str, Any]:
            self.store.record_missed(tenant_id, question, reason)
            return {"status": "handoff", "reason": reason, "message": say["handoff"]}

        if none_fit:
            return handoff("none_fit")
        if chosen is None:
            found = self.choices(question, tenant_id)
            if not found:
                return handoff("not_found")
            return {"status": "confirm", "message": say["one" if len(found) == 1 else "several"], "none_label": say["none"],
                    "choices": [{"doc_id": d, "service": s, "name": self.docs.plain_name(s)} for d, s in found]}
        doc_id, service = chosen
        fact = self.store.fact(tenant_id, doc_id, service)
        if fact is None or fact["text_hash"] != self._hash(tenant_id, doc_id, service):
            return handoff("not_checked")
        title = next(p.title for p in self.docs.passages if (p.tenant_id, p.doc_id) == (tenant_id, doc_id))
        source = say["source"].format(title=title, date=time.strftime("%Y-%m-%d", time.localtime(fact["checked_at"])))
        name = self.docs.plain_name(service)
        lines = [name, *(f"{say[k]}: {fact[k]}" for k in FACT_FIELDS if fact[k]), source]
        return {"status": "answer", "message": "\n".join(lines), "name": name, "source": title, "checked_at": fact["checked_at"],
                **{k: fact[k] for k in FACT_FIELDS}}
