import pytest


@pytest.mark.parametrize(
    "url, text",
    [
        ("/", "Most-viewed authors"),
        ("/search?q=le+guin", "Ursula K. Le Guin"),
        ("/search?q=hainish&kind=series", "Hainish"),
        ("/author/37", "Ursula K. Le Guin"),
        ("/author/37", "Yeowe and Werel"),
        ("/author/37?type=NOVEL", "The Left Hand of Darkness"),
        ("/title/7662", "The Left Hand of Darkness"),
        ("/series/298", "Hainish"),
    ],
)
def test_pages(client, url, text):
    r = client.get(url)
    assert r.status_code == 200
    assert text in r.text


@pytest.mark.parametrize("url", ["/author/0", "/author/abc", "/title/0", "/series/0", "/author/37?type=BOGUS"])
def test_not_found(client, url):
    assert client.get(url).status_code == 404


def test_author_by_name_redirects(client):
    r = client.get("/author/name/Ursula K. Le Guin")
    assert r.status_code == 302 and r.headers["location"] == "/author/37"


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] in ("ok", "stale")
    assert body["imported_at"] and body["data_as_of"]


def test_footer_shows_freshness(client):
    assert "Imported " in client.get("/").text


def test_stats_page(client):
    r = client.get("/stats")
    assert r.status_code == 200
    for text in ("Authors", "Titles by type", "Titles by language", "Original titles by decade", "1980s"):
        assert text in r.text


def test_authors_index(client):
    r = client.get("/authors")
    assert r.status_code == 200
    assert 'href="/authors/L"' in r.text


def test_authors_letter(client):
    r = client.get("/authors/L")
    assert r.status_code == 200 and "Authors: L" in r.text
    assert client.get("/authors/l").headers["location"] == "/authors/L"
    assert client.get("/authors/other").status_code == 200
    assert client.get("/authors/zz").status_code == 404
    assert client.get("/authors/L?page=99999").status_code == 404


def test_sidebar_marks_current_page(client):
    assert 'href="/authors" aria-current="page"' in client.get("/authors/L").text
