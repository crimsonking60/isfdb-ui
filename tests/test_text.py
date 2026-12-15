from isfdb_ui.text import format_date, like_escape, render_note, to_db_text, unescape, year_of


def test_entities_round_trip():
    assert unescape("Karel &#268;apek") == "Karel Čapek"
    assert to_db_text("Karel Čapek") == "Karel &#268;apek"
    assert to_db_text("Café €") == "Café €"  # cp1252 characters stay as they are


def test_partial_dates():
    assert format_date("1969-03-00") == "March 1969"
    assert format_date("1969-00-00") == "1969"
    assert format_date("1929-10-21") == "21 October 1929"
    assert format_date("0000-00-00") == "unknown"
    assert format_date("8888-00-00") == "unpublished"
    assert year_of("1969-03-00") == "1969"
    assert year_of("0000-00-00") == ""


def test_like_escape():
    assert like_escape("100%_a\\b") == "100\\%\\_a\\\\b"


def test_note_templates_and_links():
    html = render_note("<br>Son of {{A|Jane Doe}}.{{BREAK}}%%A,John Roe%% <a href='http://www.isfdb.org/cgi-bin/title.cgi?42'>t</a>")
    assert html.startswith("Son of")
    assert 'href="/author/name/Jane%20Doe"' in html
    assert 'href="/author/name/John%20Roe"' in html
    assert 'href="/title/42"' in html
    assert "<br>" in html


def test_note_is_sanitized():
    html = render_note('<script>alert(1)</script><a href="javascript:alert(1)" onclick="x()">x</a><i>ok</i>')
    assert "<script" not in html and "javascript:" not in html and "onclick" not in html
    assert "<i>ok</i>" in html


def test_empty_note():
    assert render_note("") is None
    assert render_note(None) is None
