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
