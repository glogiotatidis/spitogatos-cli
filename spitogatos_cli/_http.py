"""HTTP transport for www.spitogatos.gr.

A Response is returned for every HTTP status, including 4xx/5xx. Only a
transport failure (DNS, TLS, timeout, connection reset) raises
TransportError.

Default transport is stdlib urllib. If `curl_cffi` is installed (the
`curl` extra) it is used instead with browser impersonation: proven
necessary? No — proven sufficient together with a saved Imperva
`reese84` cookie, and urllib+cookie also worked once live before the
IP was flagged. Both paths send the same plain Chrome UA and cookies;
select with SPITOGATOS_TRANSPORT=urllib|curl_cffi|auto.
"""

from __future__ import annotations

import http.cookiejar
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterable, Optional

BASE_URL = "https://www.spitogatos.gr"

# The UA that earned the captured reese84 cookie in a real Chromium.
# Keep this a plain browser string; some edges reject unknown suffixes.
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36"
)

IMPERSONATE = "chrome136"


class TransportError(RuntimeError):
    """The request never produced an HTTP response."""


class Response:
    __slots__ = ("status", "headers", "text", "url")

    def __init__(self, status: int, headers: dict[str, str], text: str, url: str) -> None:
        self.status = status
        self.headers = headers
        self.text = text
        self.url = url

    @property
    def content_type(self) -> str:
        return self.headers.get("content-type", "")

    @property
    def is_json(self) -> bool:
        return "json" in self.content_type.lower()

    def json(self) -> Any:
        return json.loads(self.text)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Response {self.status} {self.content_type} {self.url}>"


def _transport() -> str:
    choice = os.environ.get("SPITOGATOS_TRANSPORT", "auto").lower()
    if choice in ("urllib", "curl_cffi", "curl-cffi"):
        return "curl_cffi" if "curl" in choice else "urllib"
    try:
        import curl_cffi  # noqa: F401

        return "curl_cffi"
    except ImportError:
        return "urllib"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


class Session:
    """One cookie jar, one opener, no site logic."""

    def __init__(
        self,
        timeout: float = 30.0,
        cookies: Optional[Iterable[dict[str, Any]]] = None,
    ) -> None:
        self.timeout = timeout
        self.jar = http.cookiejar.CookieJar()
        self._loaded: list[dict[str, Any]] = []
        if cookies:
            self.load(cookies)
        self._opener = self._build_opener(follow_redirects=True)
        self._curl_session: Any = None

    # -- cookies ---------------------------------------------------------
    def load(self, cookies: Iterable[dict[str, Any]]) -> None:
        host = urllib.parse.urlsplit(BASE_URL).hostname or ""
        for raw in cookies:
            self._loaded.append(dict(raw))
            try:
                cookie = http.cookiejar.Cookie(
                    version=0,
                    name=str(raw["name"]),
                    value=str(raw["value"]),
                    port=None,
                    port_specified=False,
                    domain=str(raw.get("domain") or host),
                    domain_specified=False,
                    domain_initial_dot=False,
                    path=str(raw.get("path") or "/"),
                    path_specified=True,
                    secure=bool(raw.get("secure")),
                    expires=raw.get("expires"),
                    discard=False,
                    comment=None,
                    comment_url=None,
                    rest={},
                    rfc2109=False,
                )
                self.jar.set_cookie(cookie)
            except (KeyError, TypeError, ValueError):
                continue

    def dump(self) -> list[dict[str, Any]]:
        dumped = [
            {
                "name": cookie.name,
                "value": cookie.value,
                "domain": cookie.domain,
                "path": cookie.path,
                "secure": cookie.secure,
                "expires": cookie.expires,
            }
            for cookie in self.jar
        ]
        return dumped or list(self._loaded)

    # -- urllib path ------------------------------------------------------
    def _build_opener(self, *, follow_redirects: bool) -> urllib.request.OpenerDirector:
        handlers: list[Any] = [urllib.request.HTTPCookieProcessor(self.jar)]
        if not follow_redirects:
            handlers.append(_NoRedirect())
        return urllib.request.build_opener(*handlers)

    def _request_urllib(
        self,
        method: str,
        url: str,
        *,
        data: Optional[bytes],
        hdrs: dict[str, str],
        follow_redirects: bool,
    ) -> Response:
        request = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        opener = (
            self._opener
            if follow_redirects
            else self._build_opener(follow_redirects=False)
        )
        try:
            with opener.open(request, timeout=self.timeout) as raw:
                return Response(
                    raw.status,
                    dict(raw.headers),
                    raw.read().decode("utf-8", "replace"),
                    raw.url,
                )
        except urllib.error.HTTPError as exc:
            return Response(
                exc.code,
                dict(exc.headers or {}),
                exc.read().decode("utf-8", "replace"),
                exc.url or url,
            )
        except (urllib.error.URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise TransportError(f"cannot reach {url}: {reason}") from exc

    # -- curl_cffi path ---------------------------------------------------
    def _get_curl_session(self) -> Any:
        if self._curl_session is None:
            from curl_cffi import requests

            session = requests.Session(impersonate=IMPERSONATE)
            for raw in self._loaded:
                try:
                    session.cookies.set(
                        str(raw["name"]),
                        str(raw["value"]),
                        domain=str(raw.get("domain") or "www.spitogatos.gr"),
                        path=str(raw.get("path") or "/"),
                    )
                except Exception:
                    continue
            self._curl_session = session
        return self._curl_session

    def _request_curl(
        self,
        method: str,
        url: str,
        *,
        params: Optional[dict[str, Any]],
        json_body: Any,
        form: Optional[dict[str, Any]],
        hdrs: dict[str, str],
        follow_redirects: bool,
    ) -> Response:
        session = self._get_curl_session()
        try:
            raw = session.request(
                method,
                url,
                params=params,
                json=json_body,
                data=form,
                headers=hdrs,
                timeout=self.timeout,
                allow_redirects=follow_redirects,
            )
        except Exception as exc:  # curl_cffi raises its own hierarchy
            raise TransportError(f"cannot reach {url}: {exc}") from exc
        headers = {str(k).lower(): str(v) for k, v in dict(raw.headers).items()}
        return Response(raw.status_code, headers, str(raw.text), str(raw.url))

    # -- unified ------------------------------------------------------------
    def request(
        self,
        method: str,
        url: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Any = None,
        form: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
        follow_redirects: bool = True,
    ) -> Response:
        if params:
            query = urllib.parse.urlencode(params, doseq=True)
            url = f"{url}{'&' if '?' in url else '?'}{query}"
            params = None  # already encoded, for the curl path

        data: Optional[bytes] = None
        hdrs = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "el-GR,el;q=0.9,en;q=0.8",
        }
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode()
            hdrs["Content-Type"] = "application/json"
            hdrs["Accept"] = "application/json"
        elif form is not None:
            data = urllib.parse.urlencode(form, doseq=True).encode()
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        hdrs.update(headers or {})

        if _transport() == "curl_cffi":
            return self._request_curl(
                method,
                url,
                params=params,
                json_body=json_body,
                form=form,
                hdrs=hdrs,
                follow_redirects=follow_redirects,
            )
        return self._request_urllib(
            method, url, data=data, hdrs=hdrs, follow_redirects=follow_redirects
        )

    def get(self, url: str, **kwargs: Any) -> Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> Response:
        return self.request("POST", url, **kwargs)
