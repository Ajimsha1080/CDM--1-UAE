"""Document and Knowledge-Base Retrieval Subsystem for CDM-1.
Supports indexing and querying verified enterprise documentation and knowledge bases.
Returns grounded passages with document identifiers, authoritative source repositories,
version metadata, and retrieval timestamps while strictly distinguishing retrieved facts
from model hypotheses.
"""

from functools import lru_cache
from typing import Dict, List, Optional, Any, Tuple
import math
import time
import re
import unicodedata
from pydantic import BaseModel, Field

from cdm.language import WORD, dialect_words, emirati_to_formal, fold_text, has_arabic
from cdm.retrieval.question_store import without_numbers
from cdm.retrieval.vector_store import PersistentVectorStore


class DocumentPassage(BaseModel):
    """Grounded passage retrieved from enterprise knowledge base."""
    passage_id: str
    doc_id: str
    tenant_id: str = "default_tenant"
    title: str
    content: str
    source_repository: str
    version: str = "1.0.0"
    retrieval_timestamp: float = Field(default_factory=time.time)
    relevance_score: float = 1.0
    provenance_type: str = "document_knowledge"  # 'document_knowledge', 'semantic_rule', 'external_telemetry'


MAX_SERVICES = 1200  # names shown to the LLM at once, see service_names
# A form's label around the service's name, in the guides' own words
_FORM_LABEL = re.compile(r"اسم الخدمة|الخدمة الفرعية|الخدمة الرئيسية:?|Service Name")
_LETTER = re.compile(r"[^\W\d_]")
# A name a PDF reader gave with its brackets mirrored and moved: ') نقل عداد ( كهرباء/ ماء'
_MIRRORED_BRACKETS = re.compile(r"^\)\s*([^()]+?)\s*\(\s*([^()]+?)\s*$")
# A form's next label, which a PDF reader ran into the name's line: '…بصفة دائمة وصف الخدمة'
_TRAILING_LABEL = re.compile(r"[\s.]*(?:وصف الخدمة|قنوات تقديم الخدمة|تصنيف الخدمة|مراكز الخدمة|مخرج الخدمة|تقديم طلب الخدمة)\s*$")
# A filled-in field or a category that heads a passage: it names no service, so nobody is asked to pick it
_NOT_A_SERVICE = re.compile(r"(?:نوع الخدمة|قنوات تقديم الخدمة|فئات المتعاملين المستهدفة|الخدمات الرئيسية)\s*$")
MAX_SISTERS = 8  # services under one main service, see sister_services
MIN_TRANSFORMER_SIMILARITY = 0.88
# Pairs with nothing in common. How similar an encoder calls them is its own zero: about 0.85 for ModernBERT, far
# lower for the multilingual MiniLM, which a fixed 0.88 shut out: meaning search then never changed a result.
_UNRELATED = (
    ("The cat slept on the warm roof.", "Quarterly tax returns are filed online."),
    ("How do I bake bread at home?", "The server restarts after each update."),
    ("نامت القطة على السطح الدافئ.", "تقدم الإقرارات الضريبية كل ثلاثة أشهر."),
    ("كيف أخبز الخبز في المنزل؟", "يعاد تشغيل الخادم بعد كل تحديث."),
)
# How far above its zero, towards 1, an encoder must put a passage for it to count as about the question
_MEANING_MARGIN = 0.6
# The most that meaning closes of the gap between a passage's word score and 1
_MEANING_WEIGHT = 0.1

# Words that say nothing about what a passage is about. Counting them let any question "match" some passage: on
# CDM's own documents, "What is the refund deadline for orders shipped to Canada?" was answered with an unrelated one.
_STOPWORDS = frozenset(
    "a an the is are was were be been being do does did of to in on at for with by from as and or but if then than "
    "that this these those it its what which who whom whose where when why how many much can could should would will "
    "may might must have has had not no yes i you we they he she my our your their there here about into over under "
    "any all some each".split()
)
# Share of a question's weight its words must find in a passage and its document's title. Measured on CDM's own
# documents and the demo ones: questions they answer scored 0.37 to 1.00, questions they do not answer 0.19 to 0.22.
MIN_LEXICAL_MATCH = 0.30


def _stem(w: str) -> str:
    """A light stem, the same for a word's common forms: 'sandboxed' and 'sandbox', 'shipped' and 'ship', 'passages'
    and 'passage'. On CDM's own documents, "Which user do sandboxed commands run as?" missed the passage on the
    sandbox user because 'sandboxed' did not match 'sandbox'."""
    if w.isdigit():
        return w
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    for suffix in ("ing", "ed"):
        if len(w) > len(suffix) + 3 and w.endswith(suffix):
            w = w[: -len(suffix)]
            if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "lsz":
                w = w[:-1]  # 'shipp' -> 'ship'
            break
    if len(w) > 4 and w.endswith("e"):
        w = w[:-1]  # 'configure' and 'configur(ed)' meet
    return w


