"""Does CDM find the answer in real UAE government documents written in Arabic?

Eight official sources are indexed the way an upload is (same text extraction, same passages, same search):
- TDRA's service guide (PDF, 85 pages, October 2025),
- the FAHR service catalogue (PDF, 40 pages, Arabic and English),
- the consumer protection page of u.ae (web page, read as plain text),
- Etihad Water and Electricity's service guide (PDF, 73 pages, 2019),
- the Federal Tax Authority's service guide (PDF, 157 pages, Arabic and English),
- Ajman Municipality's service guide (PDF, 110 pages, 2021) and the service guide of the General Authority of Islamic
  Affairs, Endowments and Zakat (PDF, 76 pages),
- Fujairah Municipality's service guide (PDF, 263 pages, 2023), kept aside until the search was last changed.

Questions are asked in formal Arabic and in Emirati; those the documents do not answer, in formal Arabic.
A passage is right when it holds the answer and, for TDRA's guide, sits on that service's pages: its 70
or so service forms look alike, so the right words on another service's form are a wrong answer. For a question
without an answer, the right result is no passage.

The documents are real; the questions were written for this check, before its first run, and the Emirati wording is
not yet checked by a native speaker. It measures finding the passage, not the wording of an answer and not decisions
on cases. No LLM is used.

The documents belong to their publishers and are not part of this repository. --download fetches them:

    python scripts/uae_government_docs_check.py --download --out docs/UAE_GOVERNMENT_DOCS_CHECK.md
"""

import argparse
import hashlib
import html
import os
import platform
import re
import sys
import urllib.request
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, REPO)
sys.path.insert(1, os.path.join(REPO, "scripts"))

from arabic_learning_check import commit, load_encoder, log, short  # noqa: E402
from cdm.language import fold_text  # noqa: E402
from cdm.retrieval.document_extractor import DocumentExtractor, _without_contents_table  # noqa: E402
from cdm.synthesis.document_retriever import DocumentKnowledgeRetriever  # noqa: E402

TDRA, FAHR, UAE = "tdra_services", "fahr_services", "u_ae_consumer"
WATER, TAX = "holdout_guide", "fta_services"
AJMAN, AWQAF, FUJAIRAH = "ajman_municipality", "awqaf_services", "fujairah_municipality"
SOURCES = {
    TDRA: ("doc.pdf", "دليل خدمات هيئة تنظيم الاتصالات والحكومة الرقمية", "TDRA service guide (PDF)",
           "https://tdra.gov.ae/-/media/TDRA-Media/Resources/Resources-2025/TDRA-Service-Manual---AR---16-Oct-2025.ashx"),
    FAHR: ("doc.pdf", "دليل خدمات الهيئة الاتحادية للموارد البشرية الحكومية", "FAHR service catalogue (PDF)",
           "https://www.fahr.gov.ae/Portal/Userfiles/Assets/Documents/3aff4632.pdf"),
    UAE: ("page.html", "حماية حقوق المستهلك - البوابة الرسمية لحكومة الإمارات", "u.ae consumer protection (web page)",
          "https://u.ae/ar/information-and-services/justice-safety-and-the-law/consumer-protection"),
    WATER: ("doc.pdf", "دليل خدمات شركة الاتحاد للماء والكهرباء", "Etihad Water and Electricity service guide (PDF)",
            "https://assets.u.ae/api/public/content/33e1c472965246428cc0d0b1a22ea0b3?v=47705640"),
    TAX: ("doc.pdf", "دليل خدمات الهيئة الاتحادية للضرائب", "Federal Tax Authority service guide (PDF)",
          "https://tax.gov.ae/Datafolder/Files/Pdf/2026/Guide/FTA-Updated-Services-Guide-2026-2.pdf"),
    AJMAN: ("doc.pdf", "دليل خدمات دائرة البلدية والتخطيط عجمان", "Ajman Municipality service guide (PDF)",
            "https://www.am.gov.ae/wp-content/uploads/2021/07/service-guide.pdf"),
    AWQAF: ("doc.pdf", "دليل خدمات الهيئة العامة للشؤون الإسلامية والأوقاف والزكاة", "Islamic Affairs, Endowments and Zakat service guide (PDF)",
            "https://www.awqaf.gov.ae/assets/servicesguide/ServicesGuide-AR.pdf"),
    FUJAIRAH: ("doc.pdf", "دليل خدمات بلدية الفجيرة", "Fujairah Municipality service guide (PDF)",
               "https://www.fujmun.gov.ae/uploads/%D8%AF%D9%84%D9%8A%D9%84%20%D8%A7%D9%84%D8%AE%D8%AF%D9%85%D8%A7%D8%AA%202023.pdf"),
}

