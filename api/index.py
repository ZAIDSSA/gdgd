"""Vercel ASGI entrypoint. Also runs locally with uvicorn api.index:app."""
import hmac
import os
import time
import threading
from collections import defaultdict, deque
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from farraz.agent import run_agent
from farraz.embedded import run_embedded, MODEL
from farraz.gateway import Gateway, gateway_token
from farraz.knowledge import chunks
from farraz.models import ChatInput
from farraz.provider import ProviderError

app = FastAPI(title='Farraz | فرّاز', docs_url=None, redoc_url=None, openapi_url=None)
RATE = defaultdict(deque)
RATE_LOCK = threading.Lock()

@app.middleware('http')
async def headers(request, call_next):
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'no-store' if request.url.path.startswith('/api/') else 'no-cache'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    return response

@app.get('/api/health')
def health(request: Request):
    # Configured does not mean a live provider call has been verified.
    embedded = os.getenv('FARRAZ_EMBEDDED','1' if os.getenv('VERCEL')=='1' else '0')=='1' and not os.getenv('GEMINI_API_KEY')
    gateway = not embedded and bool(gateway_token(request)) and not os.getenv('GEMINI_API_KEY')
    return {'app': 'farraz', 'server_key_configured': bool(os.getenv('GEMINI_API_KEY') or gateway or embedded),
            'embedded': embedded,
            'gateway_configured': gateway,
            'access_token_required': bool(os.getenv('FARRAZ_ACCESS_TOKEN')),
            'model': MODEL if embedded else Gateway.model if gateway else os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite'),
            'tools': ['lookup_guide' if embedded else 'search_documents', 'assess_priority', 'ticket_status', 'prepare_ticket']}

@app.get('/api/knowledge')
def knowledge():
    return {'documents': chunks(), 'fictional': True}

@app.post('/api/chat')
async def chat(request: Request):
    origin = request.headers.get('origin')
    if origin and origin.rstrip('/') != str(request.base_url).rstrip('/'):
        raise HTTPException(403, 'مصدر الطلب غير مسموح.')
    raw = await request.body()
    if len(raw) > 32000:
        raise HTTPException(413, 'المحادثة طويلة؛ ابدأ محادثة جديدة.')
    try:
        data = ChatInput.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(422, 'تحقق من الرسالة وطول المحادثة.') from None
    own_key = request.headers.get('x-gemini-key', '').strip()
    if len(own_key) > 256:
        raise HTTPException(400, 'المفتاح أطول من الصيغة المتوقعة.')
    server_key = os.getenv('GEMINI_API_KEY', '')
    token = os.getenv('FARRAZ_ACCESS_TOKEN', '')
    if not own_key and token and not hmac.compare_digest(request.headers.get('x-access-token', ''), token):
        raise HTTPException(401, 'أدخل رمز وصول المشروع أو استخدم مفتاح Gemini الخاص بك.')
    embedded = not own_key and health(request)['embedded']
    gateway = gateway_token(request) if not (own_key or server_key or embedded) else None
    if not (own_key or server_key or gateway or embedded):
        raise HTTPException(503, 'ما فيه اتصال بالنموذج. تحقق من إعداد Vercel أو أدخل مفتاح Gemini.')
    address = request.client.host if request.client else 'unknown'
    with RATE_LOCK:
        now = time.monotonic()
        queue = RATE[address]
        while queue and queue[0] < now - 60:
            queue.popleft()
        if len(queue) >= 6:
            raise HTTPException(429, 'حد هذه الجلسة 6 رسائل بالدقيقة. انتظر قليلًا.')
        queue.append(now)
        if len(RATE) > 10000:
            for key in list(RATE):
                if not RATE[key] or RATE[key][-1] < now - 60:
                    RATE.pop(key, None)
    try:
        if embedded:
            return JSONResponse(await run_in_threadpool(run_embedded, data))
        provider = Gateway(gateway) if gateway else None
        result = await run_in_threadpool(run_agent, data, own_key or server_key, provider=provider)
        return JSONResponse(result)
    except ProviderError as error:
        raise HTTPException(error.status, str(error)) from None
    except Exception:
        # The UI gets no stack traces, request bodies, or credentials.
        raise HTTPException(500, 'حدث خطأ أثناء معالجة الطلب؛ أعد المحاولة.') from None

if os.getenv('VERCEL') != '1':
    app.mount('/', StaticFiles(directory=Path(__file__).resolve().parent.parent / 'public', html=True), name='public')
