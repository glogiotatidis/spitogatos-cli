"""Pure parser tests; fixtures trimmed from live captures. No network."""

from __future__ import annotations

import pytest

from spitogatos_cli import parse


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,56 €", 1234.56),
        ("0,5", 0.5),
        ("12.50", 12.5),
        ("€130.000", 130000.0),
        ("€265.301", 265301.0),
        (3, 3.0),
        (2.75, 2.75),
        ("", None),
        (None, None),
        ("n/a", None),
    ],
)
def test_money(raw, expected):
    assert parse.money(raw) == expected


def test_clean_collapses_whitespace():
    assert parse.clean("  a\n\t b  ") == "a b"
    assert parse.clean("   ") is None
    assert parse.clean(None) is None


def test_absolute_keeps_http_and_joins_relative():
    assert parse.absolute("https://cdn.example/x") == "https://cdn.example/x"
    assert parse.absolute("/aggelia/1") == "https://www.spitogatos.gr/aggelia/1"


def test_normalize_map_flattens_pin_buckets():
    # Trimmed from a real search-results-map response (Athens - Center).
    payload = {
        "count": 2,
        "total": 29508,
        "data": {
            "sw8zurwg_offset": {
                "pin": ["37.9666", "23.7508"],
                "properties": [
                    {
                        "id": 21493485, "category": "house", "subtype": 1,
                        "buy_or_rent": "0", "sq_meters": 70, "price": 130000,
                        "rooms": 2, "no_of_bathrooms": 2, "floorNumber": 3,
                        "latitude": 37.966648, "longitude": 23.750774,
                        "geography": "Pagkrati Center (Athens - Center)",
                        "description": "",
                        "mainImageURL": "https://m1.spitogatos.gr/380080581_300x220.jpg?v=20130730",
                        "reAgent": {"agencyName": "TZELI HOME"},
                        "modified": "2026-12-12 20:49:24",
                    }
                ],
            },
            "dup_offset": {
                "pin": ["37.9", "23.7"],
                "properties": [
                    {"id": 21493485, "price": 130000, "sq_meters": 70},
                    {"id": 21493486, "price": 190000, "sq_meters": 87,
                     "rooms": None, "geography": "Ano Kipseli (Athens - Center)"},
                ],
            },
        },
    }
    results, total = parse.normalize_map(payload)
    assert total == 29508
    assert [r["id"] for r in results] == ["21493485", "21493486"]
    first = results[0]
    assert first["price_eur"] == 130000.0
    assert first["area_sqm"] == 70
    assert first["bedrooms"] == 2
    assert first["bathrooms"] == 2
    assert first["location"] == "Pagkrati Center (Athens - Center)"
    assert first["agent_name"] == "TZELI HOME"
    assert first["image_url"].startswith("https://m1.spitogatos.gr/")
    # Map payload carries no /aggelia/ id.
    assert first["url"] is None
    # Missing stays None, never invented.
    assert results[1]["bedrooms"] is None
    assert results[1]["description"] is None


def test_normalize_list_and_autocomplete():
    # Trimmed from live search-results / geographies-autocomplete captures.
    payload = {
        "data": [
            {"id": 21493485, "price": 130000, "sq_meters": 70, "rooms": 2,
             "no_of_bathrooms": 2, "floorNumber": 3,
             "geography": "Pagkrati Center (Athens - Center)",
             "description": "Apartment for sale in Pagkrati Center...",
             "mainImageURL": "https://m1.spitogatos.gr/380080581_300x220.jpg",
             "latitude": 37.966648, "longitude": 23.750774,
             "reAgent": {"agencyName": "TZELI HOME"},
             "modified": "2026-12-12 20:49:24"},
            {"id": 21493485, "price": 1},
        ],
        "pagination": {"totalResults": 30258, "perPage": 30, "offset": 0,
                       "currentPage": 1, "lastPage": 1009},
        "meta": {},
    }
    results, total, page = parse.normalize_list(payload)
    assert total == 30258
    assert page == {"current_page": 1, "last_page": 1009, "per_page": 30, "offset": 0}
    assert len(results) == 1
    assert results[0]["price_eur"] == 130000.0
    assert results[0]["url"] is None  # no aggelia id in n_api payloads

    areas = parse.normalize_autocomplete([
        {"geographyId": 6013, "slug": "pagkrati", "parent": 100,
         "parentSlug": "athens-center", "name": "Pagkrati",
         "fullName": "Pagkrati (Athens-Center)", "level": 4},
        {"geographyId": 6013, "slug": "dup"},
        {"name": "no id"},
    ])
    assert areas == [{
        "id": "6013", "slug": "pagkrati", "name": "Pagkrati",
        "full_name": "Pagkrati (Athens-Center)", "parent_id": "100",
        "parent_slug": "athens-center", "level": 4,
    }]


