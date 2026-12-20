# Answers from real UAE government guides

Written by `scripts/uae_government_answers_check.py`; do not edit by hand.

8 official documents uploaded through the API, then asked about in chat. LLM: `claude-haiku-5-5`. An
answer is right when the value printed in the guide is in it. The Emirati questions were written by the author
of the script, not by a native speaker. An LLM words things differently each time: expect a few answers to change.

| Questions | Formal Arabic | Everyday Emirati |
|---|---|---|
| first set (used) | 12 of 13 | 13 of 13 |
| second set (used) | 11 of 12 | 11 of 12 |
| third set (used) | 12 of 12 | 10 of 12 |
| fourth set (used) | 10 of 10 | 9 of 10 |
| fifth set (used) | 12 of 12 | 9 of 12 |
| last set (not seen before) | 7 of 8 | 5 of 8 |

- Missed: 13 of 134. Of these, 2 give a number (read them below: it may be another service's); the others do not.
- Questions no guide answers: 16 of 16 got no number.
- Answers that show CDM's internal words: 0 of 150.

## Every missed question

| Set | Question | In the guide | Answer |
|---|---|---|---|
| first set (used) | كم رسوم شهادة توصيل خدمات الكهرباء والماء؟ | 55 | وفقاً لدليل خدمات شركة الاتحاد للماء والكهرباء، تبلغ رسوم خدمة الكهرباء 300 درهم لكل KVA. لا تحدد الوثائق المتاحة رسوماً لشهادة التوصيل نفسها، ولا تحدد رسوم خدمة المياه بوضوح. |
| second set (used) | كم يستغرق تمديد حجز اسم اقتصادي؟ | ساعتين | متوسط زمن إنجاز خدمة طلب تمديد حجز اسم اقتصادي في بلدية الفجيرة هو ساعتان، وذلك وفقًا لدليل خدمات بلدية الفجيرة. |
| second set (used) | أبا أمدد حجز الاسم التجاري، كم ياخذ وقت؟ | ساعتين | لا تجيب الوثائق المتاحة عن المدة التي يستغرقها حجز الاسم التجاري. |
| third set (used) | أبا أكنسل رخصتي التجارية في الفجيرة، بكم؟ | 535 | لا تجيب الوثائق المتاحة عن رسوم إلغاء الرخصة التجارية في الفجيرة. |
| third set (used) | بكم فحص خلطة الكونكريت في الفجيرة؟ | 1000 | يُطلب فحص خلطة الخرسانة في بلدية الفجيرة إلكترونياً عبر برنامج الخدمات الإلكتروني، مع إرفاق المستندات المطلوبة وإتمام الدفع إلكترونياً، ثم إرسال العينات إلى مختبر مواد البناء، وتُستلم شهادة الفحص. المصدر: دليل خدمات بلدية الفجيرة. |
| fourth set (used) | أبا أبدل أرضي بأرض ثانية في الفجيرة، بكم؟ | 505 | لم أجد في المستندات المتاحة معلومات تجيب عن هذا السؤال. |
| fifth set (used) | عندي شركة رش حشرات في الفجيرة وأبا أعتمد العقود، بكم؟ | 100 | لم أجد في المستندات المتاحة معلومات تجيب عن هذا السؤال. |
| fifth set (used) | أبا أورد أكل للمحلات في الفجيرة، بكم الشهادة الصحية؟ | 50 | رسوم الشهادة الصحية للمنشآت الغذائية في بلدية الفجيرة 500 درهم، وذلك وفقاً لدليل خدمات بلدية الفجيرة. |
| fifth set (used) | ضاع عني عقد الإيجار في الفجيرة، بكم أطلع بداله؟ | 55 | لم أجد في المستندات المتاحة معلومات تجيب عن هذا السؤال. |
| last set (not seen before) | كم رسوم مستندات المشاركة في مزايدة شراء المواد القابلة لإعادة التدوير في الفجيرة؟ | 100 | وفقاً لدليل خدمات بلدية الفجيرة، لا توجد وثائق مطلوبة لخدمة طلب مستندات المشاركة في مزايدة شراء المواد القابلة لإعادة التدوير. |
| last set (not seen before) | حجزت اسم تجاري وأبا أغيره في الفجيرة، بكم؟ | 2000 | لم أجد في المستندات المتاحة معلومات تجيب عن هذا السؤال. |
| last set (not seen before) | عندي شقق وأبا أسجلها وحدات في الفجيرة، بكم الوحدة؟ | 20 | لم أجد في المستندات المتاحة معلومات تجيب عن هذا السؤال. |
| last set (not seen before) | أبا فحص خدمات البناية التحتية في الفجيرة، بكم؟ | 500 | المستندات المتاحة لا تجيب عن رسوم خدمات البنية التحتية في الفجيرة. |
