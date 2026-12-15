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
    assert client.get("/health").json() == {"status": "ok"}
