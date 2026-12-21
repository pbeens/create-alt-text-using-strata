"""
Client for the Strata server running on this computer.
"""

from __future__ import annotations

import base64
import http.client
import ipaddress
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

DEFAULT_URL = "http://127.0.0.1:47831/v1"
KEY_VARIABLE = "STRATA_API_KEY"
DEFAULT_PROMPT = (
    "Treat every image independently. For each numbered image, write a self-contained alt-text description "
    "based only on that image, as if it were the only image you received. Do not compare images or refer "
    "to another, previous, or next image, and do not use phrases such as 'another view' or 'the same'. "
    "Write concise plain-text alt text. Describe only what is visibly shown. "
    "Mention the main subject, setting, and any action. "
    "Do not guess names, dates, locations, identities, or unreadable text. "
    "Use one sentence, ideally under thirty words."
)
# Writing is the slowest part, and JSON would add about a third more tokens.
REPLY_FORMAT = (
    " Reply with exactly one line per image and nothing else: the image number, a colon, then the alt text. "
    "For example:\n1: ..."
)


class StrataUnavailable(Exception):
    """
    Strata cannot be used at all, so the run should stop rather than skip photos.
    """


class BadReply(Exception):
    """
    This request failed. Fewer photos, or different ones, may still work.
    """


class SlowReply(BadReply):
    """
    Strata took too long to answer.
    """


@dataclass
class Usage:
    """
    What one request cost. Failed requests count too, with no images.

    Strata times reading the prompt and pictures, and writing the answer. The
    two `_ms` values are None if the server does not report them.
    """

    images: int
    tokens_in: int
    tokens_out: int
    seconds: float
    read_ms: float | None
    write_ms: float | None


def _number(source: object, key: str) -> float | None:
    """
    Return a non-negative number from a reply, or None.
    """
    value = source.get(key) if isinstance(source, dict) else None
    return value if type(value) in (int, float) and value >= 0 else None


def read_usage(reply: dict, seconds: float) -> Usage:
    """
    Collect token counts and timings from a chat reply.
    """
    usage, timings = reply.get("usage"), reply.get("timings")
    # prompt_n leaves out tokens that the server reused from an earlier request.
    tokens_in = _number(timings, "prompt_n")
    if tokens_in is None:
        tokens_in = _number(usage, "prompt_tokens") or 0
    tokens_out = _number(usage, "completion_tokens") or _number(timings, "predicted_n") or 0
    return Usage(0, int(tokens_in), int(tokens_out), seconds,
                 _number(timings, "prompt_ms"), _number(timings, "predicted_ms"))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """
    Refuse redirects, which could carry the key or photos to another address.
    """

    def redirect_request(self, *args, **kwargs):
        """
        Returning None makes urllib raise an HTTPError instead.
        """
        return None


def is_local(url: str) -> bool:
    """
    Report whether a URL points at this computer.
    """
    host = urllib.parse.urlsplit(url).hostname or ""
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def parse_reply(text: str, count: int) -> list[str]:
    """
    Return descriptions in image order, matched by image number.

    Every number from 1 to `count` must appear exactly once with some text.
    Otherwise the whole reply is rejected, so text never lands on the wrong photo.
    """
    found: dict[int, str] = {}
    for line in text.splitlines():
        if not line.strip() or line.startswith("```"):
            continue
        match = re.fullmatch(r"\s*([0-9]{1,4})\s*:\s*(\S.*)", line)
        if not match:
            raise BadReply(f"The reply had an unexpected line: {line[:80]}")
        index = int(match[1])
        if not 1 <= index <= count or index in found:
            raise BadReply("The reply had a repeated or unexpected image number")
        found[index] = " ".join(match[2].split())
    if len(found) != count:
        raise BadReply(f"The reply described {len(found)} of {count} images")
    return [found[index] for index in range(1, count + 1)]


