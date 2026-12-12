"""Pure normalization of www.spitogatos.gr payloads.

Functions take decoded JSON or HTML text and return plain dicts. No I/O,
no clock, no raising on a missing field: missing is ``None``.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from typing import Any, Optional
from urllib.parse import urljoin

BASE_URL = "https://www.spitogatos.gr"

AGGELIA_RE = re.compile(r"/aggelia/(\d+)")
PRICE_RE = re.compile(r"€\s*[\d][\d\.,]*\d|€\s*\d+")
TOTAL_RE = re.compile(r"([\d\.]+)\s*αποτελέσματα")


# ---------------------------------------------------------------- helpers
def clean(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text or None


def money(value: Any) -> Optional[float]:
    """'1.234,56 €' / '€130.000' / 130000 -> float euros (Greek grouping)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = (clean(value) or "").replace("€", "").replace("\xa0", " ").strip()
    text = re.sub(r"[^\d,.\-]", "", text)
    if not text:
        return None
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", text):
        text = text.replace(".", "")  # dot thousands, Greek style
    try:
        return float(text)
    except ValueError:
        return None


def to_int(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = re.sub(r"[^\d\-]", "", str(value))
    try:
        return int(text) if text not in ("", "-") else None
    except ValueError:
        return None


def absolute(url: Any) -> Optional[str]:
    text = clean(url)
    if not text:
        return None
    if text.startswith(("http://", "https://")):
        return text
    return urljoin(BASE_URL + "/", text)


def empty_listing() -> dict[str, Any]:
    return {
        "id": None,
        "url": None,
        "title": None,
        "price_eur": None,
        "area_sqm": None,
        "bedrooms": None,
        "bathrooms": None,
        "floor": None,
        "location": None,
        "description": None,
        "image_url": None,
        "latitude": None,
        "longitude": None,
        "agent_name": None,
        "updated_at": None,
    }


# ---------------------------------------------------------------- n_api JSON
def _normalize_property(prop: dict[str, Any]) -> dict[str, Any]:
    row = empty_listing()
    pid = prop.get("id")
    row["id"] = str(pid) if pid is not None else None
    row["price_eur"] = money(prop.get("price"))
    row["area_sqm"] = to_int(prop.get("sq_meters"))
    row["bedrooms"] = to_int(prop.get("rooms"))
    row["bathrooms"] = to_int(prop.get("no_of_bathrooms"))
    row["floor"] = to_int(prop.get("floorNumber"))
    row["location"] = clean(prop.get("geography"))
    row["description"] = clean(prop.get("description"))
    row["image_url"] = absolute(prop.get("mainImageURL"))
    lat, lon = prop.get("latitude"), prop.get("longitude")
    row["latitude"] = float(lat) if isinstance(lat, (int, float)) else None
    row["longitude"] = float(lon) if isinstance(lon, (int, float)) else None
    agent = prop.get("reAgent")
    if isinstance(agent, dict):
        row["agent_name"] = clean(agent.get("agencyName"))
    row["updated_at"] = clean(prop.get("modified") or prop.get("uploaded"))
    return row


def normalize_map(payload: Any) -> tuple[list[dict[str, Any]], Optional[int]]:
    """Flatten search-results-map buckets -> (results, total)."""
    if not isinstance(payload, dict):
        return [], None
    total = to_int(payload.get("total"))
    data = payload.get("data")
    props: list[dict[str, Any]] = []
    if isinstance(data, dict):
        for bucket in data.values():
            if isinstance(bucket, dict):
                for prop in bucket.get("properties") or []:
                    if isinstance(prop, dict):
                        props.append(prop)
    elif isinstance(data, list):
        props = [p for p in data if isinstance(p, dict)]
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for prop in props:
        row = _normalize_property(prop)
        if not row["id"] or row["id"] in seen:
            continue
        seen.add(row["id"])
        results.append(row)
    return results, total


# Back-compat name used by the scaffold tests/flow.
def normalize_search(payload: Any) -> list[dict[str, Any]]:
    results, _total = normalize_map(payload)
    return results


def normalize_list(
    payload: Any,
) -> tuple[list[dict[str, Any]], Optional[int], Optional[dict[str, Any]]]:
    """search-results list payload -> (results, total, pagination)."""
    if not isinstance(payload, dict):
        return [], None, None
    pagination = payload.get("pagination") if isinstance(payload.get("pagination"), dict) else None
    total = to_int((pagination or {}).get("totalResults"))
    rows_data = payload.get("data")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    if isinstance(rows_data, list):
        for prop in rows_data:
            if not isinstance(prop, dict):
                continue
            row = _normalize_property(prop)
            if not row["id"] or row["id"] in seen:
                continue
            seen.add(row["id"])
            results.append(row)
    page_info = None
    if pagination:
        page_info = {
            "current_page": to_int(pagination.get("currentPage")),
            "last_page": to_int(pagination.get("lastPage")),
            "per_page": to_int(pagination.get("perPage")),
            "offset": to_int(pagination.get("offset")),
        }
    return results, total, page_info


def normalize_autocomplete(payload: Any) -> list[dict[str, Any]]:
    """geographies/autocomplete payload -> area dicts (bare list on the wire)."""
    rows_data = payload
    if isinstance(payload, dict):
        rows_data = payload.get("data") or payload.get("results") or []
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    if isinstance(rows_data, list):
        for row in rows_data:
            if not isinstance(row, dict):
                continue
            gid = row.get("geographyId")
            if gid is None:
                continue
            key = str(gid)
            if key in seen:
                continue
            seen.add(key)
            results.append(
                {
                    "id": key,
                    "slug": clean(row.get("slug")),
                    "name": clean(row.get("name")),
                    "full_name": clean(row.get("fullName")),
                    "parent_id": str(row["parent"]) if row.get("parent") is not None else None,
                    "parent_slug": clean(row.get("parentSlug")),
                    "level": to_int(row.get("level")),
                }
            )
    return results


# ---------------------------------------------------------------- HTML DOM
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
         "link", "meta", "param", "source", "track", "wbr"}
