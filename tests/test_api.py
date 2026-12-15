"""JSON API under /api/v1, against the local database."""

from isfdb_ui.text import partial_date

DORIAN_GRAY = 13981
SAKI_PSEUDONYM = 400682  # "'Saki'", a variant name of Saki (1204)


def test_partial_date():
    assert partial_date("1890-07-00") == ("1890-07", 1890, "known")
    assert partial_date("1890-00-00") == ("1890", 1890, "known")
    assert partial_date("1965-12-01") == ("1965-12-01", 1965, "known")
    assert partial_date("0000-00-00") == (None, None, "unknown")
    assert partial_date("8888-00-00") == (None, None, "unpublished")
    assert partial_date("9999-00-00") == (None, None, "forthcoming")
    assert partial_date(None) == (None, None, "unknown")


def test_openapi_lists_only_api_routes(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/v1/authors/{author_id}" in paths
    assert all(p.startswith("/api/v1/") for p in paths)
    assert client.get("/api/docs").status_code == 200


def test_title(client):
    t = client.get(f"/api/v1/titles/{DORIAN_GRAY}").json()
    assert t["title"] == "The Picture of Dorian Gray"
    assert (t["date"], t["year"], t["date_status"]) == ("1890-07", 1890, "known")
    assert t["authors"] == [{"id": 1599, "name": "Oscar Wilde"}]
    assert any(link["label"].startswith("Wikipedia") for link in t["links"])
    assert t["variants"] and all(v["year"] for v in t["variants"])
    assert t["page_url"].endswith(f"/title/{DORIAN_GRAY}")


def test_note_links_are_absolute(client):
    note = client.get("/api/v1/titles/78").json()["note"]
    assert 'href="http://testserver/author/name/' in note
    assert 'href="/' not in note


def test_author_and_series_tree(client):
    a = client.get("/api/v1/authors/30").json()  # Frank Herbert
    assert a["name"] == "Frank Herbert"
    assert a["birth_date"] == "1920-10-08"
    assert any(c["type"] == "NOVEL" for c in a["title_counts"])
    universe = next(s for s in a["series"] if s["name"] == "Dune Universe")
    dune = next(s for s in universe["children"] if s["name"] == "Dune")
    assert dune["title_count"] > 0 and dune["first_year"] == 1963


def test_author_titles_paging_and_pseudonym(client):
    page = client.get(f"/api/v1/authors/{SAKI_PSEUDONYM}/titles?limit=2").json()
    assert page["total"] == 5 and len(page["items"]) == 2
    first = page["items"][0]
    assert first["variant_of"]["authors"] == [{"id": 1204, "name": "Saki"}]
    rest = client.get(f"/api/v1/authors/{SAKI_PSEUDONYM}/titles?limit=2&offset=2").json()["items"]
    assert not {i["id"] for i in page["items"]} & {i["id"] for i in rest}

    novels = client.get("/api/v1/authors/30/titles?type=NOVEL&limit=100").json()
    assert novels["items"] and all(i["type"] == "NOVEL" for i in novels["items"])
    assert novels["total"] == next(
        c["count"] for c in client.get("/api/v1/authors/30").json()["title_counts"] if c["type"] == "NOVEL"
    )


def test_series(client):
    s = client.get("/api/v1/series/1").json()
    assert s["name"] == "Chronicles of Aten" and s["title_count"] == 2
    items = client.get("/api/v1/series/1/titles").json()["items"]
    assert [i["position"] for i in items] == ["1", "2"]


def test_search(client):
    r = client.get("/api/v1/search?q=dune&limit=3").json()
    assert set(r) == {"query", "authors", "series", "titles"}
    assert r["titles"][0]["id"] == 2036
    only = client.get("/api/v1/search?q=saki&type=author&exact=true").json()
    assert set(only) == {"query", "authors"}
    assert [a["id"] for a in only["authors"]] == [1204]


def test_status(client):
    s = client.get("/api/v1/status").json()
    assert set(s) >= {"stale", "imported_at", "data_as_of", "import_age_days", "max_age_days"}


def test_errors_are_json(client):
    r = client.get("/api/v1/authors/999999999")
    assert r.status_code == 404 and r.json() == {"detail": "No author with that id"}
    assert client.get("/api/v1/titles/abc").status_code == 422
    assert client.get("/api/v1/authors/30/titles?limit=101").status_code == 422
    assert client.get("/api/v1/authors/30/titles?type=BOGUS").status_code == 422
    assert client.get("/api/v1/search").status_code == 422
