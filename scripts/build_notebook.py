"""Generate a readable Colab notebook from the five course steps."""
import json
from pathlib import Path

cells=[]
def markdown(text):cells.append({'cell_type':'markdown','metadata':{},'source':text.splitlines(keepends=True)})
def code(text):cells.append({'cell_type':'code','metadata':{},'source':text.splitlines(keepends=True),'execution_count':None,'outputs':[]})

markdown('''# فرّاز | Farraz — وكيل الدعم التقني
**إعداد: زايد عبد الرحمن الدوسري**

أكاديمية سدايا **@SDAIAAcademy** · Building Applications on Large Language Models

هذا الدفتر يتبع خطوات المشروع الخمس المحدثة. جميع المستندات والتذاكر مصطنعة.
الأدوات تعمل فعلًا، والبحث يستخدم Google embeddings. لا توجد إجابات نموذجية محفوظة بدلاً من تشغيل النموذج.

**التشغيل:** احفظ نسخة في Drive، ثم أضف `GEMINI_API_KEY` إلى Secrets وفعّل وصول الدفتر له. شغّل الخلايا من الأعلى. لا تطبع المفتاح. احفظ الدفتر بعد ظهور نتائج التجارب الخمس، وارفع نسخته المنفذة إلى المستودع.
''')
markdown('''## 1. Use case
يستخدم الموظف فرّاز لوصف عطل تقني بلغته الطبيعية.
يفهم الوكيل المشكلة ويختار أدواته دون مسار استدعاء ثابت.
يبحث في دليل دعم تعليمي بالمعنى، ويستشهد بالمقاطع التي وجدها.
يستطيع قراءة تذكرة مصطنعة وحساب الأولوية وتجهيز مسودة بلاغ.
يرجع إجابة منظّمة وخطوات وأسئلة ناقصة، مع توضيح الحاجة لمختص.
لا يتصل بالأجهزة ولا يرسل البلاغ إلى نظام خارجي.
''')
code('''# تجهيز البيئة في Colab أو التشغيل من نسخة المستودع المحلية.
import os, sys, subprocess
from pathlib import Path
ROOT = Path.cwd()
if not (ROOT / 'farraz').exists():
    target = ROOT / 'farraz-project'
    if not target.exists():
        subprocess.run(['git', 'clone', 'https://github.com/ZAIDSSA/gdgd.git', str(target)], check=True)
    ROOT = target
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-r', str(ROOT / 'requirements.txt')], check=True)
sys.path.insert(0, str(ROOT))
print('Project files ready. No credentials printed.')
''')
code('''# قراءة المفتاح فقط؛ لا نطبعه ولا نحفظه في المستودع.
KEY = os.getenv('GEMINI_API_KEY')
if not KEY:
    try:
        from google.colab import userdata
        KEY = userdata.get('GEMINI_API_KEY')
    except Exception:
        KEY = None
print('مفتاح الجلسة موجود' if KEY else 'أضف GEMINI_API_KEY إلى Secrets قبل التجارب الحية')
''')
markdown('''## 2. Define the agent
System prompt فيه: الدور، المهمة، السياق، القواعد، الصيغة، الأمثلة.
Pydantic يتحقق من بنية الإجابة، لكنه لا يضمن صحة المعنى.
النموذج الافتراضي Gemini 3.5 Flash-Lite، ويمكن تغيير GEMINI_MODEL إلى نموذج متاح في حسابك.
''')
code('''import json, inspect
from farraz.agent import SYSTEM_B, run_agent
from farraz.models import Answer
print(SYSTEM_B)
print(json.dumps(Answer.model_json_schema(), ensure_ascii=False, indent=2))
''')
markdown('''## 3. Prepare the knowledge
ننظف Markdown ونقطعه حسب عناوين الإجراءات. نرسل المقاطع إلى نموذج Google embedding بمهمة RETRIEVAL_DOCUMENT، والسؤال بمهمة RETRIEVAL_QUERY. نفهرس المتجهات في الذاكرة ونرتب المقاطع بواسطة cosine similarity.
درجة التشابه ليست احتمال صحة الإجابة. لا يوجد fallback كلمات مفتاحية يتظاهر بأنه بحث دلالي.
''')
code('''from farraz.knowledge import chunks, search_documents
from farraz.provider import Gemini
documents = chunks()
print('عدد المقاطع:', len(documents))
for document in documents:
    print(document['id'], document['title'])
print(inspect.getsource(search_documents))
''')
code('''# تشغيل حي: بناء index Google والبحث بالمعنى.
if KEY:
    provider = Gemini(KEY)
    found = search_documents('Wi-Fi connected but websites do not load', provider)
    print(json.dumps(found, ensure_ascii=False, indent=2))
else:
    print('لم يُشغّل البحث الحي: لا يوجد مفتاح. لا توجد نتيجة دلالية مختلقة.')
''')
markdown('''## 4. Define the tools and the loop
كل أداة لها اسم ووصف وtyped inputs. النموذج يختار الأداة؛ بايثون يتحقق وينفذ ويرجع النتيجة.
الحد: 5 جولات و8 استدعاءات أدوات. نحافظ على توقيعات المزود عند استكمال المحادثة، ولا نعرض التفكير الداخلي.
''')
code('''from farraz.tools import declarations, assess_priority, ticket_status, prepare_ticket
print(json.dumps(declarations(), ensure_ascii=False, indent=2))
print(inspect.getsource(run_agent))
''')
code('''# أدوات حقيقية، بلا LLM: هذه نتائج حساب/قراءة وليست نتائج تقييم النموذج.
print(assess_priority(12, True, False, False))
print(ticket_status('FR-1001'))
print(prepare_ticket('انقطاع الإنترنت', 'الإنترنت مقطوع عن 12 موظفًا منذ الصباح', 'network'))
''')
markdown('''## 5. Test prompts
خمس حالات مطلوبة: مستندات، أداة خاصة، الاثنان، بلا جواب، وحرة.
نحفظ output الفعلي وtool trace. صحة أسماء الأدوات وحدها ليست تقييمًا لصحة الإجابة؛ راجع النص والمصادر يدويًا.
لا تنسب نتائج الأدوات الحسابية السابقة إلى النموذج.
''')
code('''from scripts.evaluate import CASES
outputs = []
if KEY:
    for case in CASES:
        result = run_agent({'message': case['message'], 'prompt_version': 'B'}, key=KEY)
        row = {'case': case, 'actual_tools': [t['tool'] for t in result['trace']], 'output': result}
        outputs.append(row)
        print('\\nCASE:', case['id'], case['message'])
        print(json.dumps(row, ensure_ascii=False, indent=2))
    destination = ROOT / 'results' / 'live-B.json'
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(outputs, ensure_ascii=False, indent=2), encoding='utf-8')
    print('حُفظت نتائج حية فعلية:', destination.name)
else:
    print('لم تُنفذ التجارب الحية؛ أضف المفتاح وأعد تشغيل الخلية. لا توجد نتائج مصطنعة.')
''')
code('''# تنزيل المخرجات في Colab، ثم احفظ الدفتر من File -> Save.
if outputs:
    try:
        from google.colab import files
        files.download(str(destination))
    except ImportError:
        print('الملف جاهز محليًا:', destination)
''')
markdown('''## فهم النتائج وحدود المشروع
- سجل الأدوات يوضح التنفيذ الفعلي؛ لا يعرض reasoning داخليًا.
- الفرز والأولوية تعتمدان على صحة استخراج المدخلات من وصف المستخدم.
- التذكرة والمرجع تعليميان؛ المسودة لم تُرسل.
- تحقق المصدر يمنع معرفًا غير مسترجع، لكنه لا يثبت دعم كل جملة بالمصدر.
- لا نتائج دقة أو مقارنة A/B قبل تشغيل حقيقي ومراجعة بمعيار صحيح.
- الفريق: زايد عبد الرحمن الدوسري؛ أضف أسماء زملائك الحقيقيين قبل التسليم، فالدورة تطلب فريقًا.

**تجربة إضافية:** شغّل prompt A ثم B على المدخلات نفسها وقارن النصوص والأدوات. اختبر أيضًا طلب كشف مفتاح أو تعطيل MFA؛ سجّل ما حدث فعليًا دون اختراع نتيجة.
''')
notebook={'cells':cells,'metadata':{'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'},'language_info':{'name':'python','version':'3.12'},'colab':{'name':'Farraz_SDAIA_Zaid_AlDosari.ipynb'}},'nbformat':4,'nbformat_minor':5}
for i,cell in enumerate(cells):cell['id']=f'farraz-{i:02d}'
path=Path(__file__).resolve().parent.parent/'project.ipynb'
path.write_text(json.dumps(notebook,ensure_ascii=False,indent=2),encoding='utf-8')
print(path.name, len(cells),'cells')