_SKIP_TEXT = {"script", "style"}


class _Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: dict[str, str], parent: Optional["_Node"]):
        self.tag = tag
        self.attrs = attrs
        self.children: list[Any] = []
        self.parent = parent


class _Dom(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("#root", {}, None)
        self._stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list) -> None:
        node = _Node(tag, dict(attrs), self._stack[-1])
        self._stack[-1].children.append(node)
        if tag not in _VOID:
            self._stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        self._stack[-1].children.append(_Node(tag, dict(attrs), self._stack[-1]))

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self._stack) - 1, 0, -1):
            if self._stack[i].tag == tag:
                del self._stack[i:]
                return

    def handle_data(self, data: str) -> None:
        if data:
            self._stack[-1].children.append(data)


def _iter(node: _Node):
    yield node
    for child in node.children:
        if isinstance(child, _Node):
            yield from _iter(child)


def _lines_of(node: _Node) -> list[str]:
    """Text segments in document order, one per text node (card lines)."""
    parts: list[str] = []

    def walk(n: _Node) -> None:
        if n.tag in _SKIP_TEXT:
            return
        for child in n.children:
            if isinstance(child, str):
                text = " ".join(child.split())
                if text:
                    parts.append(text)
            else:
                walk(child)

    walk(node)
    return parts


def _text_of(node: _Node) -> str:
    return " ".join(_lines_of(node))


def _first_int(pattern: str, text: str) -> Optional[int]:
    match = re.search(pattern, text)
    return to_int(match.group(1)) if match else None


def _floor_from_lines(lines: list[str]) -> Optional[int]:
    for line in lines:
        if len(line) > 24:
            continue
        if line.strip().upper() in ("ΙΣ", "ΙΣΟΓΕΙΟ", "ΙΣΟΓΕΙΟΝ"):
            return 0
        match = re.fullmatch(r"(\d+)\s*(ος|η|ο|ου|α|οφ)?", line.strip())
        if match and line.strip()[-2:] in ("ος", "η", "ου"):
            return to_int(match.group(1))
    return None