# Arabic words that say nothing about a passage, folded as fold_text() folds the text.
_AR_STOPWORDS = frozenset(fold_text(
    "من إلى الى عن على في فى مع هذا هذه ذلك تلك هناك هنا التي الذي الذين اللذين هو هي هم هن انا أنا نحن انت أنت انتم "
    "ما ماذا متى اين أين كيف لماذا هل كم اي أي او أو ثم لكن بل قد لقد كان كانت يكون تكون كانوا ان إن أن لا لم لن ليس "
    "كل بعض عند لدى بين حتى اذا إذا إذ لو و ف ب ل يا به بها له لها لهم فيه فيها منه منها عليه عليها الى ايضا أيضا "
    "جدا فقط غير يتم تم"
).split())
_AR_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال")
_AR_SUFFIXES = ("ات", "ون", "ين", "ان", "ها", "هم", "كم", "نا", "ه", "ي")


def _stem_arabic(w: str) -> str:
    """A light Arabic stem, the same for a word's common forms: 'السياسات', 'سياسة' and 'بالسياسة' meet, and so do
    'شرائح' and the everyday 'شرايح'."""
    w = w.replace("ئ", "ي")
    if len(w) > 4 and w.endswith("ء"):
        w = w[:-1]  # 'الكهرباء' and the everyday 'الكهربا'
    for p in _AR_PREFIXES:
        if w.startswith(p) and len(w) - len(p) >= 3:
            w = w[len(p):]
            break
    for s in _AR_SUFFIXES:
        if w.endswith(s) and len(w) - len(s) >= 3:
            return w[: -len(s)]
    return w


def _content_terms(text: str) -> set:
    """The words that carry meaning, stemmed: 'versions' matches 'version'. Numbers stay: 'tier 1'. Arabic words
    too, after folding spelling variants and a light stem."""
    terms = set()
    for w in WORD.findall(fold_text(text)):
        if w in _STOPWORDS or w in _AR_STOPWORDS or (len(w) < 2 and not w.isdigit()):
            continue
        if w.isascii():
            terms.update(_stem(part) for part in re.findall(r"[a-z0-9]+", w))
        elif has_arabic(w):
            # PDF tables lose the space between a label and its value: 'الخدمة100', 'الرسومFees'
            for part in re.findall(r"\d+|[a-z]+|[^\W\da-z_]+", w):
                if part not in _STOPWORDS and part not in _AR_STOPWORDS and (len(part) > 1 or part.isdigit()):
                    terms.add(_stem(part) if part.isascii() else _stem_arabic(part))
        else:
            terms.add(w)
    return terms


# Words people ask with, next to the words official documents use. Any word of a group finds any other.
_SAME_MEANING = [frozenset(_stem_arabic(fold_text(w)) for w in group.split()) for group in (
    "رسوم رسم تكلفة سعر ثمن بكم أدفع ندفع فلوس بيزات نقود بفلوس",
    "مجاني مجانية مجانا ببلاش بلاش",
    "وثائق وثيقة مستندات مستند أوراق",
    "زمن مدة وقت يستغرق تستغرق ياخذ تاخذ يأخذ تأخذ",
    "هاتف هواتف تلفون تلفونات موبايل جوال",
    "إلغاء ألغي نلغي كنسل أكنسل",
    "تجديد أجدد نجدد",
    "شكوى شكاوى أشتكي نشتكي أشكي",
    "اعتراض اعتراضات أعترض نعترض",
    "تظلم تظلمات أتظلم",
    "تسجيل أسجل نسجل",
    "تقديم أقدم نقدم قدمت قدمنا",
    "رد الرد يرد ترد يردون تردون",
    "بيع يبيع نبيع أبيع",
    "محل محلات منفذ منافذ",
    "تعديل أعدل نعدل أغير تغيير أبدل نبدل تبديل استبدال",
    "طلب أطلب نطلب",
    "تأجيل أأجل أجل نأجل",
    "قطع أقطع نقطع تقطعون انقطع",
    "مفقود مفقودة فقدان فاقد ضاع ضاعت ضايع ضايعة",
    "بدل بداله بدالها",
    "ماء مياه ماي",
    "معطل معطلة معيب معيبة تالف خربان خربانة",
    "إصدار أصدر استخراج أستخرج نستخرج أطلع نطلع",
    "تجارية اقتصادية",
    "غذاء أغذية غذائية طعام أكل مأكولات وجبات",
    "نفايات قمامة زبالة مخلفات",
    "صرف مجاري",
    "آفات حشرات",
    "خرسانة خرسانية كونكريت",
    "جديد جديدة يديد يديدة",
    "مركبة مركبات سيارة سيارات موتر",
    "نقل أنقل ننقل شل أشل",
    "منتهي منتهية انتهاء خلص خلصت",
    "استرداد إرجاع أسترد ترجعون أرجع",
    "تقليد مقلد مقلدة قلد",
    "أمام جدام",
    "خارج برع",
)]
# Words of an Arabic question that say what is wanted of the answer, not what it is about
_AR_ASKING = frozenset(_stem_arabic(fold_text(w)) for w in (
    "أريد نريد تريد تريدون تبون تبا نبا أقدر نقدر ممكن يمكن لو سمحت لين ويا مال لأن عندي عندكم بخصوص بشأن "
    "شيء كيفية بشو شلون ولا لي حق عنها عنهم تبونها أباكم مالتي حد").split())