SEARCH_HTML = """
<html><body>
<div>30258 αποτελέσματα</div>
<div class="property-card">
  <a href="/aggelia/1121493485"><img src="https://m1.spitogatos.gr/380080581_300x220.jpg"></a>
  <span>Διαμέρισμα, 70τ.μ.</span>
  <span>Κέντρο Παγκρατίου (Αθήνα - Κέντρο)</span>
  <p>Κωδικός Ακινήτου: #14372 – Στο κέντρο του Παγκρατίου διατίθεται προς πώληση
     ένα γωνιακό, μερικώς ανακαινισμένο διαμέρισμα 70 τ.μ. στο ισόγειο...</p>
  <span>ΙΣ</span><span>2 υ/δ</span><span>2 μπ</span>
  <span>Ανανεώθηκε: 12/12/2026</span>
  <span>€130.000</span>
</div>
<div class="property-card">
  <a href="/aggelia/1121493485">duplicate link</a>
  <a href="/aggelia/1118777841">x</a>
  <span>Διαμέρισμα, 87τ.μ.</span>
  <span>Άνω Κυψέλη (Αθήνα - Κέντρο)</span>
  <span>1ος</span><span>2 υ/δ</span><span>1 μπ</span>
  <span>€190.000</span>
</div>
</body></html>
"""


def test_parse_search_html_cards():
    results, total = parse.parse_search_html(SEARCH_HTML)
    assert total == 30258
    assert [r["id"] for r in results] == ["1121493485", "1118777841"]
    first = results[0]
    assert first["url"] == "https://www.spitogatos.gr/aggelia/1121493485"
    assert first["price_eur"] == 130000.0
    assert first["area_sqm"] == 70
    assert first["bedrooms"] == 2
    assert first["bathrooms"] == 2
    assert first["floor"] == 0
    assert first["location"] == "Κέντρο Παγκρατίου (Αθήνα - Κέντρο)"
    assert "Παγκρατίου" in (first["description"] or "")
    assert results[1]["floor"] == 1
    assert results[1]["price_eur"] == 190000.0


def test_parse_search_html_empty_and_blocked():
    assert parse.parse_search_html("") == ([], None)
    assert parse.parse_search_html("<title>Pardon Our Interruption</title>") == ([], None)


DETAIL_HTML = """
<html><head><title>Διαμέρισμα προς πώληση | Spitogatos</title>
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"RealEstateListing",
 "name":"Διαμέρισμα 70τ.μ. στο Παγκράτι","description":"Γωνιακό διαμέρισμα.",
 "geo":{"latitude":37.966648,"longitude":23.750774},
 "address":{"streetAddress":"Κέντρο Παγκρατίου","addressLocality":"Αθήνα"},
 "image":["https://m1.spitogatos.gr/a.jpg"],
 "offers":{"@type":"Offer","price":130000,"priceCurrency":"EUR"}}
</script></head><body>Εμβαδόν 70 τ.μ. Υπνοδωμάτια: 2 Μπάνια: 2</body></html>
"""


DETAIL_BODY_HTML = """
<html><head><title>Πώληση, Διαμέρισμα, 70τ.μ. Παγκράτι | 21493485 | Spitogatos</title>
<meta property="og:description" content="Πώληση διαμερίσματος. Βρες στο Spitogatos.gr!">
</head><body>
<span>Διαμέρισμα, 70τ.μ.</span>
<span>Κέντρο Παγκρατίου, Παγκράτι (Αθήνα - Κέντρο)</span>
<span>€130.000</span><span>ΙΣ</span><span>2</span><span>υ/δ</span><span>2</span><span>μπ</span>
<span>Λεπτομέρειες ακινήτου</span><span>Περιγραφή</span>
<p>Στο κέντρο του Παγκρατίου διατίθεται γωνιακό διαμέρισμα 70 τ.μ.</p>
<p>Τιμή πώλησης: 130.000€ | Κωδικός Ακινήτου: #14372</p>
<p>ΚΑΤΑ ΤΗΝ ΥΠΟΔΕΙΞΗ ΤΟΥ ΑΚΙΝΗΤΟΥ ΑΠΑΙΤΕΙΤΑΙ ...</p>
<p>ΜΕΣΙΤΙΚΟ ΓΡΑΦΕΙΟ TZELI HOME</p>
<span>Χαρακτηριστικά</span>
<span>Τιμή</span><span>€130.000</span>
<span>Εμβαδόν</span><span>70τ.μ.</span>
<span>Όροφος</span><span>Ισόγειο</span>
<span>Μπάνια</span><span>2</span>
</body></html>
"""


def test_parse_detail_html_body_sections():
    row = parse.parse_detail_html(
        DETAIL_BODY_HTML, "1121493485", "https://www.spitogatos.gr/aggelia/1121493485"
    )
    assert row["title"] == "Πώληση, Διαμέρισμα, 70τ.μ. Παγκράτι"
    assert row["location"] == "Κέντρο Παγκρατίου, Παγκράτι (Αθήνα - Κέντρο)"
    assert row["description"].startswith("Στο κέντρο του Παγκρατίου")
    assert "ΚΑΤΑ ΤΗΝ" not in row["description"]
    assert row["floor"] == 0
    assert row["bathrooms"] == 2
    assert row["bedrooms"] == 2
    assert row["agent_name"] == "TZELI HOME"


def test_parse_detail_html_json_ld():
    row = parse.parse_detail_html(
        DETAIL_HTML, "1121493485", "https://www.spitogatos.gr/aggelia/1121493485"
    )
    assert row["id"] == "1121493485"
    assert row["price_eur"] == 130000.0
    assert row["title"] == "Διαμέρισμα 70τ.μ. στο Παγκράτι"
    assert row["area_sqm"] == 70
    assert row["bedrooms"] == 2
    assert row["bathrooms"] == 2
    assert row["latitude"] == 37.966648
    assert row["image_url"] == "https://m1.spitogatos.gr/a.jpg"