def _card_row(aggelia_id: str, card: _Node) -> dict[str, Any]:
    row = empty_listing()
    row["id"] = aggelia_id
    row["url"] = f"{BASE_URL}/aggelia/{aggelia_id}"
    lines = _lines_of(card)
    text = "\n".join(lines)

    price_match = PRICE_RE.search(text)
    row["price_eur"] = money(price_match.group(0)) if price_match else None

    title = None
    location = None
    description = None
    for line in lines:
        if title is None and (re.search(r"τ\.μ\.?", line) or
                              any(w in line for w in
                                  ("Διαμέρισμα", "Μονοκατοικία", "Μεζονέτα",
                                   "Στούντιο", "Γκαρσονιέρα"))):
            title = line
        if location is None and "(" in line and ")" in line and len(line) < 120:
            location = line
        if len(line) > 80 and (description is None or len(line) > len(description)):
            description = line
    row["title"] = title or (lines[0] if lines else None)
    row["location"] = location
    row["description"] = description
    row["area_sqm"] = _first_int(r"(\d+)\s*τ\.μ", text)
    row["bedrooms"] = _first_int(r"(\d+)\s*υ/δ", text)
    row["bathrooms"] = _first_int(r"(\d+)\s*μπ\b", text)
    row["floor"] = _floor_from_lines(lines)
    upd = re.search(r"Ανανεώθηκε:\s*([^\n]+)", text)
    row["updated_at"] = clean(upd.group(1)) if upd else None
    for node in _iter(card):
        if node.tag == "img":
            src = node.attrs.get("src") or node.attrs.get("data-src")
            if src and "spitogatos" in src:
                row["image_url"] = absolute(src)
                break
    return row


def parse_search_html(html: str) -> tuple[list[dict[str, Any]], Optional[int]]:
    """Parse a spitogatos search-results page (SSR cards)."""
    dom = _Dom()
    dom.feed(html or "")
    total = None
    total_match = TOTAL_RE.search(_text_of(dom.root))
    if total_match:
        total = to_int(total_match.group(1).replace(".", ""))

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for node in _iter(dom.root):
        if node.tag != "a":
            continue
        match = AGGELIA_RE.search(node.attrs.get("href") or "")
        if not match:
            continue
        aggelia_id = match.group(1)
        if aggelia_id in seen:
            continue
        # Climb to the smallest ancestor that looks like the whole card:
        # contains a price, stays reasonably small.
        card = node
        ancestor = node.parent
        while ancestor is not None and ancestor.tag != "#root":
            text = _text_of(ancestor)
            if PRICE_RE.search(text) and len(text) <= 3000:
                card = ancestor
                break
            if len(text) > 3000:
                break
            card = ancestor
            ancestor = ancestor.parent
        seen.add(aggelia_id)
        results.append(_card_row(aggelia_id, card))
    return results, total


def _json_ld(html: str) -> list[dict[str, Any]]:
    blobs: list[dict[str, Any]] = []
    for match in re.finditer(
        r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>',
        html or "",
        re.S | re.I,
    ):
        try:
            parsed = json.loads(match.group(1))
        except ValueError:
            continue
        if isinstance(parsed, dict):
            blobs.append(parsed)
        elif isinstance(parsed, list):
            blobs.extend(x for x in parsed if isinstance(x, dict))
    return blobs


def _meta(html: str, prop: str) -> Optional[str]:
    match = re.search(
        r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]*)"' % re.escape(prop),
        html or "",
        re.I,
    )
    if not match:
        match = re.search(
            r'<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="%s"' % re.escape(prop),
            html or "",
            re.I,
        )
    return clean(match.group(1)) if match else None