def _question_terms(question: str) -> List[frozenset]:
    """What the question asks about: for each word that carries meaning, the stems that count as finding it."""
    found: List[frozenset] = []
    # 'وأبا' is 'and I want': read as one unknown word, it counted fully against the right passage
    apart = WORD.sub(lambda m: "و " + m[0][1:] if m[0][0] == "و" and dialect_words(m[0][1:]) else m[0], question)
    for t in sorted(_content_terms(emirati_to_formal(apart))):
        if t in _AR_ASKING:
            continue
        group = next((g for g in _SAME_MEANING if t in g), frozenset((t,)))
        if group not in found:
            found.append(group)
    return found


_NUMBER = r"(?:\d|واحد|يومين|شهرين|ثلاث|اربع|خمس|ست|سبع|ثماني|تسع|عشر)"
_PERIOD = r"(?:يوم|ايام|ساع|دقيق|دقايق|شهر|اشهر|اسبوع|اسابيع|سنه|سنوات|\bdays?\b|\bhours?\b|\bminutes?\b|\bmonths?\b)"
# What an Arabic question wants to know: (the question asks it, a passage states it, its words, which say nothing about
# the subject). All pieces of a service's form carry the service's name, so only this tells the one with the fee apart.
_WANTED = [(re.compile(asks), re.compile(states), frozenset(_stem_arabic(fold_text(w)) for w in said.split()))
           for asks, states, said in (
    (r"يستغرق|\bمده\b|المده|كم (?:يوم|ساعه|شهر|وقت|اسبوع)|\b(?:يا|تا)خذ|^متي|\bمتي\b",
     rf"{_NUMBER}.{{0,15}}{_PERIOD}|{_PERIOD}.{{0,15}}{_NUMBER}",
     "زمن مدة وقت يستغرق تستغرق ياخذ تاخذ لازمة يوم ساعة شهر أسبوع"),
    (r"رسوم|\bرسم\b|[يت]كلف|سعر|ثمن|\bبكم\b|\bا?ن?دفع\b|بلاش|مجان|كم (?:درهم|مبلغ|اقل مبلغ|غرامه)|\bغرامه\b",
     r"درهم|\baed|مجاني|مجانا|\bfree|(?:رسوم|غرام).{0,30}\d",
     "رسوم رسم تكلفة يكلف سعر ثمن بكم أدفع ندفع فلوس نقود مجاني مجانية مجانا ببلاش بلاش درهم"),
    (r"\bرقم (?:ال)?(?:هاتف|اتصال|مركز|وزاره|هييه|تواصل)|\bالرقم اللي|\bرقم (?:ال)?(?:تلفون|موبايل)",
     r"\d{6,}", "رقم"),
    (r"(?:ال)?(?:وثايق|مستندات|اوراق)", r"وثايق|مستندات|اوراق|documents", "وثائق وثيقة مستندات مستند أوراق مطلوبة"),
)]
# The words a form puts next to the fact itself: a fee under its label before any amount the text happens to mention
_LABELS = [re.compile(r) for r in (
    r"زمن|المده|\bمده\b|يستغرق|\bوقت|متوسط|\btime\b", r"رسوم|\bfees?\b|غرام", r"هاتف|اتصال|\bphone|\bcall",
    r"مطلوب|required")]
_VERB = re.compile("[ايتن]")  # how an Arabic present-tense verb begins
_UNUSED_VERB_SHARE = 0.3  # 'يلعب بالعداد': an everyday verb no document uses says little about what is missing
# Share of an Arabic question's subject (its words less those of _WANTED) that a passage must hold
MIN_SUBJECT_MATCH = 0.5
_WANTED_SHARE = 0.25  # what holding the wanted kind of fact counts in the score
_NAME_SHARE = 0.15  # what being named after the subject counts


