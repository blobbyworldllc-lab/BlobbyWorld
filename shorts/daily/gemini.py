"""Minimal Gemini REST client (requests only, no SDK) for the daily Shorts pipeline.

- generate_json(): JSON answers validated against a schema (JSON mode, or text + local parse when the
  google_search grounding tool is on, since the API doesn't combine the two on every model).
- upload_file(): File API resumable upload (for reviewing the finished mp4), waits until ACTIVE.
- Retries with exponential backoff on 429 / 5xx / network errors, honours the API's retryDelay, and keeps a
  polite minimum gap between calls for the free tier. Every final failure raises GeminiError: callers never
  get a half answer, so every stage above fails closed.

Env: GEMINI_API_KEY (required), GEMINI_MODEL (default auto: newest stable Flash model), GEMINI_MIN_INTERVAL (seconds between
calls, default 6.5 = under 10 requests a minute).
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from pathlib import Path

import requests

API = "https://generativelanguage.googleapis.com"
DEFAULT_MODEL = "auto"  # newest stable Flash model the key can use, looked up with models.list
RETRY_STATUS = {408, 429, 500, 502, 503, 504}
GH_URL = "https://models.github.ai/inference/chat/completions"
GH_DEFAULT_MODELS = "openai/gpt-4.1-mini,openai/gpt-4.1,openai/gpt-4o"


class GeminiError(RuntimeError):
    """Any Gemini failure after retries: bad key, quota, blocked answer, malformed or off-schema JSON."""


class QuotaError(GeminiError):
    """429 RESOURCE_EXHAUSTED with no retry delay: this key has no quota left for this model today."""


# ------------------------------------------------------------------ schema helpers

_TYPES = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float), "boolean": bool}


def validate(obj, schema: dict, path: str = "$") -> list[str]:
    """Small JSON-schema subset validator: type, nullable, enum, properties, required, items, min/maxItems,
    min/maxLength, minimum/maximum. Returns a list of problems (empty = valid)."""
    errs: list[str] = []
    if obj is None:
        if schema.get("nullable"):
            return errs
        return [f"{path}: missing (null)"]
    t = schema.get("type")
    if t:
        py = _TYPES[t]
        if isinstance(obj, bool) and t in ("integer", "number"):
            return [f"{path}: expected {t}, got boolean"]
        if not isinstance(obj, py):
            return [f"{path}: expected {t}, got {type(obj).__name__}"]
    if "enum" in schema and obj not in schema["enum"]:
        errs.append(f"{path}: {obj!r} not one of {schema['enum']}")
    if isinstance(obj, str):
        if len(obj) < schema.get("minLength", 0):
            errs.append(f"{path}: too short")
        if "maxLength" in schema and len(obj) > schema["maxLength"]:
            errs.append(f"{path}: longer than {schema['maxLength']}")
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        if "minimum" in schema and obj < schema["minimum"]:
            errs.append(f"{path}: below {schema['minimum']}")
        if "maximum" in schema and obj > schema["maximum"]:
            errs.append(f"{path}: above {schema['maximum']}")
    if isinstance(obj, dict):
        for k in schema.get("required", []):
            if k not in obj:
                errs.append(f"{path}.{k}: required")
        for k, sub in schema.get("properties", {}).items():
            if k in obj:
                errs.extend(validate(obj[k], sub, f"{path}.{k}"))
    if isinstance(obj, list):
        if len(obj) < schema.get("minItems", 0):
            errs.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(obj) > schema["maxItems"]:
            errs.append(f"{path}: more than {schema['maxItems']} items")
        if "items" in schema:
            for i, it in enumerate(obj):
                errs.extend(validate(it, schema["items"], f"{path}[{i}]"))
    return errs


_GEMINI_KEYS = {"type", "description", "nullable", "enum", "properties", "required", "items", "minItems",
                "maxItems", "minimum", "maximum", "propertyOrdering"}


def to_gemini_schema(schema: dict) -> dict:
    """Our schema dialect -> the OpenAPI subset Gemini's responseSchema takes (upper-case types)."""
    out = {}
    for k, v in schema.items():
        if k not in _GEMINI_KEYS:
            continue
        if k == "type":
            out[k] = v.upper()
        elif k == "properties":
            out[k] = {pk: to_gemini_schema(pv) for pk, pv in v.items()}
            out["propertyOrdering"] = list(v)
        elif k == "items":
            out[k] = to_gemini_schema(v)
        elif k in ("minItems", "maxItems"):
            out[k] = str(v)
        else:
            out[k] = v
    return out


