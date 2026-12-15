# تنفيذ قرار 15 ديسمبر 2026

يظل [طلب المراجعة الأصلي](https://github.com/rab2323s-creator/sxf-ai/blob/d09c413a69b293016508c92ffa644431bdf1a6be/docs/catalog-review-2026-12-15/README.md) سجلًا لما عُرض قبل الموافقة. يقتصر [أرشيف التنفيذ](../../data/model-candidates/approved-2026-12-15.json) على البنود الواردة في قسم القرار. ينطبق شرط اجتياز الاختبارات قبل الدمج على المجموعة كلها. يفصل الأرشيف بين وقت رصد المصدر وتواريخ سريان الأسعار. لا يُعد تاريخ التحقق بداية لفترة فوترة.

## نتيجة المراجعة

- زاد عدد السجلات من 113 إلى 129 لدى 21 مزوّدًا. أضيفت 15 هوية حالية وسجل تاريخي واحد. يتضمن الأرشيف بيانات 24 بندًا من الطابور وسبعة قرارات تخص حقول تسعير إضافية. يتضمن [سجل التاريخ](../../data/model-history.json) 28 حدثًا جديدًا بعد الدفعة الأولى. بقي سجل GPT-5.6 Sol مطابقًا بدون إضافة حدث مكرر أو ملء فجوة 1–7 ديسمبر.
- أثبت [OpenAI](https://developers.openai.com/api/docs/pricing.md) أسعار GPT-6.2 Astra وSol وGPT-6.3 Astra وGPT-6.1 Terra. تُحسب الشريحة الطويلة على الطلب كله بعد 272 ألف توكن إدخال. أضيفت كتابة 12 ساعة للمعرّفات الستة المحددة في القرار مع حجبها قبل يوم الرصد. أرقام الدفعة بالترتيب في [جدول القرار](README.md).
- أضيف [Fable وMythos 5.2](https://platform.claude.com/docs/en/about-claude/pricing.md) مع [حد مقدمة 512 توكن](https://platform.claude.com/docs/en/build-with-claude/prompt-caching.md). يُستبعد Mythos من الترشيح التلقائي. أضيفت شرائح Haiku 5.5 العالمية والأمريكية مع إبقاء الرصد السابق. [دعم PDF](https://platform.claude.com/docs/en/build-with-claude/pdf-support.md) موثق لأربعة سجلات و[الأدوات](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview) لـ Opus 5.5.
- أضيفت [تعرفات Google](https://aistudio.google.com/docs/pricing) لـ Carbon وArgon وNeon وHydrogen والمخبأ لـ Gemini 3.1 Pro Preview. السعر السابق لـ Carbon وArgon محفوظ في الأدلة وملاحظات السجل حتى 30 نوفمبر. لا تُحسب فترة مجهولة البداية. تنتهي فترة Argon المؤكدة في 14 ديسمبر، ويُعرض التحويل إلى Carbon دون استبدال الهوية. يتطلب Live وLive Translate وNano Banana 3 وTranscribe 1 وTranscribe Live 1 عدادات منفصلة للوسائط. الأبعاد المفردة لا تمثل كامل تكلفة جلسة متعددة الوسائط.
- أضيف [سعر GLM-5.3](https://docs.z.ai/guides/overview/pricing.md) مع إبقاء حدود السياق والإخراج غير المثبتة فارغة. يبقى السعر متاحًا للمراجعة دون افتراض قابلية تنفيذ حمل بعينه.

- أكدت [بطاقة AWS](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-amazon-nova-multimodal-embeddings.html) دعم الصوت والنص والصور والفيديو في Nova Multimodal Embeddings عبر StartAsyncInvoke. تطابقت بنود [عرض ديسمبر](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/20261211204013/us-east-1/index.json) العشرة مع عرض نوفمبر. أتيح احتساب أبعاد Standard الخمسة في us-east-1 فقط. تبقى فئة Batch منفصلة في الأدلة.

## البنود المفتوحة

تحتفظ [قائمة الانتظار](../../data/model-candidates/queue.json) بتعارض وسائط Nova 2 Sonic، ومشكلة مصدر Qwen3 Coder Next خارج نطاق القرار، وحدود GLM-5.4 غير المحسومة. يظل [جرد الأدلة](catalog.csv) مرجعًا للحالات غير المثبتة وقت الفحص الأول. حالة التجديد بعد التنفيذ في [الطابور المؤرّخ](../../data/model-reverification.json) هي 86 ضمن المهلة و43 متأخرًا، بينها 36 حالة مرتفعة الأولوية، ولا يوجد استحقاق اليوم أو تأخر حرج. لم يُستخدم نجاح جلب الوثيقة لتجديد التاريخ. يتطلب تغير بصمة الوثيقة تحديد الحقل المتغير قبل أي نشر لاحق.