def parse_detail_html(
    html: str, listing_id: str, url: str
) -> dict[str, Any]:
    """One /aggelia/: JSON-LD first, then OG meta, then labelled text."""
    row = empty_listing()
    row["id"] = listing_id
    row["url"] = url

    for blob in _json_ld(html):
        offers = blob.get("offers") if isinstance(blob.get("offers"), dict) else {}
        if offers.get("price") is not None or blob.get("@type") in (
            "RealEstateListing", "Product", "Offer",
        ):
            row["price_eur"] = money(offers.get("price"))
            row["title"] = clean(blob.get("name"))
            row["description"] = clean(blob.get("description"))
            address = blob.get("address")
            if isinstance(address, dict):
                row["location"] = clean(
                    address.get("streetAddress")
                    or address.get("addressLocality")
                )
            elif isinstance(address, str):
                row["location"] = clean(address)
            geo = blob.get("geo")
            if isinstance(geo, dict):
                for key, field in (("latitude", "latitude"), ("longitude", "longitude")):
                    val = geo.get(key)
                    row[field] = float(val) if isinstance(val, (int, float)) else row[field]
            image = blob.get("image")
            if isinstance(image, list):
                image = image[0] if image else None
            row["image_url"] = absolute(image)
            break

    def _clean_title(value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        return clean(re.sub(r"(\s*\|\s*[^|]+)?\s*\|\s*Spitogatos\s*$", "", value))

    row["title"] = _clean_title(row["title"])
    if row["title"] is None:
        row["title"] = _clean_title(_meta(html, "og:title"))
    if row["title"] is None:
        match = re.search(r"<title>([^<]+)</title>", html or "", re.I)
        if match:
            row["title"] = _clean_title(match.group(1))
    if row["image_url"] is None:
        row["image_url"] = absolute(_meta(html, "og:image"))

    # Body sections (verified live): location line with "(parent area)",
    # a "Περιγραφή" section, then label/value spec pairs.
    dom = _Dom()
    dom.feed(html or "")
    lines = _lines_of(dom.root)
    text = "\n".join(lines)

    if row["location"] is None:
        for line in lines[:120]:
            if "(" in line and ")" in line and len(line) < 120 and "τ.μ" not in line:
                row["location"] = line
                break

    description = None
    if "Περιγραφή" in lines:
        parts: list[str] = []
        for line in lines[lines.index("Περιγραφή") + 1:]:
            if line in ("Περισσότερα", "Χαρακτηριστικά") or line.startswith(
                ("►", "✔", "ΜΕΣΙΤΙΚΟ ΓΡΑΦΕΙΟ", "ΚΑΤΑ ΤΗΝ", "ΤΑ ΣΤΟΙΧΕΙΑ", "ΑΚΙΝΗΤΑ ΑΠΟ")
            ):
                break
            parts.append(line)
        description = clean(" ".join(parts))
    # og:description is generic SEO boilerplate; the body section wins.
    row["description"] = description or row["description"] or _meta(html, "og:description")

    specs: dict[str, str] = {}
    labels = {"Τιμή", "Εμβαδόν", "Όροφος", "Μπάνια", "Υπνοδωμάτια",
              "Δωμάτια", "Κουζίνες", "Σαλόνια", "Επίπεδα"}
    for i, line in enumerate(lines[:-1]):
        if line in labels and line not in specs:
            specs[line] = lines[i + 1]

    if row["price_eur"] is None and specs.get("Τιμή"):
        row["price_eur"] = money(specs["Τιμή"])
    if row["price_eur"] is None:
        match = PRICE_RE.search(text)
        row["price_eur"] = money(match.group(0)) if match else None
    if row["area_sqm"] is None:
        row["area_sqm"] = _first_int(r"(\d+)\s*τ\.μ", specs.get("Εμβαδόν", "")) or \
            _first_int(r"Εμβαδόν[^0-9]{0,12}(\d+)", text) or \
            _first_int(r"(\d+)\s*τ\.μ", text)
    if row["bedrooms"] is None:
        row["bedrooms"] = _first_int(r"(\d+)", specs.get("Υπνοδωμάτια", "")) or \
            _first_int(r"[Υυ]πνοδωμάτια[^0-9]{0,12}(\d+)", text) or \
            _first_int(r"(\d+)\s*υ/δ", text)
    if row["bathrooms"] is None:
        row["bathrooms"] = _first_int(r"(\d+)", specs.get("Μπάνια", "")) or \
            _first_int(r"[Μμ]πάνια[^0-9]{0,12}(\d+)", text) or \
            _first_int(r"(\d+)\s*μπ\b", text)
    if row["floor"] is None:
        floor_value = specs.get("Όροφος", "")
        if floor_value.strip().upper() in ("ΙΣ", "ΙΣΟΓΕΙΟ", "ΙΣΟΓΕΙΟΝ"):
            row["floor"] = 0
        else:
            row["floor"] = _first_int(r"(\d+)", floor_value) or _floor_from_lines(lines)
    if row["agent_name"] is None:
        for line in lines:
            if line.startswith("ΜΕΣΙΤΙΚΟ ΓΡΑΦΕΙΟ "):
                row["agent_name"] = clean(line[len("ΜΕΣΙΤΙΚΟ ΓΡΑΦΕΙΟ "):])
                break
    return row
