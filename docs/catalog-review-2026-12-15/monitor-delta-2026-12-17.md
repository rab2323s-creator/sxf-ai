# مراجعة فروق مراقبة الأسعار والنماذج في 17 ديسمبر 2026

خط الأساس هو كتالوج 16 ديسمبر بعد PR #398 وتقارير مراجعة 15 و16 ديسمبر. ظل الكتالوج عند 131 سجلًا من 21 مزودًا. تضم قائمة إعادة التحقق في `main` 42 سجلًا متأخرًا، منها 35 مرتفعة الأولوية، ولا حالات حرجة. قارنت المراجعة الإضافات وفروق المصادر فقط. لا تعني تغييرات بصمات الصفحات تأكيد تغيّر تعرفة أو دورة حياة. [خط الأساس](https://github.com/rab2323s-creator/sxf-ai/commit/48dc6884258b709efc62d1ae39229c9b8ac0d0c9) · [مراقبة الأسعار ودورة الحياة](https://github.com/rab2323s-creator/sxf-ai/actions/runs/50062662510) · [تدقيق المصادر](https://github.com/rab2323s-creator/sxf-ai/actions/runs/50067507930) · [سلامة الإنتاج](https://github.com/rab2323s-creator/sxf-ai/actions/runs/50067920783)

## التغييرات المثبتة