def extract_json(text: str):
    """Parse the JSON value in a model answer: bare, or inside ``` fences, or the first {...} / [...] block."""
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    for open_, close in (("{", "}"), ("[", "]")):
        i = t.find(open_)
        if i < 0:
            continue
        depth, in_str, esc = 0, False, False
        for j in range(i, len(t)):
            ch = t[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == open_:
                depth += 1
            elif ch == close:
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(t[i:j + 1])
                    except json.JSONDecodeError:
                        break
    raise GeminiError("answer is not valid JSON")


# ------------------------------------------------------------------ client

class Gemini:
    def __init__(self, api_key: str | None = None, model: str | None = None, *, min_interval: float | None = None,
                 max_retries: int = 3, timeout: float = 150, session: requests.Session | None = None,
                 sleep=time.sleep, clock=time.monotonic, gh_token: str | None = None):
        self.key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")
        # GitHub Models (free inside GitHub Actions with permissions: models: read) is tried first for
        # text-only calls when GH_MODELS_TOKEN is set; Gemini stays the fallback and does the video review.
        self.gh_token = gh_token if gh_token is not None else (
            os.environ.get("GH_MODELS_TOKEN", "") if api_key is None else "")
        self.gh_models = [m.strip() for m in os.environ.get("GH_MODELS", GH_DEFAULT_MODELS).split(",") if m.strip()]
        self._gh_dead: set = set()
        if not self.key and not self.gh_token:
            raise GeminiError("GEMINI_API_KEY is not set")
        self._model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
        self._auto = self._model == "auto"
        self.min_interval = float(min_interval if min_interval is not None
                                  else os.environ.get("GEMINI_MIN_INTERVAL", "6.5"))
        self.max_retries = max_retries
        self.timeout = timeout
        self.s = session or requests.Session()
        self._sleep, self._clock = sleep, clock
        self._last = None
        self.calls = 0
        budget = float(os.environ.get("GEMINI_BUDGET_MIN", "0") or 0)      # 0 = no overall time budget
        self._deadline = (clock() + budget * 60) if budget > 0 else None

    # -------------------------------------------------------------- model choice
    @property
    def model(self) -> str:
        if self._model == "auto":
            self._model = self.pick_model()
            print(f"gemini model: {self._model}", flush=True)
        return self._model

    @model.setter
    def model(self, value: str) -> None:
        self._model = value

    def pick_model(self) -> str:
        return self.pick_models()[0]

    def pick_models(self) -> list[str]:
        """Models to try, best first: stable Flash (newest first), then stable Flash-Lite (newest first).
        No preview/exp/image/tts/live variants."""
        if getattr(self, "_candidates", None):
            return self._candidates
        names, token = [], None
        for _ in range(10):
            params = {"pageSize": 1000}
            if token:
                params["pageToken"] = token
            data = self._request("GET", f"{API}/v1beta/models", paced=False, params=params).json()
            for m in data.get("models", []):
                if "generateContent" in m.get("supportedGenerationMethods", []):
                    names.append(m.get("name", "").split("/")[-1])
            token = data.get("nextPageToken")
            if not token:
                break
        bad = ("preview", "exp", "image", "tts", "live", "audio", "thinking", "latest", "embedding", "8b")
        flash, lite = [], []
        for n in names:
            mt = re.fullmatch(r"gemini-(\d+(?:\.\d+)?)-flash(-lite)?(?:-(\d+))?", n)
            if mt and not any(b in n for b in bad):
                (lite if mt.group(2) else flash).append((float(mt.group(1)), int(mt.group(3) or 0), n))
        ok = [n for *_, n in sorted(flash, reverse=True)] + [n for *_, n in sorted(lite, reverse=True)]
        if not ok:
            raise GeminiError(f"no stable Flash model available to this key (saw {len(names)} models)")
        self._candidates = ok
        return ok

    # -------------------------------------------------------------- transport
    def _pace(self):
        if self._last is not None:
            wait = self.min_interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        self._last = self._clock()

    @staticmethod
    def _retry_delay(resp) -> float | None:
        try:
            for d in resp.json().get("error", {}).get("details", []):
                if d.get("@type", "").endswith("RetryInfo") and d.get("retryDelay"):
                    return float(str(d["retryDelay"]).rstrip("s"))
        except Exception:
            return None
        return None

    def _send(self, method: str, url: str, **kw) -> requests.Response:
        """One HTTP request with a hard wall-clock limit. requests' own timeout only limits each read, so a
        server that trickles bytes can hold a call for an hour; this gives up after 1.5x the timeout."""
        box: dict = {}

        def go():
            try:
                box["r"] = self.s.request(method, url, timeout=self.timeout, **kw)
            except BaseException as e:   # handed back to the caller below
                box["e"] = e
        t = threading.Thread(target=go, daemon=True)
        t.start()
        t.join(self.timeout * 1.5)
        if t.is_alive():
            raise requests.Timeout(f"no complete answer within {self.timeout * 1.5:.0f}s")
        if "e" in box:
            raise box["e"]
        return box["r"]

    def _request(self, method: str, url: str, *, paced: bool = True, **kw) -> requests.Response:
        headers = dict(kw.pop("headers", {}) or {})
        headers["x-goog-api-key"] = self.key
        last = "no attempt"
        for attempt in range(self.max_retries + 1):
            if paced:
                self._pace()
            try:
                r = self._send(method, url, headers=headers, **kw)
            except requests.RequestException as e:
                last = f"network error: {type(e).__name__}"
                delay = None
                if isinstance(e, requests.Timeout) and attempt >= 1:
                    break  # three slow answers in a row: give up rather than burn the run
            else:
                if r.status_code < 300:
                    return r
                last = f"HTTP {r.status_code} ({url.split('/models/')[-1][:60]}): {r.text[:2000]}"
                if r.status_code == 404 and ":generateContent" in url:
                    raise QuotaError(last)  # model listed but retired for this key: move on to the next one
                if r.status_code not in RETRY_STATUS:
                    raise GeminiError(last)
                delay = self._retry_delay(r)
                if r.status_code == 429 and (delay is None or delay > 60) and "RESOURCE_EXHAUSTED" in r.text \
                        and (attempt >= 1 or (delay or 0) > 60):
                    raise QuotaError(last)
                if delay is not None and delay > 60:
                    break  # the server asks for a long wait: treat as busy and move on rather than sleep the run away
            if attempt == self.max_retries:
                break
            back = min(90.0, 4.0 * 2 ** attempt) * (0.8 + 0.4 * random.random())
            wait = min(90.0, max(back, delay or 0.0))
            if self._deadline is not None and self._clock() + wait > self._deadline:
                break
            self._sleep(wait)
        raise GeminiError(f"gave up after {self.max_retries + 1} tries: {last}")

    # -------------------------------------------------------------- generation
    def generate(self, parts, *, system: str | None = None, schema: dict | None = None, grounded: bool = False,
                 temperature: float = 0.7, max_output_tokens: int | None = None) -> dict:
        """generateContent with quota fallback: when this key has no quota left for a model, try the next
        candidate model; for a grounded call whose grounding quota is gone on every model, fall back to an
        ungrounded call (sources are still fetched and checked by factcheck, so this stays fail-closed)."""
        kw = dict(system=system, schema=schema, temperature=temperature, max_output_tokens=max_output_tokens)
        gh_ok = isinstance(parts, str) or all(set(p) <= {"text", "inline_data"} for p in parts)
        if self.gh_token and gh_ok:
            out = self._gh_generate(parts, **kw)
            if out is not None:
                return out
        if not self.key:
            raise GeminiError("GitHub Models failed and GEMINI_API_KEY is not set")
        auto = self._auto or getattr(self, "_candidates", None)
        dead = self.__dict__.setdefault("_dead", set())        # (model, grounded) pairs out of quota today
        tried, last = [], None
        for g in ([True, False] if grounded else [False]):
            models = [m for m in self.pick_models() if (m, g) not in dead] if auto else [self.model]
            for m in models:
                self._model = m
                if self._deadline is not None and self._clock() > self._deadline:
                    raise GeminiError("time budget for Gemini calls used up for this run")
                t0 = self._clock()
                try:
                    out = self._generate_once(parts, grounded=g, **kw)
                    print(f"gemini {m}{' grounded' if g else ''}: ok in {self._clock() - t0:.0f}s", flush=True)
                    return out
                except GeminiError as e:
                    busy = str(e).startswith("gave up after")      # overloaded (5xx) or timing out
                    if not (isinstance(e, QuotaError) or busy):
                        raise
                    last = e
                    tried.append(m + (" grounded" if g else ""))
                    why = "busy" if busy else "retired" if " 404 " in str(e) else "quota used up"
                    print(f"gemini {why} on {tried[-1]}; trying the next option", flush=True)
                    dead.add((m, g))
        raise GeminiError(f"no Gemini quota left ({', '.join(tried)}): {last}")

    def _gh_generate(self, parts, *, system=None, schema=None, temperature=0.7, max_output_tokens=None):
        """Try each GitHub Models model in turn; None when none answered (the caller then uses Gemini).
        No web search here: the answer counts as ungrounded, and factcheck still fetches and checks sources."""
        if isinstance(parts, str):
            content = parts
        else:
            content = []
            for p in parts:
                if "text" in p:
                    content.append({"type": "text", "text": p["text"]})
                else:
                    d = p["inline_data"]
                    content.append({"type": "image_url", "image_url": {
                        "url": f"data:{d['mime_type']};base64,{d['data']}", "detail": "low"}})
            if all(c["type"] == "text" for c in content):
                content = "\n\n".join(c["text"] for c in content)
        sys_text = system or ""
        if schema is not None:
            sys_text += ("\n\nAnswer with one JSON object only, no prose, matching this JSON schema:\n"
                         + json.dumps(schema))
        msgs = ([{"role": "system", "content": sys_text.strip()}] if sys_text.strip() else []) + \
               [{"role": "user", "content": content}]
        headers = {"Authorization": f"Bearer {self.gh_token}", "Content-Type": "application/json",
                   "Accept": "application/json", "X-GitHub-Api-Version": "2022-11-28"}
        for m in [m for m in self.gh_models if m not in self._gh_dead]:
            if self._deadline is not None and self._clock() > self._deadline:
                return None
            body = {"model": m, "messages": msgs, "temperature": temperature}
            if max_output_tokens:
                body["max_tokens"] = max_output_tokens
            if schema is not None:
                body["response_format"] = {"type": "json_object"}
            t0 = self._clock()
            why = ""
            for attempt in range(2):
                try:
                    r = self._send("POST", GH_URL, headers=headers, json=body)
                except requests.RequestException as e:
                    why = f"network error {type(e).__name__}"
                    continue
                if r.status_code == 200:
                    try:
                        c = r.json()["choices"][0]
                        out = c["message"]["content"] or ""
                    except (ValueError, KeyError, IndexError, TypeError) as e:
                        why = f"malformed answer ({type(e).__name__}): {r.text[:300]!r}"
                        break
                    if c.get("finish_reason") not in (None, "stop") or not out.strip():
                        why = f"answer ended early ({c.get('finish_reason')})"
                        break
                    self.calls += 1
                    print(f"github model {m}: ok in {self._clock() - t0:.0f}s", flush=True)
                    return {"text": out, "grounding": []}
                why = f"HTTP {r.status_code}: {r.text[:200]}"
                if r.status_code in (429,) or r.status_code >= 500:
                    if r.status_code == 429 and "UserByModelByDay" in r.text:
                        break                      # daily allowance for this model used up
                    self._sleep(min(60.0, float(r.headers.get("retry-after", 0) or 10)))
                    continue
                break                              # 4xx: too long for this model, unknown model, etc.
            print(f"github model {m} failed ({why[:400]}); trying the next option", flush=True)
            if "429" in why or "unknown_model" in why or "401" in why or "403" in why or "malformed" in why:
                self._gh_dead.add(m)
        return None

    def _generate_once(self, parts, *, system: str | None = None, schema: dict | None = None, grounded: bool = False,
                       temperature: float = 0.7, max_output_tokens: int | None = None) -> dict:
        """Raw generateContent. `parts` is a string or a list of Gemini parts. Returns {"text", "grounding"}."""
        if isinstance(parts, str):
            parts = [{"text": parts}]
        body: dict = {"contents": [{"role": "user", "parts": parts}],
                      "generationConfig": {"temperature": temperature}}
        if max_output_tokens:
            body["generationConfig"]["maxOutputTokens"] = max_output_tokens
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if grounded:
            body["tools"] = [{"google_search": {}}]
        elif schema is not None:
            body["generationConfig"]["responseMimeType"] = "application/json"
            body["generationConfig"]["responseSchema"] = to_gemini_schema(schema)
        try:
            r = self._request("POST", f"{API}/v1beta/models/{self.model}:generateContent", json=body)
        except GeminiError as e:
            if "responseSchema" not in body["generationConfig"] or "too many states" not in str(e):
                raise
            # this model can't serve the schema as a constraint: put it in the instructions instead (the answer
            # is still parsed and validated against the schema by generate_json)
            del body["generationConfig"]["responseSchema"]
            note = "Answer with one JSON object only, matching this JSON schema:\n" + json.dumps(schema)
            body["systemInstruction"] = {"parts": [{"text": ((system + "\n\n") if system else "") + note}]}
            r = self._request("POST", f"{API}/v1beta/models/{self.model}:generateContent", json=body)
        self.calls += 1
        try:
            data = r.json()
        except ValueError:
            raise GeminiError("non-JSON response from the API")
        if data.get("promptFeedback", {}).get("blockReason"):
            raise GeminiError(f"prompt blocked: {data['promptFeedback']['blockReason']}")
        cands = data.get("candidates") or []
        if not cands:
            raise GeminiError("no candidates in the answer")
        c = cands[0]
        if c.get("finishReason") not in (None, "STOP"):
            raise GeminiError(f"answer ended early: {c.get('finishReason')}")
        text = "".join(p.get("text", "") for p in c.get("content", {}).get("parts", []) if not p.get("thought"))
        if not text.strip():
            raise GeminiError("empty answer")
        chunks = c.get("groundingMetadata", {}).get("groundingChunks", []) or []
        grounding = [{"uri": ch["web"].get("uri"), "title": ch["web"].get("title")} for ch in chunks if ch.get("web")]
        return {"text": text, "grounding": grounding}

    def generate_json(self, parts, schema: dict, *, system: str | None = None, grounded: bool = False,
                      temperature: float = 0.7, json_retries: int = 1, with_meta: bool = False,
                      drop_bad: str | None = None):
        """Generate, parse and validate. One fresh re-ask on malformed/off-schema JSON, then GeminiError.
        drop_bad="topics": items of that list that break the schema are dropped instead of failing the whole
        answer (Dec 3: one over-long teaser on the lite model threw away a batch of 16 topics)."""
        problems: list[str] = []
        for _ in range(json_retries + 1):
            out = self.generate(parts, system=system, schema=schema, grounded=grounded, temperature=temperature)
            try:
                obj = extract_json(out["text"])
            except GeminiError as e:
                problems = [str(e)]
                continue
            problems = validate(obj, schema)
            if problems and drop_bad and isinstance(obj, dict) and isinstance(obj.get(drop_bad), list):
                bad = {int(m) for m in re.findall(r"\$\." + re.escape(drop_bad) + r"\[(\d+)\]", "; ".join(problems))}
                if bad and all(pr.startswith(f"$.{drop_bad}[") for pr in problems):
                    obj[drop_bad] = [x for i, x in enumerate(obj[drop_bad]) if i not in bad]
                    problems = validate(obj, schema)
            if not problems:
                return (obj, out["grounding"]) if with_meta else obj
        raise GeminiError("answer failed the schema: " + "; ".join(problems[:8]))

    # -------------------------------------------------------------- File API
    def upload_file(self, path: str | Path, mime: str = "video/mp4", *, wait_s: float = 300) -> dict:
        path = Path(path)
        data = path.read_bytes()
        start = self._request("POST", f"{API}/upload/v1beta/files", paced=False, headers={
            "X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(len(data)), "X-Goog-Upload-Header-Content-Type": mime,
            "Content-Type": "application/json"}, json={"file": {"display_name": path.name}})
        up_url = start.headers.get("x-goog-upload-url") or start.headers.get("X-Goog-Upload-URL")
        if not up_url:
            raise GeminiError("File API gave no upload URL")
        r = self._request("POST", up_url, paced=False, headers={
            "Content-Length": str(len(data)), "X-Goog-Upload-Offset": "0",
            "X-Goog-Upload-Command": "upload, finalize"}, data=data)
        f = r.json().get("file") or {}
        if not f.get("name"):
            raise GeminiError("File API upload returned no file name")
        t0 = self._clock()
        while f.get("state") != "ACTIVE":
            if f.get("state") == "FAILED":
                raise GeminiError("File API could not process the video")
            if self._clock() - t0 > wait_s:
                raise GeminiError("File API processing timed out")
            self._sleep(5)
            f = self._request("GET", f"{API}/v1beta/{f['name']}", paced=False).json()
        return f

    def delete_file(self, name: str) -> None:
        try:
            self._request("DELETE", f"{API}/v1beta/{name}", paced=False)
        except GeminiError:
            pass