# (formal question, the same in Emirati, source, what the right passage contains, TDRA pages)
QUESTIONS: List[Tuple[str, str, str, str, Tuple[int, ...]]] = [
    ("كم يستغرق الحصول على خدمة تقديم شكوى؟", "كم ياخذ وقت لين يردون على الشكوى؟", TDRA, "يوم عمل واحد", (13,)),
    ("ما المدة اللازمة لفض النزاعات المعقدة مع مزودي خدمات الاتصالات؟", "عندي نزاع معقد ويا شركة الاتصالات، كم يوم ياخذ؟", TDRA, "15 يوم عمل", (11,)),
    ("ما الوثائق المطلوبة لتقديم شكوى إلى الهيئة؟", "شو الأوراق اللي تبونها عشان أقدم شكوى؟", TDRA, "الوثائق الداعمة للشكوى", (13,)),
    ("كم رسوم تسجيل منافذ بيع شرائح الهاتف المتحرك؟", "كم رسوم تسجيل محل يبيع شرايح تلفونات؟", TDRA, "2,500", (20,)),
    ("ما رسوم طلب ترخيص المسجلين المعتمدين للنطاقات؟", "كم أدفع عشان ترخيص مسجل معتمد للنطاقات؟", TDRA, "8,000", (36,)),
    ("ما رسوم تجديد ترخيص المسجلين المعتمدين للنطاقات؟", "أبا أجدد ترخيص المسجل المعتمد للنطاقات، كم الرسوم؟", TDRA, "5,000", (37,)),
    ("كم رسوم التظلم على قرار الهيئة لخدمات الثقة؟", "أبا أتظلم على قرار الهيئة بخصوص خدمات الثقة، بكم؟", TDRA, "2000", (46, 47)),
    ("ما رسوم طلب تخصيص موارد أرقام؟", "كم رسوم طلب تخصيص الأرقام؟", TDRA, "500", (50,)),
    ("ما رسوم إصدار رخص تقديم خدمات الاتصالات؟", "بكم رخصة تقديم خدمات الاتصالات؟", TDRA, "10,000", (54, 55)),
    ("هل إلغاء تسجيل منافذ بيع شرائح الهاتف المتحرك مجاني؟", "إلغاء تسجيل محل شرايح التلفون ببلاش ولا بفلوس؟", TDRA, "خدمة مجانية", (23,)),
    ("ما رقم مركز الاتصال لوزارة الاقتصاد لتقديم الشكاوى؟", "شو رقم وزارة الاقتصاد عشان أشتكي؟", UAE, "8001222", ()),
    ("خلال كم ساعة يمكن استرداد أي منتج معيب؟", "كم ساعة ياخذ استرداد المنتج الخربان؟", UAE, "24 ساعة", ()),
    ("كم تستغرق استدعاءات الصيانة؟", "استدعاء الصيانة كم شهر ياخذ؟", UAE, "ثلاثة إلى ستة أشهر", ()),
    ("ما هي خدمة استدعاء التي أطلقتها وزارة الاقتصاد؟", "شو هي خدمة استدعاء مال وزارة الاقتصاد؟", UAE, "السلع المعيبة", ()),
    ("ما الجهة المسؤولة عن سلامة الأغذية في إمارة أبوظبي؟", "منو المسؤول عن سلامة الأكل في أبوظبي؟", UAE, "هيئة أبوظبي للزراعة والسلامة الغذائية", ()),
    ("ما هي جمعية الإمارات لحماية المستهلك؟", "شو تسوي جمعية الإمارات لحماية المستهلك؟", UAE, "شكاوى المستهلكين", ()),
    ("ما رقم مركز الاتصال الموحد للهيئة الاتحادية للموارد البشرية الحكومية؟", "شو رقم الهيئة الاتحادية للموارد البشرية؟", FAHR, "600525524", ()),
    ("من ينظر في الاعتراضات على قرارات لجان التظلمات؟", "وين أعترض على قرار لجنة التظلمات؟", FAHR, "النظر في الاعتراضات على قرارات لجان التظلمات", ()),
    ("ما التزامات الهيئة تجاه المتعاملين في ميثاق إسعاد المتعاملين؟", "بشو تلتزم الهيئة ويا المتعاملين في ميثاق إسعاد المتعاملين؟", FAHR, "سنتعامل معكم باهتمام واحترام", ()),
    ("ما أهداف الهيئة الاستراتيجية بشأن رأس المال البشري في الحكومة؟", "شو أهداف الهيئة الاستراتيجية حق رأس المال البشري؟", FAHR, "وتطوير رأس المال البشري", ()),
]
# On a guide whose pages have no service name lines. Written to test the first changes fairly; they found 9 of 24, which
# led to naming a page by its own title, so these too are questions the search was improved on. Pages count from 0.
WATER_QUESTIONS: List[Tuple[str, str, str, str, Tuple[int, ...]]] = [
    ("ما رسوم تركيب عداد بدل العداد المفقود؟", "ضاع العداد مالي، كم رسوم تركيب واحد بداله؟", WATER, "رسوم الخدمة100", (36,)),
    ("كم يستغرق تركيب عداد بدل العداد المفقود؟", "كم يوم ياخذ تركيب عداد بدل اللي ضاع؟", WATER, "أيام عمل3", (36,)),
    ("ما رسوم القطع الدائم للكهرباء والماء؟", "أبا أقطع الكهربا والماي نهائي، كم الرسوم؟", WATER, "رسوم الخدمة100", (38,)),
    ("ما الوثائق المطلوبة لطلب القطع الدائم؟", "شو الأوراق المطلوبة عشان القطع الدائم؟", WATER, "براءة الذمة للحساب", (38,)),
    ("كم رسوم تغيير اسم المالك؟", "أبا أغير اسم المالك، بكم؟", WATER, "رسوم الخدمة50", (50,)),
    ("ما رسوم طلب نقل الخدمات؟", "كم أدفع عشان نقل خدمات الكهربا والماي؟", WATER, "رسوم الخدمة300", (32,)),
    ("كم مرة في السنة يمكن تأجيل موعد السداد؟", "كم مرة في السنة أقدر أأجل دفع الفاتورة؟", WATER, "مرتين", (44,)),
    ("كم يستغرق استرداد المبالغ الدائنة في الحساب؟", "كم ياخذ وقت لين ترجعون لي الفلوس الزايدة في حسابي؟", WATER, "يومين عمل", (46,)),
    ("ما غرامة التلاعب بالعداد؟", "كم غرامة اللي يلعب في العداد؟", WATER, "10002000", (61,)),
    ("ما الفئات التي يؤجل قطع الخدمة عنها في الحالات الإنسانية؟", "منو اللي ما تقطعون عنهم الكهربا في الحالات الإنسانية؟", WATER, "أصحاب الهمم", (52,)),
    ("ما المقصود بمبلغ التأمين الذي يدفعه المتعامل للشركة؟", "شو يعني مبلغ التأمين اللي ندفعه حق الشركة؟", WATER, "التأمين هو قيمة المبلغ المدفوع", (64,)),
    ("ما رقم الاتصال لمتابعة طلب توصيل الكهرباء؟", "شو الرقم اللي أتصل عليه أتابع طلب توصيل الكهربا؟", WATER, "8003392", ()),
]
# Written as a fair test of an earlier search, which found 7 of 24; the search was then improved on them.
TAX_QUESTIONS: List[Tuple[str, str, str, str, Tuple[int, ...]]] = [
    ("كم تستغرق معالجة الشكاوى العادية في الهيئة الاتحادية للضرائب؟", "كم يوم ياخذ حل الشكوى العادية عند الضرايب؟", TAX, "الشكاوى العادية", (33,)),
    ("ما رسوم إصدار شهادات التسجيل؟", "بكم شهادة التسجيل؟", TAX, "250", (51,)),
    ("ما رسوم تسجيل المناطق المحددة للضريبة الانتقائية؟", "كم أدفع عشان أسجل منطقة محددة للضريبة الانتقائية؟", TAX, "2,000", (79,)),
    ("كم يستغرق إلغاء التسجيل لضريبة الشركات؟", "أبا ألغي تسجيلي في ضريبة الشركات، كم يوم ياخذ؟", TAX, "يوم عمل من تاريخ استلام الهيئة للطلب", (123,)),
    ("ما رسوم تسجيل وكيل ضريبي؟", "أبا أسجل وكيل ضريبي، كم الرسوم؟", TAX, "3,000", (111,)),
    ("ما رسوم طلب التوضيحات الضريبية؟", "كم يكلف طلب توضيح ضريبي؟", TAX, "1,500", (5,)),
    ("خلال كم يوم يجب تقديم طلب إعادة النظر؟", "كم يوم عندي عشان أقدم طلب إعادة نظر؟", TAX, "40", (8, 10)),
    ("ما حد التسجيل الإلزامي لضريبة القيمة المضافة؟", "من كم درهم لازم أسجل في ضريبة القيمة المضافة؟", TAX, "375,000", (47,)),
    ("كم يستغرق تسجيل محلات التجزئة في نظام رد الضريبة للسياح؟", "كم يوم ياخذ تسجيل محلي في نظام رد الضريبة حق السياح؟", TAX, "استلام الطلب المكتمل1111", (141,)),
    ("ما الحد الأدنى للغرامات لطلب التقسيط؟", "أبا أقسط الغرامات، كم أقل مبلغ؟", TAX, "50,000", (39,)),
    ("كم يستغرق الرد على المقترح؟", "قدمت مقترح، متى تردون علي؟", TAX, "يوم عمل15", (36,)),
    ("ما رسوم تسجيل شركات التخليص الجمركي؟", "تسجيل شركة التخليص الجمركي ببلاش ولا بفلوس؟", TAX, "مجانية", (99,)),
]
# Written as a fair test too. The search found 27 of these 40; its loss on general questions was then corrected.
TWO_GUIDES_QUESTIONS: List[Tuple[str, str, str, str, Tuple[int, ...]]] = [
    ("كم رسوم إصدار تصريح عمل ليلي؟", "أبا تصريح شغل في الليل، بكم؟", AJMAN, "درهم500", (38,)),
    ("كم رسوم طلب تصريح شطب موقف؟", "أبا أشطب موقف سيارات، كم أدفع؟", AJMAN, "5,000", (54,)),
    ("كم رسوم تجديد رخصة حفر بئر زراعي؟", "أبا أجدد رخصة البير مال المزرعة، كم الرسوم؟", AJMAN, "درهم لكل بئر", (62,)),
    ("كم يستغرق إصدار رخصة بناء؟", "كم يوم تاخذ رخصة البناء؟", AJMAN, "أيام عمل5", (32,)),
    ("ما رسوم اعتماد أحواض السباحة الجديدة؟", "عندي حوض سباحة جديد، بكم اعتماده؟", AJMAN, "درهم500", (76,)),
    ("كم رسوم اعتماد شركات تنظيف خزانات مياه الشرب؟", "شركتنا تنظف خزانات الماي، كم رسوم الاعتماد؟", AJMAN, "درهم3000", (88,)),
    ("ما رسوم الإفراج الصحي عن شحنات المواد الغذائية في ميناء عجمان؟", "كم ندفع عشان الإفراج الصحي عن شحنة أكل في ميناء عجمان؟", AJMAN, "درهم200", (94,)),
    ("هل خدمة نقل النفايات المنزلية مجانية؟", "نقل الزبالة من البيت ببلاش؟", AJMAN, "مجانية", (74,)),
    ("كم يستغرق تدقيق منسوب بوابة خارجية؟", "كم يوم ياخذ تدقيق منسوب البوابة الخارجية؟", AJMAN, "يومين عمل", (28,)),
    ("ما المستندات المطلوبة لإصدار رخصة السلامة العامة؟", "شو الأوراق المطلوبة حق رخصة السلامة العامة للبناية؟", AJMAN, "اعتماد إدارة الدفاع المدني", (39,)),
    ("كم رسوم طلب تحديد أرض؟", "أبا أحدد أرضي، كم الرسوم؟", AJMAN, "درهم500", (27,)),
    ("كم رسوم تصريح سحب مياه من البحر؟", "أبا أسحب ماي من البحر، بكم التصريح؟", AJMAN, "لكل نقطة في الشهر", (63,)),
    ("كم رسوم مزاولة نشاط حملات الحج والعمرة؟", "أبا أفتح حملة حج وعمرة، كم الرسوم؟", AWQAF, "10,000", (28, 31)),
    ("كم يستغرق الرد على طلب الاسترحام؟", "قدمت طلب استرحام، كم يوم ياخذ؟", AWQAF, "طلب استرحام7", (59,)),
    ("كم يستغرق طلب زكاة جديد؟", "قدمت على الزكاة أول مرة، كم يوم تاخذ؟", AWQAF, "طلب زكاة جديد/ تجديد", (53,)),
    ("ما النصاب الذي تجب فيه الزكاة؟", "كم لازم يكون عندي عشان تجب علي الزكاة؟", AWQAF, "595", (48,)),
    ("ما رقم الحساب البنكي لزكاة الفطر؟", "شو رقم الحساب مال زكاة الفطر؟", AWQAF, "10244445", (67,)),
    ("كم عدد المصارف الوقفية؟", "كم مصرف وقفي عندكم؟", AWQAF, "مصارف وقفية وهي", (11,)),
    ("ما هي النظارة على الوقف؟", "شو يعني النظارة على الوقف؟", AWQAF, "تكليف من الواقف", (16,)),
    ("ما البلاغات التي تصنف طارئة في المساجد؟", "متى يكون بلاغ المسجد طارئ؟", AWQAF, "انقطاع الكهرباء والماء", (40,)),
]
# Written after the search was last changed, on a guide not searched until then: the fair test. Pages count from 0.
NEW_QUESTIONS: List[Tuple[str, str, str, str, Tuple[int, ...]]] = [
    ("كم رسوم إصدار ملكية بدل فاقد؟", "ضاعت ملكية الأرض، كم رسوم بدل الفاقد؟", FUJAIRAH, "435 درهم", (22,)),
    ("كم رسوم شهادة توصيل خدمات الكهرباء والماء؟", "بكم شهادة توصيل الكهربا والماي؟", FUJAIRAH, "55 درهم", (31,)),
    ("كم رسوم طلب استشارة قانونية؟", "أبا استشارة قانونية، بكم؟", FUJAIRAH, "1005 درهم", (90,)),
    ("كم رسوم تسجيل مركبة غذائية؟", "أبا أسجل سيارة أكل، كم الرسوم؟", FUJAIRAH, "50 درهم", (102,)),
    ("كم رسوم تصريح بيع الوجبات خلال نهار رمضان؟", "أبا أبيع أكل في نهار رمضان، بكم التصريح؟", FUJAIRAH, "1000 درهم", (112,)),
    ("كم يستغرق فحص العسل؟", "كم يوم ياخذ فحص العسل؟", FUJAIRAH, "10 أيام عمل", (146,)),
    ("كم رسوم طلب زيارة موقع؟", "أباكم تزورون الموقع، كم الرسوم؟", FUJAIRAH, "500 درهم", (137,)),
    ("كم رسوم إصدار بطاقة مهندس جديدة؟", "أبا بطاقة مهندس جديدة، بكم؟", FUJAIRAH, "100درهم", (211,)),
    ("كم يستغرق توثيق عقد إيجار سكني؟", "كم ياخذ وقت توثيق عقد إيجار البيت؟", FUJAIRAH, "15 دقيقة", (170,)),
    ("كم رسوم تأمين المشاركة في المناقصة؟", "أبا أشارك في مناقصة، كم التأمين؟", FUJAIRAH, "5000", (96,)),
    ("كم يستغرق طلب شكوى من مستهلك؟", "أنا مستهلك وقدمت شكوى، كم يوم تاخذ؟", FUJAIRAH, "3 ايام", (227,)),
    ("كم رسوم صورة من مخطط الأرض؟", "أبا صورة من مخطط أرضي، بكم؟", FUJAIRAH, "55 درهم", (40,)),
    ("ما هي رسالة إخلاء الطرف؟", "شو يعني رسالة إخلاء طرف؟", FUJAIRAH, "ببراءة المتسبب بالضرر", (239,)),
]
NEW_UNANSWERED = [
    "ما نتيجة مباراة العين أمس؟", "كيف أجدد جواز سفري؟", "كم سعر الذهب اليوم؟", "ما عقوبة التأخر عن العمل؟",
    "كيف أقدم على منحة دراسية؟", "كم تكلفة عملية الليزر للعيون؟", "أين يقع أقرب مركز شرطة؟", "ما موعد عيد الأضحى هذا العام؟",
]
TWO_GUIDES_UNANSWERED = [
    "ما مواعيد قطار الاتحاد؟", "كم سعر تذكرة الحافلة إلى دبي؟", "كيف أسجل ابني في الروضة؟",
    "ما رسوم تجديد الإقامة الذهبية؟", "كم يبلغ راتب التقاعد للمواطن؟", "كيف أحصل على تأشيرة سياحية؟",
    "ما شروط فتح حساب بنكي للقاصر؟", "أين أجد أقرب صيدلية مناوبة؟",
]
UNANSWERED = [
    "كم رسوم تجديد رخصة القيادة؟", "ما شروط الحصول على قرض سكني من برنامج الشيخ زايد للإسكان؟",
    "ما مواعيد زيارة المرضى في المستشفى؟", "كم تبلغ غرامة الوقوف الخاطئ للسيارات؟",
    "ما متطلبات إصدار جواز سفر لمولود جديد؟", "متى تبدأ الإجازة الصيفية للمدارس؟",
    "كيف أستخرج شهادة زواج؟", "ما رسوم تسجيل عقد إيجار شقة؟",
]


