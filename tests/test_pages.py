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


def test_chronology(client):
    r = client.get("/chronology")
    assert r.status_code == 200 and 'href="/chronology/1960s"' in r.text
    r = client.get("/chronology/1960s")
    assert r.status_code == 200 and 'href="/chronology/1969"' in r.text
    r = client.get("/chronology/1969")
    assert r.status_code == 200 and '<span class="current">Novels' in r.text  # novels are the default tab
    assert client.get("/chronology/1969?type=SHORTFICTION&page=2").status_code == 200
    for bad in ("/chronology/abc", "/chronology/1969?type=BOGUS", "/chronology/1969?page=9999", "/chronology/0"):
        assert client.get(bad).status_code == 404, bad


def test_year_months_in_order_across_pages(client):
    """Undated titles come last, and "(continued)" only when a month spans two pages.

    Checks the last pages of 2020's novels, where December meets "Month not known".
    """
    import re

    from isfdb_ui.queries import chrono
    from isfdb_ui.web import YEAR_PAGE_SIZE

    order = ["January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December", "Month not known"]
    pages = -(-chrono.count_titles(2020, "NOVEL") // YEAR_PAGE_SIZE)
    seen = []  # (page, month label, continued)
    for page in range(max(1, pages - 3), pages + 1):
        html = client.get(f"/chronology/2020?type=NOVEL&page={page}").text
        for label, cont in re.findall(r"<h2>([A-Z][a-z]+(?: not known)?)( <span class=\"meta\">\(continued\))?", html):
            seen.append((page, label, bool(cont)))
    assert seen[-1][1] == "Month not known"
    positions = [order.index(label) for _, label, _ in seen]
    assert positions == sorted(positions), "months out of order"
    for i, (page, label, cont) in enumerate(seen):
        if i == 0:
            continue
        carried = seen[i - 1][1] == label and seen[i - 1][0] == page - 1
        assert cont == carried, (page, label)
