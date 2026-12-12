"""spitogatos.gr endpoints and workflows in one place.

Endpoint changes live here; markup changes live in parse.py.
"""

from __future__ import annotations

import os
import re
import time
from typing import Any, Optional

from . import __version__, _http, browser as browser_mod, parse, store

BASE_URL = os.environ.get("SPITOGATOS_BASE_URL", "https://www.spitogatos.gr").rstrip("/")

MAP_PATH = "/n_api/v1/properties/search-results-map"
LIST_PATH = "/n_api/v1/properties/search-results"
AUTOCOMPLETE_PATH = "/n_api/v1/geographies/autocomplete"
COOKIE_NAME = "reese84"

# SEO prefixes, all live-verified (site SEO links / direct 200 + result counts).
# Rent land has no verified slug form: use a pasted URL or --area-id there.
SLUG_PREFIX = {
    ("sale", "apartment"): "pwliseis-diamerismata",
    ("sale", "house"): "pwliseis-monokatoikies",
    ("sale", "residential"): "pwliseis-katoikies",
    ("sale", "commercial"): "pwliseis-epaggelmatikoi_xwroi",
    ("sale", "land"): "pwliseis-gi",
    ("rent", "apartment"): "enoikiaseis-diamerismata",
    ("rent", "house"): "enoikiaseis-monokatoikies",
    ("rent", "residential"): "enoikiaseis-katoikies",
    ("rent", "commercial"): "enoikiaseis-epaggelmatikoi_xwroi",
}
PTYPES = {"apartment", "house", "residential", "commercial", "land"}