# Longer everyday questions, as people write them ('my car is held and I want it released'), on four guides. The right
# passage is any that names the service. The first set was read while the everyday word rules were written.
EVERYDAY_QUESTIONS: List[Tuple[str, str, str, str, Tuple[int, ...]]] = [
    ("كم رسوم طلب فك حجز مركبة؟", "سيارتي محجوزة عند البلدية وأبا أفكها، بكم؟",
     AJMAN, "فك حجز مركبة", ()),
    ("كم رسوم طلب دمج الأراضي؟", "عندي أرضين وأبا أدمجهم، بكم؟",
     AJMAN, "دمج الأراضي", ()),
    ("كم رسوم طلب تغيير مقاول؟", "أبا أبدل المقاول مالي، بكم؟",
     AJMAN, "طلب تغيير مقاول", ()),
    ("كم رسوم طلب إصدار تصريح عمل ليلي في عجمان؟", "نبا نشتغل في الليل في عجمان، بكم التصريح؟",
     AJMAN, "تصريح عمل ليلي", ()),
    ("كم رسوم طلب إضافة طابق؟", "أبا أزيد طابق فوق بيتي، بكم؟",
     AJMAN, "إضافة طابق", ()),
    ("كم رسوم طلب تغيير استعمال الأرض؟", "أبا أغير استعمال أرضي من سكني لتجاري، بكم؟",
     AJMAN, "تغيير استعمال الأرض", ()),
    ("كم رسوم تجديد رخصة بناء؟", "رخصة البناء مالتي خلصت وأبا أجددها، بكم؟",
     AJMAN, "تجديد رخصة بناء", ()),
    ("كم رسوم طلب تجديد عقد سكني في عجمان؟", "أبا أجدد عقد الشقة في عجمان، بكم؟",
     AJMAN, "تجديد عقد سكني", ()),
    ("كم يستغرق تجديد التصاريح اللاسلكية؟", "أبا أجدد تصريح اللاسلكي، كم ياخذ؟",
     TDRA, "تجديد التصاريح اللاسلكية", ()),
    ("كم يستغرق إلغاء التصاريح اللاسلكية؟", "أبا أكنسل تصريح اللاسلكي، كم ياخذ وقت؟",
     TDRA, "إلغاء التصاريح اللاسلكية", ()),
    ("كم رسوم تجديد تسجيل موردي أجهزة الاتصالات؟", "أنا مورد أجهزة اتصالات وأبا أجدد تسجيلي، بكم؟",
     TDRA, "تجديد تسجيل موردي أجهزة الاتصالات", ()),
    ("كم رسوم عدم ممانعة مزاولة نشاط إلكتروني؟", "أبا أفتح نشاط إلكتروني، بكم ورقة عدم الممانعة؟",
     TDRA, "عدم ممانعة مزاولة نشاط", ()),
    ("كم يستغرق إصدار تصريح الإفراج الجمركي لأجهزة الاتصالات؟", "أجهزة الاتصالات مالتي في الجمارك، كم ياخذ تصريح الإفراج؟",
     TDRA, "الإفراج الجمركي لأجهزة الاتصالات", ()),
    ("كم رسوم إصدار شهادة الموطن الضريبي؟", "أبا أطلع شهادة الموطن الضريبي، بكم؟",
     TAX, "شهادات الموطن الضريبي", ()),
    ("كم يستغرق إلغاء التسجيل لضريبة القيمة المضافة؟", "سكرت شركتي وأبا ألغي تسجيل ضريبة القيمة المضافة، كم ياخذ؟",
     TAX, "إلغاء التسجيل لضريبة القيمة المضافة", ()),
    ("كم يستغرق تقسيط الغرامات الإدارية؟", "عليي غرامات ضريبة وأبا أقسطها، كم ياخذ الطلب؟",
     TAX, "تقسيط الغرامات", ()),
    ("كم رسوم تسجيل وكيل ضريبي؟", "أبا أسجل وكيل ضريبي، بكم؟",
     TAX, "تسجيل وكيل ضريبي", ()),
    ("كم يستغرق تعديل السجلات الضريبية؟", "أبا أعدل بياناتي في الضريبة، كم ياخذ؟",
     TAX, "تعديل السجلات الضريبية", ()),
    ("كم رسوم نقل عداد الكهرباء؟", "أبا أنقل عداد الكهربا من مكانه، بكم؟",
     WATER, "نقل عداد", ()),
    ("كم رسوم تركيب عداد بدل العداد المفقود؟", "ضاع العداد وأبا واحد بداله، بكم؟",
     WATER, "بدل العداد المفقود", ()),
    ("كم يستغرق إصدار شهادة براءة الذمة؟", "أبا براءة ذمة من الكهربا، كم ياخذ؟",
     WATER, "براءة الذمة", ()),
    ("كم رسوم تغيير اسم المالك في عداد الكهرباء؟", "اشتريت بيت وأبا أحول الكهربا باسمي، بكم؟",
     WATER, "تغيير اسم المالك", ()),
]
EVERYDAY_UNANSWERED = [
    "أبا أطلع جواز حق ولدي، بكم؟",
    "كم ياخذ توصيل الطلب من المطعم؟",
    "أبا أغير لون سيارتي، بكم؟",
    "أبا أسجل ولدي في المدرسة، كم الرسوم؟",
    "بكم تذكرة الطيارة حق لندن؟",
    "أبا أجدد ليسن السواقة، بكم؟",
    "ضاعت بطاقة البنك، بكم وحدة يديدة؟",
    "أبا أأجر سيارة أسبوع، بكم؟",
    "كم ياخذ علاج الأسنان؟",
    "أبا أحجز ملعب كورة، بكم الساعة؟",
    "كم رسوم تجديد الإقامة؟",
    "كم سعر باقة الإنترنت المنزلي؟",
]
# Written before the last fix (the joined 'وأبا') and scored once after it; nothing was changed for them.
UNSEEN_QUESTIONS: List[Tuple[str, str, str, str, Tuple[int, ...]]] = [
    ("كم رسوم طلب تدقيق حدود أرض؟", "جاري داخل على أرضي وأبا حد يشيك حدودها، بكم؟",
     AJMAN, "تدقيق حدود أرض", ()),
    ("كم رسوم طلب تصديق عقد سكن موظفين جديد؟", "عندي سكن موظفين وأبا أصدق العقد، بكم؟",
     AJMAN, "تصديق عقد سكن موظفين", ()),
    ("كم رسوم طلب إصدار رخصة بناء مبنى قائم؟", "البيت مبني من زمان وأبا رخصة بناء حقه، بكم؟",
     AJMAN, "رخصة بناء مبنى قائم", ()),
    ("كم رسوم طلب رفع فئة مقاول؟", "أنا مقاول وأبا أرفع فئتي، بكم؟",
     AJMAN, "رفع فئة مقاول", ()),
    ("كم رسوم طلب تسجيل عقار؟", "اشتريت بيت وأبا أسجله، بكم؟",
     AJMAN, "تسجيل عقار", ()),
    ("كم رسوم استئجار الأراضي الاستثمارية؟", "أبا أستأجر أرض استثمارية، بكم؟",
     AJMAN, "استئجار الأراضي الاستثمارية", ()),
    ("كم يستغرق تعديل التصاريح اللاسلكية؟", "عندي تصريح لاسلكي وأبا أعدله، كم ياخذ؟",
     TDRA, "تعديل التصاريح اللاسلكية", ()),
    ("كم رسوم إلغاء تسجيل موردي أجهزة الاتصالات؟", "أنا مورد أجهزة اتصالات وأبا ألغي التسجيل، بكم؟",
     TDRA, "إلغاء تسجيل موردي أجهزة الاتصالات", ()),
    ("كم رسوم تجديد اعتماد أجهزة الاتصالات؟", "أبا أجدد اعتماد جهاز اتصالات، بكم؟",
     TDRA, "تجديد اعتماد أجهزة الاتصالات", ()),
    ("كم رسوم تجديد ترخيص المسجلين المعتمدين للنطاقات؟", "أنا مسجل نطاقات معتمد وأبا أجدد الترخيص، بكم؟",
     TDRA, "تجديد ترخيص المسجلين المعتمدين", ()),
    ("كم رسوم إصدار ترخيص مزودي خدمات الثقة؟", "شركتي تقدم خدمات الثقة وأبا ترخيص، بكم؟",
     TDRA, "إصدار ترخيص مزودي خدمات الثقة", ()),
    ("كم يستغرق تسجيل وكالة ضريبية؟", "أبا أسجل وكالة ضريبية، كم ياخذ؟",
     TAX, "تسجيل وكالة ضريبية", ()),
    ("كم يستغرق تسجيل أمين المستودع؟", "أبا أسجل أمين مستودع، كم ياخذ؟",
     TAX, "تسجيل أمين المستودع", ()),
    ("كم يستغرق إلغاء التسجيل للضريبة الانتقائية؟", "ما عاد أبيع سلع انتقائية وأبا ألغي التسجيل، كم ياخذ؟",
     TAX, "إلغاء التسجيل للضريبة الانتقائية", ()),
    ("كم يستغرق طلب إعادة نظر؟", "مب راضي عن قرار الضريبة وأبا تعيدون النظر، كم ياخذ؟",
     TAX, "طلب إعادة نظر", ()),
    ("كم يستغرق طلب الطوابع الرقمية الضريبية؟", "أبا أطلب طوابع رقمية، كم ياخذ؟",
     TAX, "الطوابع الرقمية الضريبية", ()),
    ("كم رسوم الفحص الفني للعداد؟", "أحس العداد يقرا غلط وأبا تفحصونه، بكم؟",
     WATER, "الفحص الفني للعداد", ()),
    ("كم رسوم القطع الدائم للكهرباء؟", "أبا أقطع الكهربا نهائي عن البيت، بكم؟",
     WATER, "القطع الدائم", ()),
    ("كم يستغرق طلب تقسيط المبالغ المستحقة؟", "فاتورتي وايد وأبا أقسطها، كم ياخذ الطلب؟",
     WATER, "تقسيط المبالغ المستحقة", ()),
    ("كم رسوم شهادة خلو الأرض من خدمات الكهرباء والماء؟", "أبا شهادة إن أرضي ما فيها خدمات كهربا وماي، بكم؟",
     WATER, "خلو الأرض", ()),
]
UNSEEN_UNANSWERED = [
    "أبا أصلح تلفوني وأغير الشاشة، بكم؟",
    "عندي موعد في المستشفى وأبا أغيره، كم ياخذ؟",
    "أبا أشتري بيت وأبا قرض، كم الفايدة؟",
    "بكم حلاقة الشعر؟",
    "ولدي مريض وأبا دكتور، بكم الكشفية؟",
    "أبا أحجز فندق وأبا غرفتين، بكم؟",
    "أبا أسافر وأبا تأمين سفر، بكم؟",
    "كم ياخذ الطريق لين العين؟",
]

