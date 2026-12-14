"""Small local LM Studio client. The only output type is a record of strings."""

from __future__ import annotations

import http.client
import json
import os
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

MAX_BYTES = 2_000_000


class ModelResponseError(ValueError):
    """An unusable reply, surfaced to the host without private server logs."""


class _UnsupportedSchema(ModelResponseError):
    """Only retry when the structured request itself may be unsupported."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never follow a redirect with the host's token or the player's private log.
        return None


def _request(path, body=None, timeout=5):
    base = (
        os.environ.get("LASTCLAIM_LM_URL", "http://127.0.0.1:1234").strip().rstrip("/")
    )
    parts = urlsplit(base)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.query
        or parts.fragment
    ):
        raise ValueError("Check LASTCLAIM_LM_URL on the host.")
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("LASTCLAIM_LM_KEY", "").strip()
    if token:
        headers["Authorization"] = "Bearer " + token
    url = base + ("" if base.endswith("/v1") else "/v1") + path
    req = urllib.request.Request(
        url, data=None if body is None else json.dumps(body).encode(), headers=headers
    )
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with client.open(req, timeout=timeout) as response:
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("LM Studio returned too much data. Try a shorter reply.")
        return json.loads(data)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code in (401, 403):
            raise ValueError(
                "LM Studio requires a valid LASTCLAIM_LM_KEY on the host."
            ) from None
        error_type = (
            _UnsupportedSchema
            if code in (400, 422) and body and "response_format" in body
            else ModelResponseError
        )
        raise error_type(
            f"LM Studio returned HTTP {code}. Check the loaded chat model."
        ) from None
    except (json.JSONDecodeError, UnicodeError, RecursionError):
        raise ValueError(
            "LM Studio returned unreadable data. Check the host's server URL."
        ) from None
    except (OSError, http.client.HTTPException):
        raise ValueError(
            "LM Studio is unreachable or timed out. Start its local server, then retry. "
            "You can still play the written choices or hunt."
        ) from None


def _model_name(name):
    return isinstance(name, str) and 0 < len(name.strip()) <= 240 and name.isprintable()


def models():
    response = _request("/models")
    if not isinstance(response, dict) or not isinstance(response.get("data"), list):
        raise ModelResponseError("LM Studio did not return a model list.")
    result = []
    for entry in response["data"]:
        name = entry.get("id") if isinstance(entry, dict) else None
        if _model_name(name) and "embedding" not in name.lower() and name not in result:
            result.append(name)
    return result


def clean(text, limit, *, required=True):
    if not isinstance(text, str):
        raise ModelResponseError("Expected words only.")
    text = " ".join(text.split())
    if required and not text:
        raise ValueError("Enter some text first.")
    if len(text) > limit or not all(c.isprintable() for c in text):
        raise ValueError(f"Use up to {limit} printable characters.")
    return text


def _strings(response, fields):
    """Read JSON or fenced JSON. Reject surplus keys, repeated keys and all number fields."""

    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError
        return dict(items)

    try:
        text = response["choices"][0]["message"]["content"]
        if isinstance(text, list):
            text = "".join(
                s.get("text", "")
                for s in text
                if isinstance(s, dict) and s.get("type") == "text"
            )
        text = re.sub(r"^.*?</think>", "", text, flags=re.DOTALL).strip()
        if text.startswith("```") and text.endswith("```"):
            text = re.sub(r"^```(?:json)?", "", text[:-3], flags=re.IGNORECASE).strip()
        obj = json.loads(text, object_pairs_hook=unique)
        if not isinstance(obj, dict) or obj.keys() != fields.keys():
            raise ValueError
        return {
            key: clean(obj[key], limit, required=key not in ("lead", "memory"))
            or "none"
            for key, limit in fields.items()
        }
    except (
        TypeError,
        ValueError,
        KeyError,
        IndexError,
        AttributeError,
        RecursionError,
    ):
        raise ValueError(
            "The local model returned an invalid story. Try a shorter prompt or another "
            "chat model. Nothing was spent."
        ) from None


def write(model, system, context, fields, *, world=False):
    if not _model_name(model):
        raise ValueError(
            "Choose an LM Studio chat model first or use a written choice."
        )
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": list(fields),
        "properties": {k: {"type": "string"} for k in fields},
    }
    system += (
        " Return one JSON object containing exactly these text fields. Values are prose, "
        "never commands, stat blocks, numbers, mechanical rewards or markup. "
        "Maximum characters by field: " + json.dumps(fields) + ". /no_think"
    )
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ],
        "max_tokens": 1100 if world else 480,
        "temperature": 0.72,
        "stream": False,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "local_story", "strict": True, "schema": schema},
        },
    }
    try:
        response = _request("/chat/completions", body, 180 if world else 100)
    except _UnsupportedSchema:
        # Some older local backends do not support structured generation.
        del body["response_format"]
        response = _request("/chat/completions", body, 180 if world else 100)
    return _strings(response, fields)
