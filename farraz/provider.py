"""Small Gemini REST client. Credentials stay in memory and never enter transcripts."""
import json
import os
import urllib.error
import urllib.request

BASE = 'https://generativelanguage.googleapis.com/v1beta'

class ProviderError(RuntimeError):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status

class Gemini:
    def __init__(self, key, model=None):
        if not key:
            raise ProviderError('أضف مفتاح Gemini من إعداد الاتصال لتشغيل الوكيل الفعلي.', 503)
        self.key = key
        self.model = model or os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')
        self.embedding_model = os.getenv('GEMINI_EMBEDDING_MODEL', 'gemini-embedding-001')

    def request(self, path, payload=None):
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode('utf-8')
        request = urllib.request.Request(
            f'{BASE}/{path}', data=body,
            headers={'x-goog-api-key': self.key, 'Content-Type': 'application/json'},
            method='GET' if body is None else 'POST')
        try:
            with urllib.request.urlopen(request, timeout=35) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            messages = {
                400: 'رفض المزود الطلب. تحقق من صلاحية المفتاح ودعم النموذج للأدوات والمخرجات المنظمة.',
                401: 'مفتاح Gemini غير صالح.',
                403: 'لا يسمح المفتاح باستخدام الخدمة أو النموذج. راجع إعدادات Google AI Studio.',
                404: 'النموذج المحدد غير متاح لهذا المفتاح. عدّل GEMINI_MODEL في إعدادات الخادم.',
                429: 'وصلت إلى حد طلبات Gemini. انتظر قليلًا أو راجع حصة المفتاح.'}
            # Never echo the provider response: it might contain user content or credentials.
            raise ProviderError(messages.get(error.code, 'خدمة النموذج غير متاحة حاليًا.'), 502) from None
        except (urllib.error.URLError, TimeoutError):
            raise ProviderError('تعذر الاتصال بـGemini. تحقق من الشبكة ثم أعد المحاولة.', 504) from None

    def embed(self, texts, task_type):
        result = self.request(f'models/{self.embedding_model}:batchEmbedContents', {
            'requests': [
                {'model': f'models/{self.embedding_model}', 'content': {'parts': [{'text': text}]},
                 'taskType': task_type, 'outputDimensionality': 768} for text in texts]})
        return [item['values'] for item in result['embeddings']]

    def generate(self, contents, system, tools=None, schema=None):
        config = {'temperature': 0.1, 'maxOutputTokens': 4096}
        if schema:
            config.update(responseMimeType='application/json', responseJsonSchema=schema)
        body = {'systemInstruction': {'parts': [{'text': system}]}, 'contents': contents,
                'generationConfig': config}
        if tools:
            body['tools'] = [{'functionDeclarations': tools}]
        result = self.request(f'models/{self.model}:generateContent', body)
        candidates = result.get('candidates', [])
        if not candidates or not candidates[0].get('content', {}).get('parts'):
            raise ProviderError('لم يرجع النموذج إجابة قابلة للاستخدام. أعد صياغة السؤال.')
        # Keep complete content, including provider signatures, for subsequent calls.
        return candidates[0]['content'], result.get('usageMetadata', {})
