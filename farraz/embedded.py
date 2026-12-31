"""Run a quantized instruction model inside the Python function. No inference API."""
import hashlib
import os
import re
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from .models import Answer
from .knowledge import chunks
from .tools import execute
from .provider import ProviderError

MODEL = 'Qwen3-0.6B · Q4_K_M'
URL = ('https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/'
       '50968a4468ef4233ed78cd7c3de230dd1d61a56b/Qwen3-0.6B-Q4_K_M.gguf')
SHA = 'ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a'
LOCK = threading.Lock()
ENGINE = None

def get_engine():
    global ENGINE
    if ENGINE is not None:
        return ENGINE
    from llama_cpp import Llama
    folder = Path(tempfile.gettempdir())
    path = folder / ('farraz-' + SHA + '.gguf')
    if not path.is_file():
        digest = hashlib.sha256()
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
            tmp = Path(f.name)
        try:
            with urllib.request.urlopen(URL, timeout=70) as response, tmp.open('wb') as out:
                for chunk in iter(lambda: response.read(1024*1024),b''):
                    digest.update(chunk)
                    out.write(chunk)
            if digest.hexdigest() != SHA:
                raise ValueError('Unexpected model file')
            os.replace(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)
    ENGINE = Llama(model_path=str(path), n_ctx=1536, n_batch=256, n_threads=2,
                   n_threads_batch=2, verbose=False)
    return ENGINE

TOPICS = {
    'NET': 'network', 'DNS': 'network', 'ACC':'account', 'VPN':'vpn',
    'MAIL':'email', 'PRINT':'printer', 'APP':'application', 'SEC':'security',
    'SLA':'other', 'TKT':'other', 'LIMIT':'other', 'HELLO':'other', 'STATUS':'other'
}

def route(request):
    from llama_cpp import LlamaGrammar
    engine = get_engine()
    previous = [x.content[:140] for x in request.history if x.role=='user']
    context = 'Previous: '+previous[-1]+'\n' if previous else ''
    prompt = ('<|im_start|>system\nClassify the latest Arabic IT question. Pick exactly one label.\n'
              'NET=wifi or Internet outage, DNS=DNS lookup, ACC=login/password, VPN=VPN, '
              'MAIL=email/phishing, PRINT=printer, APP=slow or broken app, SEC=security incident, '
              'SLA=priority rules, TKT=how to file a ticket, LIMIT=unknown or office contact or unrelated, '
              'HELLO=greeting or capabilities, STATUS=ticket lookup by FR number. '
              'If multiple topics, choose the affected service.\n'
              'النت مقطوع عند الفريق => NET\nنسيت كلمة المرور => ACC\nوش حالة FR-1234؟ => STATUS\n'
              'رقم الهاتف والعنوان => LIMIT\nهلا وش تقدر تسوي => HELLO<|im_end|>\n'
              '<|im_start|>user\n'+context+request.message[:480].replace('<|','')+
              '<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n')
    labels = list(TOPICS)
    if not re.search(r'FR[- ]?\d{4}|حالة (?:ال)?(?:بلاغ|تذكرة)|وش صار على|تابع بلاغ|ticket status',request.message,re.I):
        labels.remove('STATUS')
    grammar = LlamaGrammar.from_string('root ::= ' + ' | '.join('"'+t+'"' for t in labels),verbose=False)
    out = engine(prompt, grammar=grammar, max_tokens=8, temperature=0)
    label = out['choices'][0]['text'].strip()
    if label not in labels:
        raise ValueError('Unexpected model route')
    return label, out['usage']