# (key, name in the report, questions)
GROUPS = (("first", "first three sources", QUESTIONS), ("water", "water and electricity guide", WATER_QUESTIONS),
          ("tax", "tax guide", TAX_QUESTIONS),
          ("two", "municipality and endowments guides", TWO_GUIDES_QUESTIONS), ("new", "Fujairah guide", NEW_QUESTIONS),
          ("everyday", "everyday wording, four guides", EVERYDAY_QUESTIONS),
          ("unseen", "**new questions**", UNSEEN_QUESTIONS))

UNANSWERED_GROUPS = (("first none", UNANSWERED), ("two none", TWO_GUIDES_UNANSWERED), ("new none", NEW_UNANSWERED),
                     ("everyday none", EVERYDAY_UNANSWERED), ("unseen none", UNSEEN_UNANSWERED))


def plain(text: str) -> str:
    return " ".join(fold_text(text).split())


def read_source(data_dir: str, key: str) -> Tuple[bytes, str]:
    """The file and its text, extracted as an upload's is. The web page is first turned into plain text."""
    with open(os.path.join(data_dir, key, SOURCES[key][0]), "rb") as fh:
        raw = fh.read()
    if key != UAE:
        return raw, DocumentExtractor.extract_from_bytes(raw, "doc.pdf")[0]
    page = re.sub(r"(?s)<(script|style).*?</\1>", " ", raw.decode("utf-8"))
    page = re.sub(r"(?i)</(p|div|li|h\d|ul|section)>|<br[^>]*>", "\n\n", page)
    page = html.unescape(re.sub(r"<[^>]+>", " ", page))
    paragraphs = [" ".join(p.split()) for p in page.split("\n\n")]
    return raw, "\n\n".join(p for p in paragraphs if p)