@lru_cache(maxsize=50_000)
def _passage_terms(text: str) -> frozenset:
    return frozenset(_content_terms(text))


@lru_cache(maxsize=50_000)
def _folded(text: str) -> str:
    return fold_text(text).replace("ئ", "ي")


def _wanted(question: str) -> Optional[Tuple["re.Pattern", frozenset, "re.Pattern"]]:
    """The kind of fact an Arabic question asks for: how a passage states it, the question's words for
    it, and a form's label for it."""
    q = _folded(question)
    if not has_arabic(q):
        return None
    return next(((states, said, label) for (asks, states, said), label in zip(_WANTED, _LABELS) if asks.search(q)), None)


def _official_forms(stem: str, verbs: bool) -> List[str]:
    """Stems an official document may use for a word of an everyday question, by the rules of Arabic word forms, so no
    list has to name every verb. A first-person verb gives its verbal noun ('أعتمد' -> 'اعتماد', 'أورد' -> 'توريد',
    'أنقل' -> 'نقل'), and a possessive loses the 't' it joins to ('رخصتي' -> 'رخصة'). Guesses: for use only when a
    document has them. `verbs`: read it as a verb too, which a formal question's noun ('إجازة') would be by mistake."""
    forms = [_stem_arabic(stem)]  # 'بياناتي': its plural ending is seen only once the possessive is gone
    if len(stem) >= 4 and stem[-1] == "ت":
        forms.append(stem[:-1])
    if verbs and stem[0] in "ان":
        root = stem[1:]
        if len(root) == 3:
            forms += [root, f"ت{root[:2]}ي{root[2]}", f"ا{root[:2]}ا{root[2]}"]
        elif (len(root) == 4 and root[1] == "ت") or (len(root) == 5 and root.startswith("ست")):
            forms.append(f"ا{root[:-1]}ا{root[-1]}")
    return [f for f in forms if f != stem]


def _with_official_forms(terms: List[frozenset], used: frozenset, everyday: bool) -> List[frozenset]:
    """The terms, each also found by the official forms of its word that the passages use. In a formal question only a
    word no passage has is tried, and never as a verb."""
    out: List[frozenset] = []
    for t in terms:
        if len(t) == 1 and (everyday or t.isdisjoint(used)):
            for form in _official_forms(next(iter(t)), verbs=everyday):
                if form in used:
                    t = t | next((g for g in _SAME_MEANING if form in g), frozenset((form,)))
        if t not in out:
            out.append(t)
    return out


def _without_joined_letter(terms: List[frozenset], used: frozenset) -> List[frozenset]:
    """The terms, with a word no passage has read without a joined 'for', 'with' or 'and' when that gives one they do
    have: 'لتصريح' -> 'تصريح'. Only then, since the letter may be the word's own: 'لجنة'."""
    out: List[frozenset] = []
    for t in terms:
        word = next(iter(t))
        if len(t) == 1 and word not in used and word[0] in "لبوف" and len(word) >= 4:
            rest = _stem_arabic(word[1:])
            if rest in used:
                t = next((g for g in _SAME_MEANING if rest in g), frozenset((rest,)))
        if t not in out:
            out.append(t)
    return out


