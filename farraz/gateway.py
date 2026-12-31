"""Use a deployment's own Vercel identity, or a server-side AI Gateway key."""
import json
import os
import urllib.error
import urllib.request

from .provider import ProviderError


def gateway_token(request):
    configured = os.getenv("AI_GATEWAY_API_KEY")
    if configured:
        return configured
    if os.getenv("VERCEL") == "1":
        return request.headers.get("x-vercel-oidc-token") or os.getenv("VERCEL_OIDC_TOKEN")
    return None


def as_messages(contents, system):
    """Convert the agent's history, retaining each parallel tool response ID."""
    messages = [{"role": "system", "content": system}]
    for turn in contents:
        calls, texts = [], []
        for part in turn["parts"]:
            if "functionResponse" in part:
                reply = part["functionResponse"]
                messages.append({"role": "tool", "tool_call_id": reply["id"],
                                 "content": json.dumps(reply["response"], ensure_ascii=False)})
            elif "functionCall" in part:
                call = part["functionCall"]
                calls.append({"id": call["id"], "type": "function",
                              "function": {"name": call["name"],
                                           "arguments": json.dumps(call["args"], ensure_ascii=False)}})
            elif part.get("text") and not part.get("thought"):
                texts.append(part["text"])
        if calls or texts:
            msg = {"role": "assistant" if turn["role"] == "model" else "user",
                   "content": "\n".join(texts) or None}
            if calls:
                msg["tool_calls"] = calls
            messages.append(msg)
    return messages


class Gateway:
    model = os.getenv("FARRAZ_GATEWAY_MODEL", "openai/gpt-4.1-mini")
    embedding_model = "google/gemini-embedding-001"

    def __init__(self, token):
        self._token = token

    def request(self, path, body):
        req = urllib.request.Request("https://ai-gateway.vercel.sh/v1/" + path,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": "Bearer " + self._token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            messages = {401: "تعذّر التحقق من هوية المشروع في Vercel.",
                        402: "رصيد AI Gateway غير كافٍ. تقدر تستخدم مفتاحك من إعداد الاتصال.",
                        403: "تحقق من صلاحيات AI Gateway للمشروع.",
                        429: "وصلت لحد الطلبات. أعد المحاولة بعد قليل."}
            raise ProviderError(messages.get(exc.code, "تعذر إكمال طلب النموذج عبر Vercel.")) from None
        except (urllib.error.URLError, TimeoutError):
            raise ProviderError("انقطع اتصال بوابة النموذج. حاول مرة أخرى.", 504) from None

    def embed(self, texts, task_type):
        data = self.request("embeddings", {"model": self.embedding_model, "input": texts})
        rows = sorted(data["data"], key=lambda row: row["index"])
        if [row["index"] for row in rows] != list(range(len(texts))):
            raise ProviderError("نتيجة البحث الدلالي غير مكتملة.")
        return [row["embedding"] for row in rows]

    def generate(self, contents, system, tools=None, schema=None):
        body = {"model": self.model, "messages": as_messages(contents, system),
                "temperature": 0.1, "max_tokens": 1800}
        if tools:
            body["tools"] = [{"type": "function", "function": {
                "name": spec["name"], "description": spec["description"],
                "parameters": spec["parametersJsonSchema"]}} for spec in tools]
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "SupportAnswer", "strict": True, "schema": schema}}
        reply = self.request("chat/completions", body)
        msg = reply["choices"][0]["message"]
        parts = []
        if msg.get("content"):
            parts.append({"text": msg["content"]})
        for call in msg.get("tool_calls") or []:
            fn = call["function"]
            try:
                args = json.loads(fn["arguments"])
            except (TypeError, ValueError):
                raise ProviderError("لم أفهم مدخلات الأداة. أعد صياغة البلاغ.") from None
            parts.append({"functionCall": {"name": fn["name"], "id": call["id"], "args": args}})
        if not parts:
            raise ProviderError("لم تصل إجابة من النموذج.")
        usage = reply.get("usage") or {}
        return {"role": "model", "parts": parts}, {
            "promptTokenCount": usage.get("prompt_tokens", 0),
            "candidatesTokenCount": usage.get("completion_tokens", 0)}