def passages(key: str, text: str) -> List[Tuple[str, set]]:
    """CDM's own passages of a document, each with the guide's page numbers it covers (empty for the others)."""
    squeezed = "".join(_without_contents_table(text).split())  # passages keep the words, not the spacing
    marks = [(m.start(), int(m[1])) for m in re.finditer(r"Page(\d+)of85", squeezed)] if key == TDRA else []
    if key in (WATER, TAX, AJMAN, AWQAF, FUJAIRAH):  # their pages are not numbered in one way: counted as the extraction separates them
        at = 0
        for number, page in enumerate(text.split("\n\n")):
            marks.append((at, number))
            at += len("".join(page.split()))
    out, cursor = [], 0
    for c in DocumentExtractor.chunk_text(text):
        # Located by its end: a passage may begin with its section's name, which is not at that place in the text
        body = "".join(c.content.split())
        tail = body[-50:]
        at = squeezed.find(tail, cursor)
        if at < 0 and "\n" in c.content:  # a passage shorter than the tail: without the name before it
            body = "".join(c.content.split("\n", 1)[1].split())
            tail = body[-50:]
            at = squeezed.find(tail, cursor)
        if at < 0:
            sys.exit(f"Passage {c.chunk_index} of {key} is not in the document's text.")
        cursor, end = at + 1, at + len(tail)
        start = max(0, end - len(body))
        before = [n for at, n in marks if at <= start]
        out.append((c.content, set(before[-1:]) | {n for at, n in marks if start < at < end}))
    return out