- **Cohere Parse 5.0**. وثّقت Cohere سعر API بقيمة 1.50 دولار لكل ألف صفحة. حُفظ كرصْد مؤرخ في 17 ديسمبر لأن تاريخ بدء السعر الأصلي غير مذكور. يستمر المعرف حتى 15 فبراير 2027 وفق إعلان Cohere، وتختلف شروط قنوات النشر الأخرى. يضيف التعديل المقترح رصد السعر ويوقف التسعير على هذا التاريخ وما بعده. يوثق مرجع `/v2/parse` أن المدخلات المباشرة صور فقط. صححنا وصف قدرات النموذج وأثبتنا التغيير في سجل التاريخ مع حفظ الحالة السابقة. [إشعار Cohere](https://docs.cohere.com/docs/deprecations#2026-12-16-parse-50) · [مرجع API](https://docs.cohere.com/v2/reference/parse)
- **Gemini 4 Argon**. بقي تاريخ التحويل إلى Carbon في 15 ديسمبر. حدّدت Google التحويل بالمشاريع القائمة وأكدت أن المشاريع الجديدة لا تستطيع استدعاء Argon. حُدّث مصدر حدث دورة الحياة وبقي توضيح السجل المعتمد ضمن طلب الموافقة. [Google](https://aistudio.google.com/docs/deprecations#gemini-4-deprecated-models)
- **Gemini 3.8 Live وExtended Thinking**. أوصت Google الآن بـGemini Live 1 للهجرة دون إعلان موعد إيقاف للنموذجين. Gemini 4 Live نشط كذلك. في Vertex تمدد موعد `gemini-live-2.5-flash-native-audio` إلى 31 مارس 2027. معرّف Vertex خارج كتالوج SXF الحالي. [Gemini API](https://aistudio.google.com/docs/deprecations#live-api-models) · [Vertex](https://docs.cloud.google.com/gemini/platform/models/model-versions)
- **Seedance 2.0**. فصل BytePlus عمودَي 480p و720p. أكد فحص التبويبين أن أسعار 480p و720p و1080p و4K بقيت 7.00، 7.00، 7.70، 4.00 دولار من دون فيديو مدخل، و4.30، 4.30، 4.70، 2.40 دولار مع فيديو مدخل، لكل مليون رمز خدمة. يقبل المراقب شكل الجدول الجديد ويحفظ اختلاف أسعار الدقات إن ظهر. يبقى تقرير القارئ آليًا مشروطًا لأن قراءة الجدول الظاهر وحده لا تعيّن تبويب الفيديو. [تسعير ModelArk](https://docs.byteplus.com/en/docs/modelark/model-pricing?redirect=1)
- **OpenAI**. تؤكد الوثائق إغلاق واجهة التدريب الذاتي في 15 ديسمبر واستمرار الاستدلال بالنماذج المخصصة حتى إيقاف نموذجها الأساسي. تؤكد صفحة الأسعار أيضًا احتساب الإدخال المخبأ ضمن عتبة السياق الطويل البالغة 272 ألف رمز. السلوك مطبّق بالفعل في سياسة تكلفة SXF. [دورة الحياة](https://developers.openai.com/api/docs/deprecations) · [الأسعار](https://developers.openai.com/api/docs/pricing)

## البنود المعروضة للموافقة

- **Parse 5.1** بسعر دولار لكل ألف صفحة عبر Cohere API. [إعلان الإصدار](https://docs.cohere.com/changelog/parse-v5-1)
- **Gemini Live 1** بتعرفة منفصلة لكل وسيط و**Gemini Live Duplex 1** بسعر 0.09 دولار لدقيقة الصوت أو 0.105 دولار للصوت مع الفيديو، إضافة إلى رموز التفكير. تعرفة الاستعداد معلنة كخدمة مستقبلية. [Live 1](https://aistudio.google.com/docs/pricing#gemini-live-1) · [Duplex](https://aistudio.google.com/docs/pricing#gemini-live-duplex-1)
- **Seedance 2.6 و2.6 Flash**. ظهرت التعرفات بحسب الدقة وتبويب الفيديو للمعرّفين في جدول BytePlus. يلزم استكمال بطاقة النموذج وشروط الإتاحة قبل إدراجهما. [تسعير ModelArk](https://docs.byteplus.com/en/docs/modelark/model-pricing?redirect=1)
- تقييد توضيح تحويل **Gemini 4 Argon** بالمشاريع القائمة. يظل نص اعتماد 15 ديسمبر قابلًا للتحقق كما هو في الأرشيف. [Google](https://aistudio.google.com/docs/deprecations#gemini-4-deprecated-models)

## العروض والفجوات المتبقية

- ما زالت تعرفات Gemini Flash وTTS المعنية تتغير في 1 يناير وفق الجداول المعروفة. عرض FLUX.3.1 Video ينتقل من خصم 50% إلى 25% في 23 ديسمبر وينتهي في 6 يناير. العرض يخص FLUX.3.1 Video وفق صفحة الناشر. [Google](https://aistudio.google.com/docs/pricing) · [Black Forest Labs](https://docs.bfl.ai/quick_start/pricing)
- انخفض عدد المتأخرات في الفرع المقترح من 42 إلى 41 بعد توثيق نطاق Parse 5.0 وسعره ودورة حياته. بقيت 35 حالة مرتفعة الأولوية، ولا حالات حرجة. لم تتوفر أدلة جديدة تكفي لتجديد تواريخ السجلات الـ41 الأخرى. يحتفظ Stable Image Ultra بسعره التاريخي وحجب السعر الجاري ضمن القرار السابق. بقيت إشارات Mistral الست ضمن حالات الإدخال المخبأ المعروفة.
- نقطة الاستئناف هي مراجعة هذا الفرع، ثم استكمال نطاقي وصول Seedance الجديدين والأدلة غير المحسومة في [متابعة 16 ديسمبر](reverification-follow-up.md). لا تتطلب هذه المراجعة أي استدعاء استدلال مدفوع.

## قرار الاعتماد في PR #406

- اعتمد المالك نشر التغييرات والمرشحين الذين اكتملت أدلتهم الرسمية. سُجّل القرار في [أرشيف الاعتماد](../../data/model-candidates/approved-2026-12-17-pr-406.json). يضم الكتالوج المقترح 134 نموذجًا من 21 مزودًا، وتبقى 41 حالة إعادة تحقق متأخرة.
- أُضيف **Gemini Live 1** بتعرفات مكوّنات الوسائط المنشورة، و**Gemini Live Duplex 1** مع فصل تكلفة الاتصال عن رموز التفكير. لا توجد حسبة كاملة للجلسة في SXF، وتعرفة الاستعداد تبقى معلنة لموعد لاحق. [Live 1](https://aistudio.google.com/docs/pricing#gemini-live-1) · [Duplex](https://aistudio.google.com/docs/pricing#gemini-live-duplex-1)
- أُضيف **Parse 5.1** بدولار لكل ألف صفحة من تاريخ الإطلاق. يظهر كخيار صريح للهجرة من 5.0 ويحفظ المرجع القديم ونطاق صور الصفحات. أُدرج نطاق تحويل **Gemini 4 Argon** في سجله التاريخي. [Cohere](https://docs.cohere.com/changelog/parse-v5-1) · [Google](https://aistudio.google.com/docs/deprecations#gemini-4-deprecated-models)
- بقي **Seedance 2.6 و2.6 Flash** في الطابور. أكدت إعادة فحص تبويبي السعر الأرقام والمعرّفين في ModelArk، وتعذر توثيق بطاقة النموذج وشروط الإتاحة اللازمة لنشر سجل كامل لكل منهما. [تسعير ModelArk](https://docs.byteplus.com/en/docs/modelark/model-pricing?redirect=1)
