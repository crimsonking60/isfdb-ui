"""Tests against the local ISFDB database. Ids are stable ISFDB record ids."""

from isfdb_ui.queries import authors, search, series, titles

LE_GUIN, KING, BACHMAN = 37, 70, 2279
LEFT_HAND, HAINISH = 7662, 298


def test_author(db):
    a = authors.get_author(LE_GUIN)
    assert a["name"] == "Ursula K. Le Guin"
    assert a["birthdate"] == "21 October 1929"
    assert a["note"]


def test_pseudonyms_both_ways(db):
    assert any(n["id"] == BACHMAN for n in authors.get_author(KING)["alternate_names"])
    assert any(n["id"] == KING for n in authors.get_author(BACHMAN)["real_names"])


def test_bibliography_folds_variants(db):
    novels = authors.bibliography(LE_GUIN, "NOVEL", 100)
    left_hand = next(e for e in novels if e["id"] == LEFT_HAND)
    assert left_hand["year"] == "1969"
    assert left_hand["series"]["id"] == HAINISH
    assert left_hand["variants"]
    assert all(e["parent_id"] is None for e in novels)


def test_pseudonym_bibliography_points_to_parent(db):
    novels = authors.bibliography(BACHMAN, "NOVEL", 100)
    assert novels and all(e["variant_of"] for e in novels)


def test_type_counts(db):
    counts = {c["type"]: c["count"] for c in authors.type_counts(LE_GUIN)}
    assert counts["NOVEL"] > 10


def test_unknown_ids(db):
    assert authors.get_author(0) is None
    assert titles.get_title(0) is None
    assert series.get_series(0) is None


def test_title(db):
    t = titles.get_title(LEFT_HAND)
    assert t["title"] == "The Left Hand of Darkness"
    assert t["authors"][0]["id"] == LE_GUIN
    assert t["series"]["id"] == HAINISH
    assert t["variants"]


def test_series(db):
    s = series.get_series(HAINISH)
    assert s["name"] == "Hainish"
    assert s["children"]
    assert LEFT_HAND in [e["id"] for e in series.series_titles(HAINISH, 200)]


def test_search(db):
    assert search.search_authors("le guin")[0]["id"] == LE_GUIN
    assert search.search_authors("Čapek")[0]["name"].endswith("Čapek")
    assert search.search_titles("left hand of darkness")[0]["id"] == LEFT_HAND
    assert search.search_titles("there will come soft rains")  # all stopwords but "soft"/"rains"
    assert search.search_titles("It")  # shorter than the full-text minimum
    assert search.search_series("hainish")[0]["id"] == HAINISH
    search.search_titles("100%_")  # LIKE wildcards are escaped; must not error


def test_author_series_tree(db):
    tree = authors.author_series(LE_GUIN)
    hainish = next(n for n in tree if n["id"] == HAINISH)
    assert hainish["count"] > 10 and hainish["first_year"] == "1964"
    assert any(c["name"] == "Yeowe and Werel" for c in hainish["children"])
    # Sub-series appear under their parent, not at the top level.
    assert all(n["parent"] is None or n["parent"] not in {m["id"] for m in tree} for n in tree)
    assert authors.author_series(0) == []


def test_stats(db):
    from isfdb_ui.queries import stats

    s = stats.get_stats()
    assert s["totals"]["authors"] > 100_000
    assert s["totals"]["titles"] > s["totals"]["variants"] > 0
    assert sum(r["count"] for r in s["by_type"]) == s["totals"]["titles"]
    assert s["by_language"][0]["label"] == "English"
    assert any(r["label"] == "1980s" for r in s["by_decade"])


def test_browse_letters(db):
    from isfdb_ui.queries import browse

    counts = {c["letter"]: c["count"] for c in browse.letter_counts()}
    assert sum(counts.values()) > 100_000
    page = browse.authors_by_letter("L", 100, 0)
    assert len(page) == 100 and all(a["sort_name"][0].upper() == "L" for a in page)
    assert browse.normalize_letter("q") == "Q" and browse.normalize_letter("ab") is None


def test_filing_key():
    from isfdb_ui.queries.browse import OTHER, filing_key

    assert filing_key("'Saki'") == ("S", "Saki")
    assert filing_key("'Abdallah") == ("A", "Abdallah")
    assert filing_key("@sennydoesarty") == ("S", "sennydoesarty")
    assert filing_key("&#268;apek") == ("C", "Čapek")
    assert filing_key("1968 Mazan")[0] == OTHER
    assert filing_key("&#1051;&#1077;")[0] == OTHER  # Cyrillic stays under #


def test_refiled_authors_are_listed_in_place(db):
    """'Saki' (400682) is filed under S between its neighbours, and paging covers every author once."""
    from isfdb_ui.queries import browse

    names = []
    offset = 0
    while page := browse.authors_by_letter("S", 1000, offset):
        names += page
        offset += 1000
    assert len(names) == browse.count_authors("S") == len({a["id"] for a in names})
    i = next(i for i, a in enumerate(names) if a["id"] == 400682)
    assert names[i]["sort_name"] == "Saki"
    assert names[i - 1]["sort_name"].casefold() <= "saki" <= names[i + 1]["sort_name"].casefold()
    assert all(a["id"] != 400682 for a in browse.authors_by_letter("other", 1000, 0))


def test_chronology_counts(db):
    from isfdb_ui.queries import chrono

    years = chrono.year_counts()
    assert years[1969] > 1000
    assert sum(y["count"] for y in chrono.years_in_decade(1960)) == next(
        d["count"] for d in chrono.decades() if d["decade"] == 1960
    )
    novels = chrono.titles_in_year(1969, "NOVEL", 500, 0)
    assert LEFT_HAND in [t["id"] for t in novels]
    assert chrono.count_titles(1969, "NOVEL") == next(c["count"] for c in chrono.type_counts(1969) if c["type"] == "NOVEL")


def test_title_web_links(db):
    from isfdb_ui.queries.common import link_label

    dorian = titles.get_title(13981)  # The Picture of Dorian Gray
    assert {"url": "https://en.wikipedia.org/wiki/The_Picture_of_Dorian_Gray", "label": "Wikipedia (en)"} in dorian["links"]
    assert link_label("http://www.sf-encyclopedia.com/entry/x") == "sf-encyclopedia.com"
    assert all(link["url"].startswith("http") for link in authors.get_author(LE_GUIN)["links"])
