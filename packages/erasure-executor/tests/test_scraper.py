"""Tests for the scraper connector."""

import json

from erasure_executor.connectors.scraper import extract_by_selectors, parse_page
from erasure_executor.tasks.registry import (
    _build_listings_from_extracted,
    _json_ld_persons_to_fields,
)


SAMPLE_HTML = """
<!DOCTYPE html>
<html>
<head><title>Test Page</title><meta name="description" content="A test page"></head>
<body>
  <h1>Hello World</h1>
  <div class="results">
    <div class="result">
      <span class="name">Jane Doe</span>
      <span class="location">Chicago, IL</span>
      <a href="/profile/jane" class="link">View</a>
    </div>
    <div class="result">
      <span class="name">John Doe</span>
      <span class="location">Milwaukee, WI</span>
      <a href="/profile/john" class="link">View</a>
    </div>
  </div>
  <form action="/optout" method="POST">
    <input name="email" type="email" placeholder="Your email">
    <input name="url" type="text">
    <button type="submit">Submit</button>
  </form>
</body>
</html>
"""


def test_parse_page():
    result = parse_page(SAMPLE_HTML)
    assert result["title"] == "Test Page"
    assert result["meta_description"] == "A test page"
    assert "Hello World" in result["text_content"]
    assert len(result["links"]) == 2
    assert len(result["forms"]) == 1
    assert result["forms"][0]["action"] == "/optout"
    assert result["forms"][0]["method"] == "POST"


def test_extract_by_selectors_text():
    selectors = {"names": ".name", "locations": ".location"}
    result = extract_by_selectors(SAMPLE_HTML, selectors)
    assert result["names"] == ["Jane Doe", "John Doe"]
    assert result["locations"] == ["Chicago, IL", "Milwaukee, WI"]


def test_extract_by_selectors_attribute():
    selectors = {"links": ".link @href"}
    result = extract_by_selectors(SAMPLE_HTML, selectors)
    assert result["links"] == ["/profile/jane", "/profile/john"]


def test_extract_by_selectors_empty():
    selectors = {"nonexistent": ".does-not-exist"}
    result = extract_by_selectors(SAMPLE_HTML, selectors)
    assert result["nonexistent"] == []


# ---------------------------------------------------------------------------
# schema.org JSON-LD extraction (durable alternative to CSS selectors)
# ---------------------------------------------------------------------------

PERSON_LD = [
    {
        "@context": "http://schema.org",
        "@type": "Person",
        "name": "Aaron Gabaldon",
        "additionalName": ["A Gabaldon"],
        "homeLocation": [
            {
                "@type": "Place",
                "address": {
                    "@type": "PostalAddress",
                    "addressLocality": "Aurora",
                    "addressRegion": "CO",
                },
            }
        ],
        "relatedTo": [{"@type": "Person", "name": "Maria Gabaldon"}],
        "url": "https://www.spokeo.com/Aaron-Gabaldon/Colorado/Aurora/p1",
    },
    {
        "@context": "http://schema.org",
        "@type": "Person",
        "name": "Aaron Gabaldon Jr.",
        "homeLocation": [],
        "relatedTo": [],
        "url": "https://www.spokeo.com/Aaron-Gabaldon/p2",
    },
]


def test_json_ld_persons_parses_bare_list():
    fields = _json_ld_persons_to_fields(json.dumps(PERSON_LD))

    assert fields["names"] == ["Aaron Gabaldon", "Aaron Gabaldon Jr."]
    assert fields["locations"] == ["Aurora, CO", ""]
    assert fields["relatives"] == ["Maria Gabaldon", ""]
    assert fields["urls"][1].endswith("/p2")


def test_json_ld_persons_parses_itemlist_wrapper():
    wrapped = {"@type": "ItemList", "itemListElement": [{"item": PERSON_LD[0]}]}
    fields = _json_ld_persons_to_fields(json.dumps(wrapped))

    assert fields["names"] == ["Aaron Gabaldon"]
    assert fields["locations"] == ["Aurora, CO"]


def test_json_ld_persons_skips_non_person_entries():
    mixed = [{"@type": "Organization", "name": "Spokeo"}, PERSON_LD[0]]
    fields = _json_ld_persons_to_fields(json.dumps(mixed))

    assert fields["names"] == ["Aaron Gabaldon"]


def test_json_ld_persons_returns_empty_on_malformed_json():
    assert _json_ld_persons_to_fields("not json at all") == {}
    assert _json_ld_persons_to_fields("") == {}


def test_json_ld_persons_feeds_listing_builder():
    """The emitted keys must be consumable by the existing listing mapper."""
    fields = _json_ld_persons_to_fields(json.dumps(PERSON_LD))
    listings = _build_listings_from_extracted(fields)

    assert len(listings) == 2
    assert listings[0]["name"] == "Aaron Gabaldon"
    assert listings[0]["location"] == "Aurora, CO"
    assert listings[0]["profile_url"].endswith("/p1")
