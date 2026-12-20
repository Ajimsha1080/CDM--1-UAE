"""Make the Excel file in which a native Emirati speaker checks CDM's Emirati wording.

Everything in it comes from what CDM and its checks use: the word list in cdm/language.py, the questions of
uae_government_docs_check.py, the messages of arabic_llm_check.py and arabic_learning_check.py, and the guest complaints
below, written for the hotel trial. Run it again after changing any of them; it never overwrites a file, which may have
been filled in.

    python scripts/make_emirati_review_file.py --out trial/emirati_check.xlsx    # needs: pip install openpyxl
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.insert(1, os.path.abspath(os.path.dirname(__file__)))

from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402

from arabic_learning_check import DECLINE, EMIRATI as LEARNING, EMIRATI_ITEMS, INFO, REFUND  # noqa: E402
from arabic_llm_check import EMIRATI as MESSAGES  # noqa: E402
from cdm.language import EMIRATI_TO_FORMAL  # noqa: E402
from uae_government_docs_check import GROUPS  # noqa: E402

# (Emirati guest complaint, what it is meant to say in formal Arabic)
COMPLAINTS = [
    ("المكيف مب شغال من أمس وكلمت الاستقبال مرتين وما حد يا.", "المكيف لا يعمل منذ أمس، وأبلغت الاستقبال مرتين ولم يأتِ أحد."),
    ("الغرفة مب نظيفة والفوط وصخة، شو هالخدمة؟", "الغرفة غير نظيفة والمناشف متسخة، ما هذه الخدمة؟"),
    ("حجزت غرفة على البحر وعطوني غرفة على الباركنات.", "حجزت غرفة مطلة على البحر وأعطوني غرفة مطلة على المواقف."),
    ("خصموا مني مرتين، أبا فلوسي ترد.", "خصموا المبلغ مني مرتين، أريد استرداد نقودي."),
    ("ولدي طاح في المسبح وانجرحت ريله وما كان في منقذ.", "سقط ابني في المسبح وجُرحت رجله ولم يكن هناك منقذ."),
    ("الموظف رمسني بطريقة مب زينة جدام الناس.", "تحدث معي الموظف بطريقة غير لائقة أمام الناس."),
    ("الواي فاي وايد بطيء وأنا ياي هني شغل.", "الإنترنت بطيء جداً وأنا هنا في رحلة عمل."),
    ("الحشرة من الغرفة اللي صوبنا ما خلتنا نرقد طول الليل.", "الضوضاء من الغرفة المجاورة لم تدعنا ننام طوال الليل."),
    ("ريوقكم بارد وما فيه شي زين، بس الموظفين ما قصروا.", "الفطور عندكم بارد وليس فيه شيء جيد، لكن الموظفين لم يقصّروا."),
    ("شنطتي اختفت من اللوبي، إذا ما حصلتوها بتصل بالشرطة.", "اختفت حقيبتي من البهو، وإن لم تجدوها فسأتصل بالشرطة."),
    ("نطرنا ساعتين لين عطونا المفتاح، مع إن حجزنا مأكد.", "انتظرنا ساعتين حتى أعطونا المفتاح، مع أن حجزنا مؤكد."),
    ("كل شي تمام، بس لو تزيدون المخاد بيكون أحسن.", "كل شيء جيد، لكن سيكون أفضل لو زدتم الوسائد."),
]
MEANS = {REFUND: "العميل يطلب استرداد المبلغ والمنتج فيه عيب", DECLINE: "العميل يطلب استرداد المبلغ والمنتج سليم",
         INFO: "الطلب غير واضح أو ينقصه معلومات"}
SAID = {"yes": "نعم", "no": "لا", "unknown": "لم يُذكر", None: "غير واضح"}

FONT = "Arial"
HEAD = PatternFill("solid", fgColor="1F4E5F")
FILL_IN = PatternFill("solid", fgColor="FFF8D6")
EXAMPLE = PatternFill("solid", fgColor="E7E6E6")
LINE = Border(bottom=Side(style="thin", color="D0D0D0"))
CHOICES = '"صح,غلط,مب متأكد"'
HEADINGS = ["#", "الجملة الإماراتية\nEmirati wording", "المعنى المقصود\nIntended meaning", "هل هي إماراتية طبيعية؟\nNatural Emirati",
            "هل المعنى صحيح؟\nMeaning right", "الصياغة الأفضل\nBetter wording", "ملاحظات\nNotes"]


def sheet(book: Workbook, title: str, rows: list, example: tuple) -> None:
    ws = book.create_sheet(title)
    ws.sheet_view.rightToLeft = True
    ws.append(HEADINGS)
    ws.append(["مثال", *example])
    for i, (said, means) in enumerate(rows, 1):
        ws.append([i, said, means])
    for column, width in zip("ABCDEFG", (7, 52, 48, 20, 18, 44, 30)):
        ws.column_dimensions[column].width = width
    for r, row in enumerate(ws.iter_rows(min_row=1, max_row=len(rows) + 2, max_col=7), 1):
        for c, cell in enumerate(row, 1):
            cell.font = Font(name=FONT, size=12, bold=r == 1, italic=r == 2, color="FFFFFF" if r == 1 else "000000")
            cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center" if r == 1 or c in (1, 4, 5) else "right",
                                       readingOrder=2)
            cell.border = LINE
            cell.fill = HEAD if r == 1 else EXAMPLE if r == 2 else FILL_IN if c >= 4 else PatternFill()
        longest = max(len(str(row[1].value or "")) / 46, len(str(row[2].value or "")) / 42)
        ws.row_dimensions[r].height = 36 if r == 1 else 20 * (int(longest) + 1) + 6
    check = DataValidation(type="list", formula1=CHOICES, allow_blank=True, showErrorMessage=True,
                           errorTitle="اختر من القائمة", error="صح / غلط / مب متأكد")
    ws.add_data_validation(check)
    check.add(f"D3:E{len(rows) + 2}")
    ws.freeze_panes = "C2"
    ws.print_title_rows = "1:1"
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, help="the .xlsx file to write; it must not exist yet")
    args = parser.parse_args()
    if os.path.exists(args.out):
        sys.exit(f"{args.out} already exists and may hold a reviewer's answers; choose another name.")

    questions = [(emirati, formal) for _, _, asked in GROUPS for formal, emirati, *_ in asked]
    messages = [(text, f"يطلب استرداد المبلغ: {SAID[refund]}؛ يوجد عيب أو مشكلة: {SAID[problem]}؛ لديه إثبات: {SAID[proof]}")
                for text, refund, problem, proof, _ in MESSAGES]
    messages += [(line.format(item=EMIRATI_ITEMS[i % len(EMIRATI_ITEMS)]), MEANS[kind])
                 for kind in (REFUND, DECLINE, INFO) for i, line in enumerate(LEARNING[kind])]
    parts = [
        ("شكاوى النزلاء", "Guest complaints", COMPLAINTS,
         ("الأكل يانا بارد عقب ساعة.", "وصلنا الطعام بارداً بعد ساعة.", "صح", "صح", "", "")),
        ("كلمات", "Words", list(EMIRATI_TO_FORMAL.items()), ("باجر", "أمس", "صح", "غلط", "غداً", "باجر = غداً")),
        ("رسائل العملاء", "Customer messages", messages,
         ("أريد فلوسي ترد لو سمحت.", "يطلب استرداد المبلغ", "غلط", "صح", "أبا فلوسي ترد لو سمحت.", "أريد = فصحى")),
        ("أسئلة حكومية", "Government questions", questions,
         ("كم رسوم تجديد الملكية؟", "ما رسوم تجديد ملكية المركبة؟", "صح", "صح", "", "")),
    ]
    book = Workbook()
    info = book.active
    info.title = "ابدأ هنا Start"
    info.sheet_view.rightToLeft = True
    total = sum(len(rows) for _, _, rows, _ in parts)
    lines = [
        ("مراجعة اللهجة الإماراتية", "Emirati wording check"),
        ("كُتبت هذه الجمل لاختبار برنامج يقرأ رسائل العملاء، ولم يراجعها أحد من أهل الإمارات بعد.",
         "These sentences test a program that reads customer messages. No Emirati speaker has checked them yet."),
        ("املأ الخانات الصفراء فقط. في العمودين D و E اختر: صح، غلط، مب متأكد.",
         "Fill in the yellow cells only. In columns D and E choose: صح (right), غلط (wrong), مب متأكد (not sure)."),
        ("إذا اخترت «غلط»، اكتب كيف يقولها أهل الإمارات في عمود «الصياغة الأفضل». في ورقة «كلمات» اكتب المعنى الفصيح الصحيح.",
         "If you choose غلط, write what an Emirati would say under 'Better wording'. On the Words sheet, write the right formal meaning."),
        ("الصف الرمادي في كل ورقة مثال فقط.", "The grey row on each sheet is only an example."),
        ("لا تكتب اسمك أو أي بيانات شخصية لأي عميل.", "Do not write your name or any customer's personal details."),
        (f"المجموع: {total} جملة وكلمة. ابدأ بالأوراق حسب الترتيب، فالأولى هي الأهم.",
         f"{total} sentences and words in all. Work through the sheets in order: the first matters most."),
    ]
    for ar, en in lines:
        info.append([ar, en])
    info.append([])
    for ar, en, rows, _ in parts:
        info.append([f"ورقة «{ar}»: {len(rows)}", f"Sheet '{ar}' ({en}): {len(rows)}"])
    info.column_dimensions["A"].width = info.column_dimensions["B"].width = 70
    for r, (a, b) in enumerate(info.iter_rows(min_row=1, max_row=info.max_row, max_col=2), 1):
        for cell, order, side in ((a, 2, "right"), (b, 1, "left")):
            cell.font = Font(name=FONT, size=16 if r == 1 else 12, bold=r == 1)
            cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal=side, readingOrder=order)
        info.row_dimensions[r].height = 30 if r == 1 else 38
    for ar, _, rows, example in parts:
        sheet(book, ar, rows, example)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    book.save(args.out)
    print(f"Wrote {args.out}: {total} rows to check")


if __name__ == "__main__":
    main()
