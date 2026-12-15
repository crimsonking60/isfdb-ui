"""Response models for the JSON API. They define the OpenAPI schema shown at /api/docs."""

from datetime import datetime
from enum import Enum
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field

from ..queries.common import TITLE_TYPES

TitleType = Enum("TitleType", {t: t for t in TITLE_TYPES}, type=str)
TitleType.__doc__ = "ISFDB title type."

DateStatus = Literal["known", "unknown", "unpublished", "forthcoming"]


class Error(BaseModel):
    detail: str = Field(examples=["No author with that id"])


class Ref(BaseModel):
    """A reference to an author or series."""

    id: int
    name: str


class Link(BaseModel):
    url: str
    label: str = Field(description="Short label, e.g. 'Wikipedia (en)' or the site's host name.")


class SeriesRef(BaseModel):
    id: int
    name: str
    position: str | None = Field(None, description="Number within the series, e.g. '3' or '2.5'.")


class TitleRef(BaseModel):
    """A title in brief."""

    id: int
    title: str
    type: str = Field(description="ISFDB title type, e.g. NOVEL or SHORTFICTION.")
    type_label: str = Field(description="Readable type, e.g. 'Short fiction'.")
    date: str | None = Field(
        None,
        description="First publication date, as precise as known: 'YYYY', 'YYYY-MM' or 'YYYY-MM-DD'. "
        "Null when not known, unpublished or forthcoming (see date_status).",
        examples=["1890-07"],
    )
    year: int | None = Field(None, examples=[1890])
    date_status: DateStatus = "known"
    language: str | None = None
    authors: list[Ref] = []


class Title(TitleRef):
    parent_id: int | None = Field(None, description="Set when this title is a variant of another title.")
    length: str | None = Field(None, description="Short fiction length: novella, novelette or short story.")
    translator: str | None = None
    synopsis: str | None = Field(None, description="Sanitized HTML; links are absolute.")
    note: str | None = Field(None, description="Sanitized HTML; links are absolute.")
    flags: list[str] = Field([], description="E.g. 'Juvenile', 'Novelization', 'Non-genre', 'Graphic format'.")
    series: SeriesRef | None = None
    variant_of: TitleRef | None = Field(None, description="The parent title, for a variant.")
    variants: list[TitleRef] = Field([], description="Translations, retitlings and pseudonymous versions.")
    subjects: list[Ref] = Field([], description="For reviews and essays: the authors written about.")
    interviewees: list[Ref] = []
    reviewed_titles: list[TitleRef] = Field([], description="For a review: the titles it reviews.")
    links: list[Link] = []
    page_url: str = Field(description="This title's page in the HTML front end.")


class AuthorTitle(TitleRef):
    """An entry in an author's bibliography."""

    parent_id: int | None = None
    length: str | None = None
    series: SeriesRef | None = None
    variant_of: TitleRef | None = Field(
        None, description="Set when the entry is a variant credited to this author, e.g. under a pseudonym."
    )
    variants: list[TitleRef] = []


class SeriesTitle(TitleRef):
    """An entry in a series."""

    parent_id: int | None = None
    length: str | None = None
    position: str | None = Field(None, description="Number within the series.")


class TypeCount(BaseModel):
    type: str
    label: str
    count: int


class AuthorSeries(BaseModel):
    """A series the author has titles in, with its sub-series."""

    id: int
    name: str
    title_count: int = Field(description="The author's titles in this series (0 for a parent series "
                                         "included only to hold sub-series).")
    total_titles: int = Field(description="All titles in the series.")
    first_year: int | None = Field(None, description="Year of the author's first title in it.")
    children: list["AuthorSeries"] = []


class Author(BaseModel):
    id: int
    name: str
    legal_name: str | None = None
    birthplace: str | None = None
    birth_date: str | None = Field(None, description="'YYYY', 'YYYY-MM' or 'YYYY-MM-DD'.", examples=["1854-10-16"])
    death_date: str | None = None
    language: str | None = None
    image: str | None = Field(None, description="URL of a photo, when ISFDB has one.")
    note: str | None = Field(None, description="Sanitized HTML; links are absolute.")
    alternate_names: list[Ref] = Field([], description="Pseudonyms and other names this author used.")
    real_names: list[Ref] = Field([], description="For a pseudonym: the author(s) behind it.")
    other_spellings: list[str] = Field([], description="Transliterations and other spellings of the name.")
    links: list[Link] = []
    title_counts: list[TypeCount] = Field([], description="Bibliography size per title type.")
    series: list[AuthorSeries] = []
    page_url: str


class SubSeries(BaseModel):
    id: int
    name: str
    position: int | None = None


class Series(BaseModel):
    id: int
    name: str
    note: str | None = Field(None, description="Sanitized HTML; links are absolute.")
    parents: list[Ref] = Field([], description="Parent series, outermost first.")
    children: list[SubSeries] = []
    other_names: list[str] = []
    title_count: int
    links: list[Link] = []
    page_url: str


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    total: int = Field(description="Number of items in the whole list.")
    limit: int
    offset: int
    items: list[T]


class AuthorMatch(BaseModel):
    id: int
    name: str
    born: int | None = None
    died: int | None = None


class SearchResults(BaseModel):
    query: str
    authors: list[AuthorMatch] | None = Field(None, description="Absent unless authors were searched.")
    series: list[Ref] | None = Field(None, description="Absent unless series were searched.")
    titles: list[TitleRef] | None = Field(None, description="Absent unless titles were searched.")


class Status(BaseModel):
    stale: bool = Field(description="True when the last import is older than max_age_days.")
    imported_at: datetime | None = Field(None, description="When the database was last loaded (local time).")
    data_as_of: datetime | None = Field(None, description="Newest edit in the imported data.")
    import_age_days: int | None = None
    max_age_days: int