class DocumentKnowledgeRetriever:
    """Manages verified document repository indexing and multi-criteria factual retrieval."""

    def __init__(
        self,
        initial_documents: Optional[List[Dict[str, Any]]] = None,
        vector_store: Optional[PersistentVectorStore] = None,
        vector_storage_path: Optional[str] = None,
        embedder: Optional[Any] = None,
        load_demo_documents: bool = True,
    ):
        """load_demo_documents: index the three built-in demo documents. They are examples, not any
        organization's policy, so the production server turns them off and answers cite only uploads."""
        self.documents: Dict[str, Dict[str, Any]] = {}
        self.passages: List[DocumentPassage] = []
        self.corrections: Dict[str, List[Dict[str, Any]]] = {}  # per tenant, see correct_questions
        self.embedder = embedder
        self._min_similarity: Optional[float] = None
        if vector_store is not None:
            self.vector_store = vector_store
            if embedder is not None and getattr(self.vector_store, "embedder", None) is None:
                self.vector_store.embedder = embedder
        elif vector_storage_path:
            self.vector_store = PersistentVectorStore(storage_path=vector_storage_path, embedder=embedder)
        elif embedder is not None:
            self.vector_store = PersistentVectorStore(embedder=embedder)
        else:
            self.vector_store = None

        # Built-in demo documents, for development and tests only
        if load_demo_documents:
            self._load_baseline_knowledge()
        if initial_documents:
            for d in initial_documents:
                self.index_document(d)

    def _load_baseline_knowledge(self) -> None:
        """Loads three demo documents: made-up examples labeled as such, never a real organization's policy."""
        base_docs = [
            {
                "doc_id": "DOC-SLA-2026",
                "title": "Demo: Corporate Service Level Agreement Policy (v2.4)",
                "source_repository": "Built-in demo document (not your policy)",
                "version": "2.4.1",
                "chunks": [
                    "Tier-1 incident response requires initial contact within 4.0 hours and resolution target within 24.0 hours.",
                    "Disputed billing items under $50.00 qualify for autonomous auto-resolution if customer account is in good standing.",
                    "Refund transactions exceeding $50.00 strictly require secondary review and authorization by an authorized Compliance Officer.",
                ],
            },
            {
                "doc_id": "DOC-INFRA-OPS",
                "title": "Demo: Infrastructure Incident Remediation Runbook",
                "source_repository": "Built-in demo document (not your policy)",
                "version": "3.1.0",
                "chunks": [
                    "Direct database drop or record deletion actions are strictly prohibited in autonomous execution tiers without executive sign-off.",
                    "Cluster nodes reporting memory pressure above 85% must undergo safe telemetry diagnosis prior to service isolation.",
                    "Standard health checks must be executed every 60 seconds across all production gateway nodes.",
                ],
            },
            {
                "doc_id": "DOC-DATA-PRIVACY",
                "title": "Demo: Global Data Protection and Privacy Compliance",
                "source_repository": "Built-in demo document (not your policy)",
                "version": "4.0.0",
                "chunks": [
                    "Customer PII including full credit card numbers and passwords must be redacted from operational logs and telemetry traces.",
                    "Account deactivation requests require verified user identity confirmation.",
                ],
            },
        ]
        for d in base_docs:
            self.index_document(d)

    def index_document(self, doc_dict: Dict[str, Any], tenant_id: str = "default_tenant") -> None:
        """Indexes a document and slices it into searchable grounded passages with tenant isolation."""
        doc_id = doc_dict["doc_id"]
        title = doc_dict.get("title", "Untitled Document")
        repo = doc_dict.get("source_repository", "Enterprise Repository")
        version = doc_dict.get("version", "1.0.0")
        chunks = doc_dict.get("chunks", [])

        # Re-indexing replaces this tenant's previous copy instead of duplicating passages.
        self.delete_document(doc_id, tenant_id=tenant_id)

        existing_doc = self.documents.get(doc_id)
        doc_key = doc_id if existing_doc is None else f"{tenant_id}:{doc_id}"
        self.documents[doc_key] = {
            "title": title,
            "source_repository": repo,
            "version": version,
            "chunks_count": len(chunks),
            "tenant_id": tenant_id,
        }

        for idx, chunk in enumerate(chunks):
            passage = DocumentPassage(
                passage_id=f"{doc_id}_p{idx + 1}",
                doc_id=doc_id,
                tenant_id=tenant_id,
                title=title,
                content=chunk,
                source_repository=repo,
                version=version,
                retrieval_timestamp=time.time(),
            )
            self.passages.append(passage)
            if self.vector_store is not None:
                self.vector_store.add_document(
                    doc_id=doc_id,
                    title=title,
                    content=chunk,
                    source_repository=repo,
                    version=version,
                    tenant_id=tenant_id,
                    metadata={"passage_id": passage.passage_id},
                )

    def delete_document(self, doc_id: str, tenant_id: Optional[str] = None) -> int:
        """Deletes a document and its passages from the retriever and vector store."""
        removed_count = 0
        new_passages = []
        for p in self.passages:
            if p.doc_id == doc_id:
                if tenant_id and p.tenant_id != tenant_id:
                    new_passages.append(p)
                    continue
                removed_count += 1
            else:
                new_passages.append(p)
        self.passages = new_passages
        for key in (doc_id, f"{tenant_id}:{doc_id}"):
            if key in self.documents and (not tenant_id or self.documents[key].get("tenant_id") == tenant_id):
                del self.documents[key]
        if self.vector_store is not None:
            self.vector_store.delete_document(doc_id=doc_id, tenant_id=tenant_id)
        return removed_count

    def with_neighbours(self, passages: List[Dict[str, Any]], tenant_id: str) -> List[Dict[str, Any]]:
        """The passages, each joined with the ones beside it under the same section name: a service's fee is often in
        the piece after the one that names it. A passage without a section name is left as it is."""
        place = {(p.tenant_id, p.passage_id): i for i, p in enumerate(self.passages)}
        out, used = [], set()
        for found in passages:
            at = place.get((found.get("tenant_id"), found.get("passage_id")))
            if at is None or self.passages[at].tenant_id not in (tenant_id, "default_tenant"):
                out.append(found)
                continue
            if at in used:
                continue
            here = self.passages[at]
            name = here.content.split("\n", 1)[0] if "\n" in here.content else None
            group = [at]
            for step in (-1, 1):
                for i in (at + step, at + 2 * step):
                    if name is None or not 0 <= i < len(self.passages) or i in used:
                        break
                    beside = self.passages[i]
                    if (beside.doc_id, beside.tenant_id) != (here.doc_id, here.tenant_id) \
                            or beside.content.split("\n", 1)[0] != name:
                        break
                    group.append(i)
            used.update(group)
            out.append({**found, "content": "\n".join(self.passages[i].content for i in sorted(group))})
        return out

    def service_names(self, tenant_id: str) -> List[Tuple[str, str]]:
        """(document, name) of every section this tenant's own documents name: what the LLM can pick from by meaning,
        whatever words a question uses. At most MAX_SERVICES, shared evenly between documents."""
        by_doc: Dict[str, Dict[str, None]] = {}
        for p in self.passages:
            name, newline, _ = p.content.partition("\n")
            if (p.tenant_id == tenant_id and newline and len(name) <= 160 and len(_passage_terms(self.plain_name(name))) > 1
                    and _LETTER.search(name) and not _NOT_A_SERVICE.search(name)):  # page numbers ('2 1') and bare labels head some passages of real guides
                by_doc.setdefault(p.doc_id, {}).setdefault(name)
        share = MAX_SERVICES // max(1, len(by_doc))
        return [(doc_id, name) for doc_id, names in by_doc.items() for name in list(names)[:share]]

    @staticmethod
    def plain_name(name: str) -> str:
        """A service's name as a person reads it: without the form's labels around it, Arabic presentation forms made
        plain letters, and brackets a PDF reader mirrored put back (') نقل عداد ( كهرباء/ ماء' is 'نقل عداد (كهرباء/ ماء)').
        Only shown: a service is still known by the name as the document has it."""
        plain = " ".join(_FORM_LABEL.sub(" ", unicodedata.normalize("NFKC", name)).split())
        while _TRAILING_LABEL.search(plain):
            plain = _TRAILING_LABEL.sub("", plain)
        mirrored = _MIRRORED_BRACKETS.match(plain)
        return f"{mirrored.group(1)} ({mirrored.group(2)})" if mirrored else plain

    def service_passages(self, question: str, doc_id: str, service: str, tenant_id: str, top: int = 2) -> List[DocumentPassage]:
        """The pieces of one named service, those that state the kind of fact the question asks for first. A document
        that was replaced keeps its services under another id: then the name alone decides."""
        named = [p for p in self.passages if p.tenant_id == tenant_id and p.content.split("\n", 1)[0] == service]
        pieces = [p for p in named if p.doc_id == doc_id] or named
        wanted = _wanted(question)
        if wanted:
            pieces.sort(key=lambda p: -bool(wanted[0].search(_folded(p.content))) - bool(
                wanted[0].search(_folded(p.content)) and wanted[2].search(_folded(p.content))))
        return pieces[:top]

    def correct_questions(self, tenant_id: str, corrections: List[Dict[str, Any]]) -> None:
        """Replaces what this tenant's staff taught: each a question, and the document and service it is about."""
        self.corrections[tenant_id] = [{**c, "key": self._asked_about(c["question"])} for c in corrections]

    @staticmethod
    def _asked_about(question: str) -> Tuple[str, frozenset]:
        question = without_numbers(question)  # as it was kept
        wanted = _wanted(question)
        about = frozenset(t for t in _question_terms(question) if not (wanted and t & wanted[1]))
        return fold_text(question), about if len(about) > 1 else frozenset()

    def corrected_service(self, question: str, tenant_id: Optional[str]) -> Optional[Dict[str, Any]]:
        """What staff said this question is about: the same question, or one with the same words that matter, in any
        order, spelling or listed synonym. One word more or less can be another service ('renew', 'cancel'), so a
        question that is only alike is left to the LLM."""
        taught = self.corrections.get(tenant_id or "")
        if not taught:
            return None
        text, about = self._asked_about(question)
        return next((c for c in taught if c["key"][0] == text or (about and c["key"][1] == about)), None)

    def sister_services(self, passages: List[DocumentPassage], tenant_id: str, best: int = 2) -> List[DocumentPassage]:
        """The first piece of each service that a guide lists under the same main service as the `best` first passages
        ('health certificates: for export', 'health certificates: for a food business'). Shown only the one the search
        found, the LLM gave its fee to someone asking about another. Groups over MAX_SISTERS are left out: a list that
        long answers nothing."""
        found_names = {(p.doc_id, p.tenant_id, p.content.split("\n", 1)[0]) for p in passages}
        sisters: List[DocumentPassage] = []
        for doc_id, owner, name in dict.fromkeys(
                (p.doc_id, p.tenant_id, p.content.split("\n", 1)[0]) for p in passages[:best] if "\n" in p.content):
            main, colon, _ = name.partition(": ")
            if not colon or owner not in (tenant_id, "default_tenant"):
                continue
            group: Dict[str, DocumentPassage] = {}
            for p in self.passages:
                if (p.doc_id, p.tenant_id) == (doc_id, owner) and p.content.startswith(main + ": ") and "\n" in p.content:
                    group.setdefault(p.content.split("\n", 1)[0], p)
            if len(group) <= MAX_SISTERS:
                sisters += [p for n, p in group.items() if (doc_id, owner, n) not in found_names]
                found_names |= {(doc_id, owner, n) for n in group}
        return sisters

    @staticmethod
    def unmentioned_services(question: str, answer: str, passages: List[DocumentPassage]
                             ) -> Tuple[List[str], List[DocumentPassage]]:
        """The services listed beside the one an answer is about, which the answer does not name, and the passages of the
        whole group; both empty when the question names the answer's service itself. An LLM told to ask 'which one?' does not always do so: this does not depend
        on it."""
        groups: Dict[Tuple[str, str, str], Dict[str, frozenset]] = {}
        held: Dict[Tuple[str, str, str], List[DocumentPassage]] = {}
        for p in passages:
            main, colon, sub = p.content.split("\n", 1)[0].partition(": ")
            if colon and "\n" in p.content and _passage_terms(sub):
                groups.setdefault((p.tenant_id, p.doc_id, main), {})[sub] = frozenset(_passage_terms(sub))
                held.setdefault((p.tenant_id, p.doc_id, main), []).append(p)
        said = _passage_terms(answer)
        # What the question names, also in everyday words: 'أورد أكل' names the service 'توريد مواد غذائية'
        names = frozenset().union(*(t for group in groups.values() for t in group.values()))
        terms_asked = _with_official_forms(_question_terms(question), names, everyday=bool(dialect_words(question)))
        asked = _passage_terms(question).union(*terms_asked)

        def named(own: frozenset, text: Any) -> bool:
            return len(own & text) * 2 >= len(own)

        best, others, beside = 0.5, [], []
        for key, group in groups.items():
            if not 1 < len(group) <= MAX_SISTERS:
                continue
            shared = frozenset.intersection(*group.values())
            # What sets each service apart from the others: 'renewal', not 'request', 'card' or 'engineer'
            own = {s: (t - shared) or t for s, t in group.items()}
            for sub, terms in group.items():
                share = len(terms & said) / len(terms)
                if share > best:
                    best = share
                    # Settled when the question names the answer's service and no other one better
                    fits = {s: len(t & asked) / len(t) for s, t in own.items()}
                    settled = named(own[sub], asked) and fits[sub] == max(fits.values())
                    others = [] if settled else [s for s in group if s != sub and not named(own[s], said)]
                    beside = held[key] if others else []
        return others, beside

    def _meaning_floor(self) -> float:
        """The similarity from which this encoder's passages count, measured once on unrelated sentences."""
        if self._min_similarity is None:
            zero = 0.0
            for a, b in _UNRELATED:
                (va, _), (vb, _) = self.vector_store._embed_text(a), self.vector_store._embed_text(b)
                zero = max(zero, sum(x * y for x, y in zip(va, vb)))
            self._min_similarity = min(MIN_TRANSFORMER_SIMILARITY, zero + _MEANING_MARGIN * (1.0 - zero))
        return self._min_similarity

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        min_score: float = 0.1,
        tenant_id: Optional[str] = None,
    ) -> List[DocumentPassage]:
        """Retrieves passages matching the query with verified provenance and tenant isolation.
        Supports hybrid dense-vector + lexical token retrieval when vector store is present.
        Guaranteed zero fabrication: only existing indexed passages can be returned.
        """
        q_terms = _question_terms(query)
        # Keyed by (tenant, passage): the same file uploaded by two tenants yields identical passage IDs.
        scores_by_id: Dict[Tuple[str, str], float] = {}

        # Filter candidate passages by tenant
        tenant_passages = [
            p for p in self.passages
            if not tenant_id or p.tenant_id == tenant_id or p.tenant_id == "default_tenant"
        ]

        passage_map = {(p.tenant_id, p.passage_id): p for p in tenant_passages}

        # 1. Lexical scoring: the share of the question's weight found in the passage, each word weighted by how rare
        # it is among these passages. A word every passage has counts little; a word none has counts fully against.
        # A document's title says what its passages are about: "SLA" was only in the title of the SLA policy
        p_terms = {(p.tenant_id, p.passage_id): _passage_terms(f"{p.title} {p.content}") for p in tenant_passages}
        n = len(tenant_passages)
        if has_arabic(query):
            used_words = frozenset().union(*p_terms.values())
            q_terms = _without_joined_letter(q_terms, used_words)
            q_terms = _with_official_forms(q_terms, used_words, everyday=bool(dialect_words(query)))
        weight = {w: math.log((n + 1) / (sum(not w.isdisjoint(t) for t in p_terms.values()) + 1)) + 1 for w in q_terms}
        wanted = _wanted(query)
        subject = [w for w in q_terms if not (wanted and w & wanted[1])] or q_terms
        arabic = has_arabic(query)
        if arabic:
            for w in subject:
                if len(w) == 1 and _VERB.match(next(iter(w))) and all(w.isdisjoint(t) for t in p_terms.values()):
                    weight[w] *= _UNUSED_VERB_SHARE
        total = sum(weight[w] for w in subject)
        for p_id, terms in p_terms.items():
            matched = [w for w in subject if not w.isdisjoint(terms)]
            if matched and total > 0:
                score = sum(weight[w] for w in matched) / total
                if score < (MIN_SUBJECT_MATCH if arabic else MIN_LEXICAL_MATCH):
                    continue
                if wanted:  # a general question ('what is...') is often answered under another name
                    content = passage_map[p_id].content
                    name = _passage_terms(content.split("\n", 1)[0]) if "\n" in content else frozenset()
                    in_name = sum(weight[w] for w in matched if not w.isdisjoint(name)) / total
                    used = sum(any(t in w for w in subject) for t in name) / len(name) if name else 0.0
                    text = _folded(content)
                    states = 0.0 if not wanted[0].search(text) else 1.0 if wanted[2].search(text) else 0.5
                    score *= 1 - _NAME_SHARE - _WANTED_SHARE
                    score += _NAME_SHARE * in_name * used + _WANTED_SHARE * states
                scores_by_id[p_id] = round(score, 4)

        # 2. Dense vector similarity scoring (if vector store enabled)
        if self.vector_store is not None:
            v_matches = self.vector_store.search(query, top_k=top_k * 2, min_similarity=min_score, tenant_id=tenant_id)
            for v_score, rec in v_matches:
                p_id = (rec.tenant_id, rec.metadata.get("passage_id") or rec.record_id)
                by_meaning = rec.metadata.get("embedding_mode") == "transformer_mean_pool"
                if by_meaning:
                    floor = self._meaning_floor()
                    if v_score < floor:
                        continue
                    v_score = round(0.5 + 0.5 * (v_score - floor) / (1.0 - floor), 4)
                if by_meaning and p_id in scores_by_id:
                    # Meaning only adds: averaged, a passage found both ways fell behind one found by words alone
                    scores_by_id[p_id] = round(1 - (1 - scores_by_id[p_id]) * (1 - _MEANING_WEIGHT * v_score), 4)
                elif p_id in scores_by_id:
                    # Hybrid fusion: 50% lexical + 50% vector similarity
                    scores_by_id[p_id] = round(0.5 * scores_by_id[p_id] + 0.5 * v_score, 4)
                elif p_id in passage_map and v_score >= min_score:
                    p = passage_map[p_id]
                    if not tenant_id or p.tenant_id == tenant_id or p.tenant_id == "default_tenant":
                        scores_by_id[p_id] = round(v_score * 0.7, 4)

        # 3. What staff said the question is about comes before anything the search found
        taught = self.corrected_service(query, tenant_id)
        if taught:
            pieces = self.service_passages(query, taught["doc_id"], taught["service"], tenant_id or "")
            if pieces:
                scores_by_id = {p_id: min(score, 0.9) for p_id, score in scores_by_id.items()}
                scores_by_id.update({(p.tenant_id, p.passage_id): 1.0 - 0.01 * n for n, p in enumerate(pieces)})

        scored_passages: List[Tuple[float, DocumentPassage]] = []
        for p_id, score in scores_by_id.items():
            if score >= min_score and p_id in passage_map:
                p = passage_map[p_id]
                matched = DocumentPassage(
                    passage_id=p.passage_id,
                    doc_id=p.doc_id,
                    tenant_id=p.tenant_id,
                    title=p.title,
                    content=p.content,
                    source_repository=p.source_repository,
                    version=p.version,
                    retrieval_timestamp=time.time(),
                    relevance_score=score,
                    provenance_type="document_knowledge",
                )
                scored_passages.append((score, matched))

        scored_passages.sort(key=lambda x: x[0], reverse=True)
        return [p for _, p in scored_passages[:top_k]]
