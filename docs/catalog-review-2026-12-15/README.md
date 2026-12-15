# مراجعة كتالوج SXF وطلب موافقة موحّد في 15 ديسمبر 2026

بدأت المراجعة من [9e390df](https://github.com/rab2323s-creator/sxf-ai/commit/9e390dfe6c1c1dd83549aa256c8ef217f4fa5a7a). يحافظ [طلب الدمج 396](https://github.com/rab2323s-creator/sxf-ai/pull/396) على 113 نموذجًا و21 مزودًا. لم يتغير أي مبلغ منشور. بقيت جميع التغييرات المقترحة أدناه في مرحلة المراجعة.

## نطاق الأدلة

- [سجل المراجعة](catalog.csv) يبيّن لكل نموذج نتيجة فحص السعر وحالة التجديد والحقول المتنازع عليها وروابط الهوية والسعر. [ملف الأدلة](evidence.json) يفصل السجل المخزّن عن الرصد ويعرض الأسماء البديلة والقدرات والوصول وحدود السياق وشروط العقود ومصادر الحقول. القيمة الفارغة تعني غياب الدليل في الحقل. لا يُستنتج سعر أو ترخيص أو دعم لقدرة من غياب القيمة.
- أمكن العثور على ذكر للاسم أو المعرّف في وثائق مرتبطة بـ110 نماذج. وجود الاسم أو تطابق مبلغ ضمن نطاق محدد لا يثبت سائر المواصفات. فُحصت 27 تسعيرة ضمن النطاق الذي يدعمه كل فاحص وتطابقت قيمها. تشير الحالات الأخرى إلى تغطية محدودة أو عقد مشروط أو هوية فقط أو غياب إثبات رقمي كافٍ. لم تُجدَّد تواريخ تلك النماذج لمجرد استجابة الرابط.
- [بطاقات الإصدارات الـ45](releases.md) توضح ما يمكن ربطه بسجل موجود وما يتطلب عقدًا مستقلًا أو مراجعة الترخيص. [جرد المستهلكين](consumers.csv) يحصر 325 ملفًا بمرجع مباشر أو مبلغ ظاهر عند المسح النصي. يشمل أمثلة وأبحاثًا تاريخية. لا يُعدّ عدّ مبالغ الدولار تحققًا دلاليًا من كل عبارة تحريرية.
- فحص المراقبة المحلي الأخير قرأ 58 وثيقة و13 مصدرًا لدورة الحياة. بقي تغيّر بصمتين في [Meta](https://ai.meta.com/llama/get-started/) و[Claude Mythos 5.1](https://platform.claude.com/docs/en/models/mythos-5-1/overview) قيد المراجعة. سجّل فحص الاكتشاف الخارجي 5 اختلافات تتعلق بنماذج Google، ولم يُستخدم أي منها لتسعير خدمة أصلية.

## السجلات الأربعة المصرّح بتحديثها

الدولار لكل مليون توكن بترتيب الإدخال ثم قراءة المخبأ ثم الإخراج، ما لم يُذكر غير ذلك.

| السجل | الدليل والنتيجة |
|---|---|
| deepseek-flash | [السجل الرسمي](https://api-docs.deepseek.com/updates/) يثبت تغيير نسخة 14 ديسمبر إلى DeepSeek-V4.1-Flash-1214 على المعرف القائم. أضيف استدعاء الأدوات. [الذروة](https://api-docs.deepseek.com/quick_start/pricing/) 0.30 / 0.006 / 1.20 وخارجها 0.15 / 0.003 / 0.60. |
| deepseek-v4-pro | [الذروة](https://api-docs.deepseek.com/quick_start/pricing/) 1.32 / 0.044 / 3.96 وخارجها 0.66 / 0.022 / 1.98. يتطلب كلا سجلي DeepSeek توزيعًا زمنيًا، فلا تُفترض لهما تعرفة ثابتة. |
| gemini-3.1-pro-preview | [حدود الإدخال والإخراج](https://aistudio.google.com/docs/models/gemini-3.1-pro-preview) 1,048,576 و65,536. [السعر](https://aistudio.google.com/docs/pricing#gemini-3.1-pro-preview) 2 و12 حتى 200 ألف توكن ثم 4 و18. إضافة حقل المخبأ تخضع للموافقة أدناه. |
| shieldstral-1.0 | [بطاقة المزود](https://docs.mistral.ai/models/shieldstral-1-0) و[الأوزان](https://huggingface.co/mistralai/Shieldstral-1.0-3B) تثبتان نموذج تصنيف مفتوح الأوزان بترخيص Apache 2.0. لا توجد تسعيرة استضافة عامة معتمدة. |

تغيرت حالة التجديد من 57 متأخرًا إلى 53، منها 45 لخدمات مدفوعة حالية. بقي 60 ضمن المدة ولا يوجد استحقاق في يوم الفحص أو تأخر لفئة المعاينة. الفرق بين 53 و54 في تقرير المراقبة سببه بند إضافي في فحص مدد الأسعار.

## القرار المطلوب دفعة واحدة

المطلوب موافقة واحدة على إدراج الهويات والعقود المبينة أدناه في مسار النشر بعد اكتمال شروط كل سجل. لا تتضمن الموافقة المقترحة إسقاط التحقق أو ملء تاريخ سريان مجهول أو إطلاق مرشحي القسم المعلّق. [قائمة المراجعة](../../data/model-candidates/queue.json) تتضمن 27 بندًا بينها 18 هوية مقترحة بما فيها Argon التاريخي، وتسعة بنود تخص سجلات قائمة. تحتوي على الأرقام والفئات وروابط الأدلة وأوقات الرصد. تبقى حالات المراجعة معلّقة.

### الهويات والأسعار المقترحة

| الهوية والمصدر | العقد المقترح وحدوده |
|---|---|
| [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra.md) و[GPT-6.2 Astra](https://developers.openai.com/api/docs/models/gpt-6.2-astra.md) | لكل منهما 8 / 0.40 / 40 ثم 16 / 0.80 / 60. كتابة 30 دقيقة و12 ساعة 10 و20 ثم 20 و40. |
| [GPT-6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol.md) | 2 / 0.10 / 10 ثم 4 / 0.20 / 15. الكتابة 2.50 و5 ثم 5 و10. |
| [GPT-6.1 Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra.md) | 1 / 0.05 / 5 ثم 2 / 0.10 / 7.50. الكتابة 1.25 و2.50 ثم 2.50 و5. |
| [Claude Fable 5.2](https://platform.claude.com/docs/en/models/fable-5-2/overview) و[Mythos 5.2](https://platform.claude.com/docs/en/models/mythos-5-2/overview) | [التعرفة](https://platform.claude.com/docs/en/about-claude/pricing) 8 / 0.20 / 40. الكتابة 5 دقائق وساعة 10 و16. السياق مليون والإخراج 128 ألفًا. تقييد إتاحة Mythos وعدم اقتراحه تلقائيًا. |
| [Gemini 4 Carbon](https://aistudio.google.com/docs/pricing#gemini-4-carbon) | 4 / 0.20 / 20 من 1 ديسمبر، مع إبقاء 2 / 0.10 / 10 حتى نهاية نوفمبر. |
| [Gemini 4 Argon](https://aistudio.google.com/docs/pricing#gemini-4-argon) | سجل تاريخي فقط. تعرفة Carbon نفسها حتى 14 ديسمبر. توثيق التحويل في 15 ديسمبر إلى Carbon دون تغيير اختيار محفوظ. |
| [Gemini 4 Neon](https://aistudio.google.com/docs/pricing#gemini-4-neon) و[Hydrogen](https://aistudio.google.com/docs/pricing#gemini-4-hydrogen) | Neon بقيم 3 / 0.15 / 15 وHydrogen بقيم 1.50 / 0.075 / 7.50. المخبأ ضمني. تفصل البطاقات بين الإخراج المتزامن 65,536 والإخراج الطويل ضمن نافذة 1,048,576. |
| [Gemini 4 Live](https://aistudio.google.com/docs/pricing#gemini-4-live) | مدخلات النص والصوت والصورة أو الفيديو 0.75 و3 و1. مخرجات النص والصوت 4.50 و12. |
| [Nano Banana 3](https://aistudio.google.com/docs/pricing#gemini-nano-banana-3) | إدخال النص والصورة والفيديو 1.50 وإخراج النص والتفكير 7.50 وإخراج الصور 30. لا اعتماد لسعر موحّد لكل صورة. |
| [Gemini 4 Live Translate](https://aistudio.google.com/docs/pricing#gemini-4-live-translate) | إدخال الصوت 3.50 وإخراجه 21. |
| [Gemini Transcribe 1](https://aistudio.google.com/docs/pricing#gemini-transcribe-1) و[Live 1](https://aistudio.google.com/docs/pricing#gemini-transcribe-live-1) | الصوت الداخل والنص الخارج 1.25 و7.50 للتسجيل و2.50 و15 للبث. أرقام الدقائق تقديرات مرتبطة بكثافة الكلام. |
| [GLM-5.4](https://docs.z.ai/guides/llm/glm-5.4.md) | [سعر Z.ai](https://docs.z.ai/guides/overview/pricing.md) 1.40 / 0.26 / 4.40. مجانية التخزين مؤقتة. يظل التقدير معطّلًا حتى ضبط الحدود الدقيقة. |
| [Nova 2 Sonic](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-2-sonic.html) | في us-east-1 لكل ألف توكن، الصوت 0.003 إدخال و0.012 إخراج، والنص 0.00033 و0.00275. تتطلب توصية الصوت حسم التعارض مع جدول الوسائط في بطاقة AWS. |
| [Nova Multimodal Embeddings](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-amazon-nova-multimodal-embeddings.html) | في us-east-1، 0.00014 لثانية الصوت و0.0007 لثانية الفيديو و0.0006 لصورة مستند و0.00006 لصورة عادية و0.000135 لألف توكن نصي. فئة Batch منفصلة. |

يطبق [OpenAI](https://developers.openai.com/api/docs/pricing.md) الشريحة الثانية على كامل الطلب عند تجاوز 272,000 توكن إدخال. لا يُستنتج دعم Flex لمجرد توفر Batch أو Fast. جرت مطابقة جميع أبعاد Amazon الأربعة عشر مع [عرض AWS الإقليمي المؤرشف](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/20261129014822/us-east-1/index.json) بسريان 1 نوفمبر 2026. تاريخ رصد الوثائق الحالية هو 15 ديسمبر، ولا يغيّر ذلك بدايات الفترات الأصلية.

### تغييرات السجلات القائمة

- إضافة قراءة المخبأ لـ[Gemini 3.1 Pro Preview](https://aistudio.google.com/docs/caching) بقيمتي 0.20 و0.40 عند حد 200 ألف، بحد أدنى 4,096. لا تُضاف تكلفة التخزين دون تحديد الساعات.
- إضافة أبعاد [Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview) عند حد 100 ألف. القراءة 0.01 ثم 0.05، والكتابة لخمس دقائق 0.125 ثم 0.625 ولساعة 0.20 ثم 1. الحد الأدنى للمقدمة 512 توكن. يُفصل عقد الاستدلال الأمريكي عن العالمي.
- إضافة [دعم PDF](https://platform.claude.com/docs/en/build-with-claude/pdf-support.md) إلى Sonnet 5.5 وHaiku 5.5 وOpus 5.5 وFable 5.1، و[استخدام الأدوات](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview) إلى Opus 5.5 عند استكمال فحص الهوية.
- إغلاق بند [GPT-5.6 Sol](https://developers.openai.com/api/docs/pricing.md) كتطابق للمبلغ الحالي 5 / 0.50 / 30 من 8 ديسمبر مع الإبقاء على فجوة 1–7 ديسمبر دون تسعير. يبقى السعر السابق 4 / 0.40 / 20 حتى 30 نوفمبر.
- إضافة رصد 12 ساعة في [تعرفة OpenAI](https://developers.openai.com/api/docs/pricing.md) على مستوى كل شريحة، بعد اختبار دعم العقد. Astra 6 بقيمتي 25 و50، وSol 6 وSol 6.1 وTerra 5.6 بقيمتي 5 و10، وLuna 6 بقيمتي 0.25 و0.50 وLuna 5.6 بقيمتي 0.50 و1.
- إضافة رصد [GLM-5.3](https://docs.z.ai/guides/overview/pricing.md) بقيم 1.40 / 0.26 / 4.40 من المزود الأصلي فقط. لا تعميم للخصم المؤقت على التخزين.

### ما يبقى معلّقًا

لا تُنشر التغييرات التالية بموجب الموافقة المقترحة. راجع عمود نتيجة السعر في [ملف السجلات](catalog.csv) لكل معرّف.

- [Qwen3 Coder Next](https://www.alibabacloud.com/help/en/model-studio/qwen3-coder-next) يعيد المستخدم إلى دليل عام. لا نربط سعر منطقة بأخرى. ظهر لـ[Qwen3.8 Max](https://www.alibabacloud.com/help/en/model-studio/qwen3-8-max) مبلغ 1.65 / 0.206 / 4.951 في جدول إقليمي، ولا تكفي القراءة لإثبات نطاق عالمي.
- لم يُعثر على الصفين المطابقين في جدول Standard لـGPT-5.6 Cyber وGPT Rosalind Research. كذلك لا يظهر معرّف Grok Voice Think Fast 2.0 بوضوح في المصدر الحالي. ظلت أبعاد التسعير المتنازع عليها في 13 سجلًا محجوبة وفق تواريخ المراجعة.
- لا تسرد [Stability AI](https://docs.stability.ai/pricing) سعر Stable Image Ultra في الجدول الحالي. تعادل قيمة الرصيد 0.01 دولار، ولا تثبت بمفردها عدد الأرصدة لكل صورة. السعر المحفوظ 0.08 يتطلب إعادة إثبات. لم يُستبدل بصفر. مصدر [Voxtral القديم](https://docs.mistral.ai/llms/models/voxtral-mini-transcribe-realtime-26-02/llms.txt) يثبت الإيقاف التدريجي في 31 أكتوبر، و[النسخة 3](https://docs.mistral.ai/llms/models/voxtral-mini-transcribe-realtime-3-0/llms.txt) معاينة بمعرّف مستقل و0.008 للدقيقة.
- [MiniMax M3](https://platform.minimax.io/docs/pricing/overview?tab=api-enterprise) ضمن النماذج القديمة. تُظهر الصفحة خصمًا بنسبة 50% إلى 0.30 / 0.06 / 1.20 ثم 0.60 / 0.12 / 2.40 بعد 512k، مع ضرورة تأكيد الفئة والحد الأعلى. أسعار إطلاق [Kimi K3](https://www.kimi.com/en/blog/kimi-k3) وفوترة Cohere للحوسبة لا تثبتان بالضرورة سعر التوكن الحالي لخدمة بعينها.
- يطابق [Deepgram](https://deepgram.com/pricing) سعر التسجيل 0.0043 للدقيقة لـNova-3، مع فصل البث 0.0048 وFlux الإنجليزي 0.0065 الترويجي. جداول [Kling](https://kling.ai/dev/pricing?scrollTo=video-package) بالوحدات و[Seedance](https://docs.byteplus.com/en/docs/modelark/model-pricing?redirect=1) بحسب الدقة. أسعار البداية لدى [BFL](https://docs.bfl.ai/quick_start/pricing) ومبالغ خطط ElevenLabs لا تمثل تسعيرًا موحدًا لكل استخدام.