def ask(retriever: DocumentKnowledgeRetriever, where: Dict[str, Tuple[str, str, set]], question: str, source: str,
        answer: str, pages: Tuple[int, ...]) -> Tuple[Optional[int], str]:
    """The rank (1-3) of the first right passage, or None; and the first passage found, for the report."""
    found = retriever.retrieve(query=question, top_k=3, tenant_id="check")
    rank = next((i for i, p in enumerate(found, start=1) if is_right(where[p.passage_id], source, answer, pages)), None)
    return rank, found[0].doc_id if found else "nothing"


def is_right(passage: Tuple[str, str, set], source: str, answer: str, pages: Tuple[int, ...]) -> bool:
    key, text, on = passage
    return key == source and plain(answer) in plain(text) and (not pages or bool(on & set(pages)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", default=os.path.join(REPO, "real_data_cache", "uae_gov"))
    parser.add_argument("--download", action="store_true", help="fetch the documents that are missing")
    parser.add_argument("--no-encoder", action="store_true", help="search by words only")
    parser.add_argument("--out", help="write the Markdown report here (default: print it)")
    args = parser.parse_args()

    for key, (name, _, _, url) in SOURCES.items():
        path = os.path.join(args.data_dir, key, name)
        if not os.path.exists(path):
            if not args.download:
                sys.exit(f"{path} is missing; pass --download to fetch it.")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            urllib.request.urlretrieve(url, path)

    where: Dict[str, Tuple[str, str, set]] = {}
    documents, about = [], []
    for key, (_, title, label, url) in SOURCES.items():
        raw, text = read_source(args.data_dir, key)
        cut = passages(key, text)
        for i, (content, pages) in enumerate(cut, start=1):
            where[f"{key}_p{i}"] = (key, content, pages)
        documents.append({"doc_id": key, "title": title, "chunks": [c for c, _ in cut]})
        about.append(f"| [{label}]({url}) | {len(text):,} | {len(cut)} | `{hashlib.sha256(raw).hexdigest()[:16]}...` |")

    # A question no passage can answer by these rules would count against the search unfairly: stop and say so
    for formal, _, source, answer, pages in [q for _, _, asked in GROUPS for q in asked]:
        if not any(is_right(p, source, answer, pages) for p in where.values()):
            sys.exit(f"No passage holds the answer '{answer}' to: {formal}")

    searches: Dict[str, Any] = {"words (the default)": None}
    encoder, _ = load_encoder(args)
    if encoder:
        from cdm.memory.embedder import SemanticMemoryEmbedder
        from cdm.memory.text_encoder import load_text_encoder

        model = load_text_encoder()
        searches["words and meaning (CDM_SEMANTIC_DOC_SEARCH)"] = SemanticMemoryEmbedder(
            language_encoder=model[0], tokenizer=model[1])

    results: Dict[str, Dict[str, Any]] = {}
    for name, embedder in searches.items():
        retriever = DocumentKnowledgeRetriever(embedder=embedder, load_demo_documents=False)
        for d in documents:
            retriever.index_document(d, tenant_id="check")
        results[name] = {f"{group} {style}": [ask(retriever, where, q[i], *q[2:]) for q in asked]
                         for group, _, asked in GROUPS for i, style in enumerate(("formal", "Emirati"))}
        for group, asked_none in UNANSWERED_GROUPS:
            results[name][group] = [not retriever.retrieve(query=q, top_k=3, tenant_id="check") for q in asked_none]
        log(f"  {name}: done")

    lines = [
        "# Real UAE government documents in Arabic: does CDM find the answer?", "",
        "> Generated by `python scripts/uae_government_docs_check.py` from a live run. **The documents are real and official;",
        "> the questions were written for this check**, and the Emirati wording is not yet checked by a native speaker. It",
        "> measures finding the passage that holds the answer, not the wording of an answer and not decisions on cases.", "",
        f"- Date: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %z')}; commit {commit()}; {platform.platform()}; "
        f"Python {platform.python_version()}. No LLM is used.",
        f"- Text encoder for the search by meaning: {short(encoder) if encoder else 'none'}.", "",
        "| Document | characters | passages | SHA-256 |", "|---|---:|---:|---|", *about, "",
        "## Results", "",
        "Each question is asked in formal Arabic and in Emirati. **first**: the first passage holds the answer. **in 3**: one "
        "of the three passages CDM uses does. For a guide the passage must also be on the right service's pages. **no answer**: "
        "questions the documents do not answer, for which the right result is no passage.", "",
        "The search was improved on every group but the last, so their scores flatter it. The **new** questions were written "
        "before the last change and scored after it, on guides the search had been improved on with other questions; the author "
        "of the search wrote them. For the last two groups a passage is right when it names the service.", "",
        "| Search | Questions | formal: first | formal: in 3 | Emirati: first | Emirati: in 3 | no answer: finds nothing |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for name, r in results.items():
        for group, label, asked in GROUPS:
            cells = []
            for style in ("formal", "Emirati"):
                ranks = [rank for rank, _ in r[f"{group} {style}"]]
                cells += [f"{sum(x == 1 for x in ranks)} of {len(asked)}", f"{sum(x is not None for x in ranks)} of {len(asked)}"]
            none = r.get(f"{group} none")
            lines.append(f"| {name} | {label} | " + " | ".join(cells) + f" | {f'{sum(none)} of {len(none)}' if none else ''} |")
    lines += ["", "## Every question", "", "The rank of the first right passage, formal / Emirati; ✗: not in the first three.", "",
              "| Question | Document | " + " | ".join(results) + " |", "|---|---|" + "---|" * len(results)]
    for group, _, asked in GROUPS:
        for i, (formal, emirati, source, _, _) in enumerate(asked):
            cells = [" / ".join(str(r[f"{group} {style}"][i][0] or "✗") for style in ("formal", "Emirati")) for r in results.values()]
            lines.append(f"| {formal}<br>{emirati} | {source} | " + " | ".join(cells) + " |")
    lines += ["", "Questions the documents do not answer:", "", "| Question | " + " | ".join(results) + " |",
              "|---|" + "---|" * len(results)]
    for group, asked_none in UNANSWERED_GROUPS:
        for i, q in enumerate(asked_none):
            lines.append(f"| {q} | " + " | ".join("nothing found" if r[group][i] else "✗ showed a passage" for r in results.values()) + " |")
    text = "\n".join(lines) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        log(f"Wrote {args.out}")
    else:
        sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
