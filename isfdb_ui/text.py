"""Text helpers for ISFDB data.

ISFDB stores text in latin1 (really cp1252) columns. Characters outside that
set are stored as numeric HTML entities (e.g. "Karel &#268;apek"), so names
and titles must be unescaped for display, and search input must be escaped
the same way before it is compared with the database.
"""

import html
import re
from urllib.parse import quote

import nh3

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def unescape(value: str | None) -> str | None:
    """Turn stored HTML entities into real characters."""
    if value is None:
        return None
    return html.unescape(value)


def to_db_text(value: str) -> str:
    """Encode characters the database can't hold as numeric entities, as ISFDB does."""
    out = []
    for ch in value:
        try:
            ch.encode("cp1252")
            out.append(ch)
        except UnicodeEncodeError:
            out.append(f"&#{ord(ch)};")
    return "".join(out)


def like_escape(value: str) -> str:
    """Escape LIKE wildcards in user input."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def format_date(value: str | None) -> str:
    """Format ISFDB partial dates: '1969-03-00' -> 'March 1969'."""
    if not value or value.startswith("0000"):
        return "unknown"
    if value.startswith("8888"):
        return "unpublished"
    if value.startswith("9999"):
        return "forthcoming"
    parts = value.split("-")
    if len(parts) != 3:
        return value
    year, month, day = parts
    if month == "00":
        return year
    month_name = MONTHS[int(month) - 1] if 1 <= int(month) <= 12 else month
    if day == "00":
        return f"{month_name} {year}"
    return f"{int(day)} {month_name} {year}"


def partial_date(value: str | None) -> tuple[str | None, int | None, str]:
    """Split an ISFDB date into (ISO-style partial date, year, status).

    '1890-07-00' -> ('1890-07', 1890, 'known'); '0000-00-00' -> (None, None, 'unknown');
    '8888-00-00' -> (None, None, 'unpublished'); '9999-00-00' -> (None, None, 'forthcoming').
    """
    if not value or value.startswith("0000"):
        return None, None, "unknown"
    if value.startswith("8888"):
        return None, None, "unpublished"
    if value.startswith("9999"):
        return None, None, "forthcoming"
    parts = value.split("-")
    if len(parts) != 3 or not parts[0].isdigit():
        return None, None, "unknown"
    year, month, day = parts
    if month in ("", "00"):
        return year, int(year), "known"
    if day in ("", "00"):
        return f"{year}-{month}", int(year), "known"
    return f"{year}-{month}-{day}", int(year), "known"


def year_of(value: str | None) -> str:
    """Year part of an ISFDB date, or '' if unknown/unpublished."""
    if not value or value[:4] in ("0000", "8888", "9999"):
        return ""
    return value[:4]


# --- Notes -----------------------------------------------------------------

ALLOWED_TAGS = {
    "a", "b", "i", "em", "strong", "u", "p", "br", "ul", "ol", "li",
    "blockquote", "cite", "sup", "sub", "small", "span", "div",
}

_TEMPLATE_RE = re.compile(r"\{\{([^{}|]+)((?:\|[^{}]*)?)\}\}")
_OLD_AUTHOR_RE = re.compile(r"%%A,([^%]+)%%")
_LEADING_BREAKS_RE = re.compile(r"^(\s|<br\s*/?>)+", re.IGNORECASE)
# Links into isfdb.org that have a local page here.
_ISFDB_LINK_RE = re.compile(
    r"https?://(?:www\.)?isfdb\.org/cgi-bin/(title|ea|pe)\.cgi\?(\d+)\b", re.IGNORECASE
)
_LOCAL_PATHS = {"title": "/title/", "ea": "/author/", "pe": "/series/"}


def _author_link(name: str) -> str:
    name = name.strip()
    return f'<a href="/author/name/{quote(html.unescape(name), safe="")}">{name}</a>'


def _series_link(name: str) -> str:
    name = name.strip()
    return f'<a href="/series/name/{quote(html.unescape(name), safe="")}">{name}</a>'


def _render_template(m: re.Match) -> str:
    name = m.group(1).strip().lower()
    args = [a.strip() for a in m.group(2).split("|")[1:]] if m.group(2) else []
    if name == "break":
        return "<br>"
    if name == "incomplete":
        return "<i>(incomplete)</i>"
    if not args:
        return ""
    if name == "a":
        return _author_link(args[0])
    if name == "s":
        return _series_link(args[0])
    if name == "tr":
        return "Translated by " + ", ".join(_author_link(a) for a in args)
    if name == "narrator":
        return "Narrated by " + ", ".join(_author_link(a) for a in args)
    # Publishers, identifiers (LCCN, OCLC, ASIN, ...) and anything unknown: show the value.
    return args[-1]


def render_note(value: str | None) -> str | None:
    """Turn an ISFDB note into safe HTML: expand wiki-style templates, then sanitize."""
    if not value or not value.strip():
        return None
    out = _OLD_AUTHOR_RE.sub(lambda m: _author_link(m.group(1)), value)
    out = _TEMPLATE_RE.sub(_render_template, out)
    out = out.replace("\n\n", "<br><br>")
    out = _ISFDB_LINK_RE.sub(lambda m: _LOCAL_PATHS[m.group(1).lower()] + m.group(2), out)
    out = _LEADING_BREAKS_RE.sub("", out)
    return nh3.clean(
        out,
        tags=ALLOWED_TAGS,
        attributes={"a": {"href", "title"}},
        url_schemes={"http", "https"},
        link_rel="noopener noreferrer",
    )