def run_embedded(request):
    start=time.monotonic()
    try:
        with LOCK:
            predicted, usage = route(request)
    except Exception as exc:
        print('Embedded model error', type(exc).__name__, str(exc).split('?')[0][:180],flush=True)
        raise ProviderError('تعذر تحميل نموذج فرّاز. حاول مرة أخرى بعد قليل.',503) from None
    message=request.message.strip()
    # Use the last described issue for a short follow-up about scope or drafting.
    prior = next((x.content for x in reversed(request.history) if x.role=='user'), '')
    if prior and len(message)<65 and re.fullmatch(
            r'(?:عند |نحن |حوالي )?\d{1,5}\s*(?:موظف\w*|مستخدم\w*|أشخاص|اشخاص|شخص)?[. ]*|'
            r'(?:جهز|جهّز|اكتب|افتح|سو لي)\s+(?:لي )?(?:مسودة|بلاغ|تذكرة)(?: بلاغ)?[. ]*',message):
        message=message+' — '+prior[:700]
    topic=predicted
    ticket=re.search(r'\bFR[- ]?([0-9]{4})\b',message,re.I)
    if ticket:
        topic='STATUS'
    elif re.search(r'فدية|تسريب بيانات|اختراق|سرقة الحساب',message):
        topic='SEC'
    elif re.search(r'(?i)\bVPN\b|في بي ان',message):
        topic='VPN'
    elif re.search(r'(?i)\bDNS\b',message):
        topic='DNS'
    elif re.search(r'كلمة (?:ال)?مرور|باسورد|نسيت الرمز',message):
        topic='ACC'
    elif re.search(r'البريد|ايميل|إيميل|رسالة مشبوهة',message):
        topic='MAIL'
    elif re.search(r'طابع|ما تطبع',message):
        topic='PRINT'
    elif re.search(r'واي فاي|الانترنت|الإنترنت|النت مقطوع|wi-?fi',message,re.I):
        topic='NET'
    elif re.search(r'رقم (جوال|هاتف|الدعم)|عنوان مكتب|سعر|أسعار',message):
        topic='LIMIT'
    elif re.search(r'التطبيق|البرنامج',message):
        topic='APP'
    trace, sources, drafts, follow, steps = [], [], [], [], []
    priority='unknown'
    person=topic=='SEC'
    category=TOPICS[topic]
    def call(name,args):
        result=execute(name,args,None)
        trace.append(dict(step=len(trace)+1,tool=name,input=args,result=result))
        return result
    if topic=='STATUS':
        if ticket:
            row=call('ticket_status',{'ticket_id':'FR-'+ticket[1]})
            answer=(f"البلاغ التعليمي {row['id']} «{row['title']}» حالته {row['status']} عند فريق {row['team']}. "
                    f"الخطوة الجاية هي {row['next_action']}." if 'id' in row else row['message'])
        else:
            answer='أرسل رقم البلاغ التعليمي عشان أراجع حالته، مثل FR-1001.'
    elif topic=='HELLO':
        answer='هلا بك! أقدر أساعدك تفحص مشكلة تقنية، تحدد أولويتها، تتابع بلاغ تعليمي أو تجهّز مسودة بلاغ. وش المشكلة اللي تواجهك؟'
    else:
        doc=next(d for d in chunks() if d['id']==topic+'-01')
        sources.append(doc)
        trace.append(dict(step=1,tool='lookup_guide',input={'section':doc['id']},result=[doc]))
        if topic=='LIMIT':
            answer='ما لقيت هالمعلومة في دليل الدعم المتاح لي. راجع القنوات الرسمية للجهة.'
        elif topic=='NET':
            answer='خلّنا نحدد إذا المشكلة في الجهاز أو الشبكة. ما نقدر نجزم بالسبب قبل الفحص.'
            steps=['جرّب تفتح موقع ثاني.', 'افصل اتصال Wi-Fi وأعد الاتصال.', 'جرّب جهازًا ثانيًا على الشبكة نفسها. إذا تعطّلت عدة أجهزة، بلّغ فريق الشبكات.']
        elif topic=='VPN':
            answer='تأكد أولًا إن الإنترنت يشتغل بدون VPN.'
            steps=['راجع التاريخ والوقت على الجهاز.', 'استخدم برنامج VPN المعتمد لدى جهتك.', 'إذا استمرت المشكلة، شارك نص الخطأ ووقت حدوثه مع فريق الشبكات بدون بيانات الدخول.']
        elif topic=='PRINT':
            answer='ابدأ بفحص الطابعة نفسها.'
            steps=['تأكد من تشغيلها ووجود الورق واختيار الطابعة الصحيحة.', 'شيّك إذا المشكلة موجودة عند زملائك.', 'إذا استمرت، بلّغ فريق الأجهزة برسالة الخطأ. تجنب تحميل تعريفات من مواقع مجهولة.']
        elif topic=='ACC':
            answer='استخدم رابط استعادة الحساب الرسمي من جهتك. ما عندي رابط موثّق في الدليل، تقدر تطلبه من مسؤول تقنية المعلومات. لا تشارك كلمة المرور أو رمز التحقق مع أحد.'
        elif topic=='MAIL' and re.search(r'مشبوه|تصيد|احتيال',message):
            answer='لا تفتح الروابط أو المرفقات. بلّغ فريق الأمن عبر القناة الرسمية لجهتك.'
            person=True
        else:
            answer=doc['text']
        users=re.search(r'(\d{1,5})\s*(?:موظف|مستخدم|شخص|أشخاص|اشخاص|أفراد)',message)
        count=int(users[1]) if users else 1 if re.search(r'أنا فقط|أنا بس|لحالي|جهازي فقط|موظف واحد',message) else 0
        if count and topic not in ('LIMIT','TKT','SLA'):
            down=bool(re.search(r'مقطوع|متوقف|متعطل|ما (?:تفتح|يفتح|يشتغل|يعمل|تطبع)|انقطاع|لا يعمل|طايح',message))
            assessed=call('assess_priority',dict(affected_users=count,service_down=down,
                security_incident=person,information_only=False))
            priority=assessed['priority']
            sources.append(next(d for d in chunks() if d['id']=='SLA-01'))
            answer+=f" الأولوية {priority} ووقت الاستجابة الأولية حسب الدليل {assessed['initial_response']}."
            person=person or priority in ('P1','P2')
        elif topic not in ('LIMIT','SLA','TKT'):
            follow=['كم شخص متأثر بالمشكلة؟']
        if topic!='LIMIT' and re.search(r'(?:جهز|جهّز|اكتب|افتح|أنشئ|سو لي).{0,30}(?:مسودة|بلاغ|تذكرة)',request.message):
            drafts.append(call('prepare_ticket',dict(title=doc['title'],description=(message if len(message)>=10 else doc["title"]+" — "+message)[:1000],category=category)))
            answer+=' جهزت لك مسودة في قسم المسودات، وما أرسلتها لأي جهة.'
    result=Answer(answer=answer,category=category,priority=priority,steps=steps,sources=[s['id'] for s in sources],
                  needs_person=person,follow_up=follow)
    return dict(result=result.model_dump(),sources=sources,drafts=drafts,trace=trace,model=MODEL,
                routing={'prediction':predicted,'section':topic},embedding_model=None,
                usage={'input_tokens':usage['prompt_tokens'],'output_tokens':usage['completion_tokens']},
                elapsed_seconds=round(time.monotonic()-start,2),limit_reached=False,live=True)