class SiteError(RuntimeError):
    """A coded failure with a process exit status."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "api_error",
        exit_code: int = 1,
        details: Any = None,
        status: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code
        self.details = details
        self.status = status

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": str(self)}
        if self.details is not None:
            payload["details"] = self.details
        if self.status is not None:
            payload["status"] = self.status
        return payload


class AuthRequired(SiteError):
    def __init__(self, message: str = "login required") -> None:
        super().__init__(message, code="auth_required", exit_code=3)


def _is_blocked(response: _http.Response) -> bool:
    # Imperva block page, or a bare edge 403 (datacenter IPs get the
    # latter with no recognizable body - observed in GitHub Actions).
    return response.status == 403 or "Pardon Our Interruption" in response.text[:4000]


def resolve_aggelia_id(value: str) -> Optional[str]:
    """Accept a bare id, an /aggelia/<id> path, or a full URL."""
    text = (value or "").strip()
    if re.fullmatch(r"\d{4,}", text):
        return text
    match = parse.AGGELIA_RE.search(text)
    return match.group(1) if match else None


def _apply_filters(
    rows: list[dict[str, Any]],
    *,
    min_price: Optional[float],
    max_price: Optional[float],
    min_area: Optional[int],
    max_area: Optional[int],
    bedrooms: Optional[int],
) -> list[dict[str, Any]]:
    def keep(row: dict[str, Any]) -> bool:
        price, area, beds = row.get("price_eur"), row.get("area_sqm"), row.get("bedrooms")
        if min_price is not None and (price is None or price < min_price):
            return False
        if max_price is not None and (price is None or price > max_price):
            return False
        if min_area is not None and (area is None or area < min_area):
            return False
        if max_area is not None and (area is None or area > max_area):
            return False
        if bedrooms is not None and beds != bedrooms:
            return False
        return True

    return [r for r in rows if keep(r)]


class Client:
    def __init__(
        self,
        *,
        timeout: float = 30.0,
        verbose: bool = False,
    ) -> None:
        self.timeout = timeout
        self.verbose = verbose
        self.session = _http.Session(timeout=timeout, cookies=store.load_cookies())

    def __enter__(self) -> "Client":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        pass

    def _log(self, message: str) -> None:
        if self.verbose:
            import sys

            print(message, file=sys.stderr)

    # -- transport --------------------------------------------------------
    def _request(self, method: str, path: str, **kwargs: Any) -> _http.Response:
        url = path if path.startswith(("http://", "https://")) else BASE_URL + path
        self._log(f"{method} {url}")
        try:
            response = self.session.request(method, url, **kwargs)
        except _http.TransportError as exc:
            raise SiteError(
                str(exc), code="network_error", exit_code=4
            ) from exc
        self._log(f"  -> {response.status}")
        if _is_blocked(response):
            raise SiteError(
                "spitogatos.gr served the Imperva block page "
                "('Pardon Our Interruption'): no/expired reese84 cookie, "
                "or this IP is flagged. Run `spitogatos session bootstrap` "
                "(or `session import`), wait, and retry once — do not loop.",
                code="blocked",
                exit_code=4,
                status=response.status,
            )
        return response

    def _get_ok(self, path: str, **kwargs: Any) -> _http.Response:
        response = self._request("GET", path, **kwargs)
        if response.status >= 400:
            if response.status == 404:
                raise SiteError(
                    f"{path} returned HTTP 404",
                    code="not_found", exit_code=1, status=404,
                )
            raise SiteError(
                f"{path} returned HTTP {response.status}",
                code="upstream_status", exit_code=4, status=response.status,
            )
        return response

    # -- info / session -----------------------------------------------------
    def info(self) -> dict[str, Any]:
        cookies = self.session.dump()
        return {
            "base_url": BASE_URL,
            "config_dir": str(store.config_dir()),
            "cookie_file": str(store.cookie_path()),
            "has_saved_cookies": bool(cookies),
            "has_reese84": any(c.get("name") == COOKIE_NAME for c in cookies),
            "version": __version__,
            "user_agent": _http.UA,
        }

    def session_status(self, *, check: bool = False) -> dict[str, Any]:
        cookies = self.session.dump()
        has = any(c.get("name") == COOKIE_NAME for c in cookies)
        document: dict[str, Any] = {
            "ok": True,
            "command": "session",
            "action": "status",
            "has_cookie": has,
            "has_saved_cookies": bool(cookies),
            "cookie_name": COOKIE_NAME if has else None,
            "cookie_file": str(store.cookie_path()),
            "checked": False,
            "blocked": None,
        }
        if check:
            document["checked"] = True
            try:
                response = self._request("GET", BASE_URL + "/")
                document["blocked"] = _is_blocked(response)
                document["status"] = response.status
            except SiteError as exc:
                document["blocked"] = exc.code == "blocked"
                document["error"] = exc.as_dict()
        return document

    def _save_reese84(self, value: str) -> None:
        cookies = [
            c for c in store.load_cookies() if c.get("name") != COOKIE_NAME
        ]
        cookies.append(
            {
                "name": COOKIE_NAME,
                "value": value,
                "domain": "www.spitogatos.gr",
                "path": "/",
            }
        )
        store.save_cookies(cookies)

    def import_cookie(self, raw: str) -> dict[str, Any]:
        text = (raw or "").strip()
        if not text:
            raise SiteError(
                "cookie value must not be blank", code="no_cookie", exit_code=2
            )
        value = text
        if "=" in text and not text.startswith(COOKIE_NAME + "="):
            # full Cookie header: pick the reese84 pair
            for part in text.split(";"):
                part = part.strip()
                if part.startswith(COOKIE_NAME + "="):
                    value = part.split("=", 1)[1]
                    break
        elif text.startswith(COOKIE_NAME + "="):
            value = text.split("=", 1)[1]
        value = value.strip().strip('"')
        if not value:
            raise SiteError(
                "no reese84 value found in --cookie", code="no_cookie", exit_code=2
            )
        self._save_reese84(value)
        return {
            "ok": True, "command": "session", "action": "import",
            "saved": True, "cookie_name": COOKIE_NAME,
        }

    def bootstrap(self, *, headed: bool = False, timeout: float = 60.0) -> dict[str, Any]:
        try:
            value = browser_mod.bootstrap_cookie(
                BASE_URL, timeout=timeout, headed=headed
            )
        except browser_mod.BrowserUnavailable as exc:
            raise SiteError(str(exc), code="browser_unavailable", exit_code=1) from exc
        if not value:
            raise SiteError(
                "Chromium did not receive a reese84 cookie in time; "
                "the IP may be flagged by Imperva — wait and retry, "
                "or import a cookie from your own browser.",
                code="blocked", exit_code=4,
            )
        self._save_reese84(value)
        return {
            "ok": True, "command": "session", "action": "bootstrap",
            "saved": True, "cookie_name": COOKIE_NAME,
        }

    def clear_session(self) -> dict[str, Any]:
        path = store.cookie_path()
        cleared = path.exists()
        try:
            if cleared:
                path.unlink()
        except OSError:
            cleared = False
        return {
            "ok": True, "command": "session", "action": "clear",
            "cleared": cleared,
        }

    # -- search -------------------------------------------------------------
    def _search_url(self, query: str, *, listing_type: str, ptype: str) -> str:
        if query.startswith(("http://", "https://")):
            return query
        slug = query.strip().strip("/")
        prefix = SLUG_PREFIX.get((listing_type, ptype))
        if prefix is None:
            raise SiteError(
                f"--{listing_type} --ptype {ptype} has no verified slug form; "
                "paste a full spitogatos search URL or use --area-id",
                code="invalid_query", exit_code=2,
            )
        return f"{BASE_URL}/{prefix}/{slug}"

    def areas(self, term: str, *, limit: Optional[int] = None) -> dict[str, Any]:
        response = self._request(
            "POST",
            AUTOCOMPLETE_PATH,
            json_body={"term": term},
            headers={"Accept": "application/json"},
        )
        if response.status >= 400:
            raise SiteError(
                f"autocomplete returned HTTP {response.status}",
                code="upstream_status", exit_code=4, status=response.status,
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise SiteError(
                "autocomplete returned a non-JSON response", code="parse_error"
            ) from exc
        results = parse.normalize_autocomplete(payload)
        if limit is not None:
            results = results[:limit]
        return {
            "ok": True, "command": "areas", "query": term,
            "count": len(results), "results": results,
        }

    def search(
        self,
        query: str,
        *,
        limit: Optional[int] = None,
        listing_type: str = "sale",
        ptype: str = "apartment",
        area_id: Optional[int] = None,
        offset: int = 0,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        min_area: Optional[int] = None,
        max_area: Optional[int] = None,
        bedrooms: Optional[int] = None,
    ) -> dict[str, Any]:
        pagination = None
        if area_id is not None:
            category = {
                "apartment": "residential", "house": "residential",
                "residential": "residential", "commercial": "commercial",
                "land": "land",
            }[ptype]
            params: dict[str, Any] = {
                "listingType": listing_type,
                "category": category,
                "areaIDs[]": str(area_id),
                "sortBy": "rankingscore",
                "sortOrder": "desc",
                "defaults": "searchResults",
                "offset": str(offset),
            }
            if ptype in ("apartment", "house"):
                params["propertyTypes[]"] = ptype
            if min_price is not None:
                params["priceLow"] = str(int(min_price))
            if max_price is not None:
                params["priceHigh"] = str(int(max_price))
            if min_area is not None:
                params["livingAreaLow"] = str(min_area)
            if max_area is not None:
                params["livingAreaHigh"] = str(max_area)
            if bedrooms is not None:
                params["roomsLow"] = str(bedrooms)
                params["roomsHigh"] = str(bedrooms)
            response = self._get_ok(
                LIST_PATH,
                params=params,
                headers={"Accept": "application/json"},
            )
            try:
                payload = response.json()
            except ValueError as exc:
                raise SiteError(
                    "n_api returned a non-JSON response", code="parse_error"
                ) from exc
            results, total, pagination = parse.normalize_list(payload)
            source_url = BASE_URL + LIST_PATH
            # Filters above are server-side in this mode; do not re-filter.
        else:
            source_url = self._search_url(
                query, listing_type=listing_type, ptype=ptype
            )
            response = self._get_ok(source_url)
            results, total = parse.parse_search_html(response.text)
            results = _apply_filters(
                results,
                min_price=min_price, max_price=max_price,
                min_area=min_area, max_area=max_area, bedrooms=bedrooms,
            )

        if limit is not None:
            results = results[:limit]
        document: dict[str, Any] = {
            "ok": True,
            "command": "search",
            "query": query,
            "source_url": source_url,
            "total": total,
            "count": len(results),
            "results": results,
        }
        if pagination is not None:
            document["pagination"] = pagination
        return document

    # -- detail -------------------------------------------------------------
    def show(self, value: str) -> dict[str, Any]:
        listing_id = resolve_aggelia_id(value)
        if listing_id is None:
            raise SiteError(
                f"cannot find an /aggelia/<id> in {value!r}: pass a numeric "
                "listing id or a spitogatos listing URL",
                code="invalid_id", exit_code=2,
            )
        url = f"{BASE_URL}/aggelia/{listing_id}"
        response = self._get_ok(url)
        listing = parse.parse_detail_html(response.text, listing_id, url)
        if not listing.get("title") and not listing.get("price_eur"):
            raise SiteError(
                "listing page yielded no title or price; markup may have changed",
                code="parse_error",
            )
        return {
            "ok": True, "command": "show", "id": listing_id, "listing": listing,
        }
