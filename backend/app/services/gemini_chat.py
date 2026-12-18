"""AI assistant using the Gemini API (generateContent endpoint) with the same database tools.
Plain HTTPS, so no extra package is needed. The whole tool conversation is resent each round."""
import json
import urllib.error
import urllib.parse
import urllib.request
from app.services.chat_tools import TOOLS, run_tool

BASE = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiError(Exception):
    def __init__(self, status, detail):
        super().__init__(f"{status}: {detail}")
        self.status, self.detail = status, detail


def _declarations():
    return [{"functionDeclarations": [
        {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]} for t in TOOLS]}]


def _post(key, model, payload):
    url = BASE.format(model=urllib.parse.quote(model, safe="-._"))
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        try:  # show Google's own message, not the raw JSON
            body = json.loads(body)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            pass
        raise GeminiError(e.code, str(body)[:300])
    except (urllib.error.URLError, TimeoutError) as e:
        raise GeminiError(0, str(getattr(e, "reason", e)))


def _parts(data):
    cands = data.get("candidates") or []
    if not cands or not (cands[0].get("content") or {}).get("parts"):
        feedback = data.get("promptFeedback") or {}
        raise GeminiError(200, f"no answer returned ({feedback.get('blockReason') or (cands[0].get('finishReason') if cands else 'empty')})")
    return cands[0]["content"]


def ask(db, key, system, messages, model):
    """messages: [{role, content}, ...]. Returns (reply, tools_used). Raises GeminiError."""
    contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                for m in messages[-12:]]
    used = []
    for _ in range(6):  # at most 6 rounds of tool use
        data = _post(key, model, {"systemInstruction": {"parts": [{"text": system}]},
                                  "contents": contents, "tools": _declarations()})
        content = _parts(data)
        calls = [p["functionCall"] for p in content["parts"] if "functionCall" in p]
        if not calls:
            text = "".join(p.get("text", "") for p in content["parts"] if not p.get("thought"))
            if not text.strip():
                raise GeminiError(200, "the model returned an empty answer")
            return text, used
        contents.append(content)  # sent back exactly as received (keeps any thought signatures)
        responses = []
        for c in calls:
            used.append(c["name"])
            result = run_tool(db, c["name"], c.get("args") or {})
            responses.append({"functionResponse": {"name": c["name"], "response": {"result": result}}})
        contents.append({"role": "user", "parts": responses})
    return "I could not finish looking that up. Try a more specific question.", used