class StrataClient:
    """
    Sends thumbnails to Strata and returns one description for each.
    """

    def __init__(self, key: str, url: str = DEFAULT_URL, model: str = "", prompt: str = DEFAULT_PROMPT,
                 thinking: str = "none", allow_remote: bool = False):
        """
        Leave `model` empty to use whichever model Strata has loaded.
        """
        if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
            raise ValueError("The Strata address must start with http:// or https://")
        if not allow_remote and not is_local(url):
            raise ValueError("The Strata address is not on this computer, so photos were not sent")
        self.url = url.rstrip("/")
        self.model = model
        self.prompt = prompt
        self.thinking = thinking
        self._key = key
        # An empty ProxyHandler stops system proxy settings from receiving photos.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

    def check(self) -> str:
        """
        Confirm that Strata answers, accepts the key and has a model. Return its name.
        """
        try:
            models = self._request("/models", None, 10).get("data")
        except BadReply as exc:
            raise StrataUnavailable(f"Strata's model list could not be read: {exc}") from exc
        if not isinstance(models, list):
            models = []
        loaded = {item["id"]: item for item in models if isinstance(item, dict) and item.get("id")}
        names = list(loaded)
        if not names:
            raise StrataUnavailable("Strata is running, but no model is loaded")
        if not self.model:
            self.model = names[0]
        elif self.model not in names:
            raise StrataUnavailable(f"Strata has not loaded {self.model}. Loaded: {', '.join(names)}")
        details = loaded[self.model].get("architecture")
        inputs = details.get("input_modalities") if isinstance(details, dict) else None
        if isinstance(inputs, list) and "image" not in inputs:
            raise StrataUnavailable(f"{self.model} is loaded without picture reading. Turn on pictures in Strata.")
        return self.model

    def describe(self, images: list[bytes], on_usage: Callable[[Usage], None] = lambda usage: None) -> list[str]:
        """
        Describe several JPEG images in one request, in the order given.

        `on_usage` receives the cost of any request that Strata answered.
        """
        content: list[dict] = [{"type": "text", "text": self.prompt + REPLY_FORMAT}]
        for number, image in enumerate(images, 1):
            encoded = base64.b64encode(image).decode("ascii")
            content.append({"type": "text", "text": f"Image {number}"})
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}})
        payload = {"model": self.model, "temperature": 0.1, "reasoning_effort": self.thinking,
                   "messages": [{"role": "user", "content": content}]}
        if self.thinking == "none":
            payload["max_tokens"] = 300 + 150 * len(images)
        started = time.monotonic()
        reply = self._request("/chat/completions", payload, 120 + 15 * len(images))
        usage = read_usage(reply, time.monotonic() - started)
        try:
            texts = parse_reply(self._message(reply), len(images))
            usage.images = len(images)
            return texts
        finally:
            on_usage(usage)

    @staticmethod
    def _message(reply: dict) -> str:
        """
        Return the text of a chat reply.
        """
        try:
            text = reply["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise BadReply("The reply had no message") from exc
        if not isinstance(text, str):
            raise BadReply("The reply had no text")
        return text

    def _request(self, path: str, payload: dict | None, timeout: float) -> dict:
        """
        Send one request and sort failures into "stop the run" and "try fewer photos".
        """
        request = urllib.request.Request(
            self.url + path,
            data=None if payload is None else json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        if self._key:
            request.add_header("Authorization", f"Bearer {self._key}")
        try:
            with self._opener.open(request, timeout=timeout) as response:
                reply = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            with exc:
                detail = exc.read(500).decode("utf-8", "replace")
            if self._key:
                detail = detail.replace(self._key, "[key]")
            if exc.code in (401, 403):
                raise StrataUnavailable("Strata did not accept the API key") from None
            if exc.code in (404, 429, 503) or 300 <= exc.code < 400:
                raise StrataUnavailable(f"Strata is not ready (HTTP {exc.code}): {detail}") from None
            raise BadReply(f"Strata returned HTTP {exc.code}: {detail}") from None
        except TimeoutError as exc:
            raise SlowReply("Strata took too long to answer") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise SlowReply("Strata took too long to answer") from exc
            raise StrataUnavailable(f"Strata could not be reached at {self.url}: {exc.reason}") from exc
        except (http.client.HTTPException, OSError) as exc:
            raise StrataUnavailable(f"The connection to Strata was lost: {exc}") from exc
        except ValueError as exc:
            raise BadReply("Strata's answer was not JSON") from exc
        if not isinstance(reply, dict):
            raise BadReply("Strata's answer had an unexpected form")
        return reply
