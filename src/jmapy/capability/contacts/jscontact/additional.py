# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from typing import Annotated, Literal, Self, cast, final

from jmapy.models import UTCDate
from jmapy.orm import NullReference, Reference
from pydantic import Discriminator, Tag

from .addresses import Address
from .common import JSContactObject


@final
class AnniversaryKind:
    """What an `Anniversary` is of: its ``kind`` (RFC 9553, section 2.8.1)."""

    BIRTH = "birth"
    DEATH = "death"
    WEDDING = "wedding"


@final
class PersonalInfoKind:
    """What a `PersonalInfo` is: its ``kind`` (RFC 9553, section 2.8.4)."""

    EXPERTISE = "expertise"
    """A field of expertise, or a credential."""
    HOBBY = "hobby"
    INTEREST = "interest"


@final
class PersonalInfoLevel:
    """How expert or engaged the entity is: a `PersonalInfo`'s ``level`` (2.8.4)."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class PartialDate(JSContactObject):
    """
    A date of the Gregorian calendar, or a part of one (RFC 9553, section 2.8.1).

    A whole date, a year, a month of a year, or a day of a month: a `month`
    needs a `year` or a `day` with it, and a `day` needs a `month`.
    """

    year: NullReference[Self, int] = NullReference(int, default=None)
    month: NullReference[Self, int] = NullReference(int, default=None)
    """From 1 to 12."""
    day: NullReference[Self, int] = NullReference(int, default=None)
    """From 1 to 31."""
    calendar_scale: NullReference[Self, str] = NullReference(str, default=None)
    """
    The calendar the date is observed in, by its CLDR name in lower case, such
    as ``hebrew``. The year, month and day are of the Gregorian calendar still.
    """


class Timestamp(JSContactObject):
    """A moment, to the second (RFC 9553, section 2.8.1)."""

    # Not the type its property has by default, so it must say what it is
    # (RFC 9553, section 1.3.4): an object made here does.
    data_type: Reference[Self, Literal["Timestamp"]] = Reference(  # pyright: ignore[reportIncompatibleVariableOverride]
        Literal["Timestamp"], attr_name="@type", init=False
    )
    """Its ``@type``."""
    utc: Reference[Self, UTCDate] = Reference(UTCDate)


def _date_type(value: object) -> str:
    """Tell a Timestamp, which says it is one, from a PartialDate, which needn't."""
    if isinstance(value, dict):
        found = cast("dict[str, object]", value).get("@type")
    else:
        found = cast("dict[str, object]", getattr(value, "__dict__", {})).get("@type")
    return "Timestamp" if found == "Timestamp" else "PartialDate"


type AnniversaryDate = Annotated[
    Annotated[PartialDate, Tag("PartialDate")] | Annotated[Timestamp, Tag("Timestamp")],
    Discriminator(_date_type),
]
"""
When an anniversary is: a `PartialDate`, or a `Timestamp`.

An object from the server is a Timestamp if its ``@type`` says so, and a
PartialDate otherwise, the default of the property (RFC 9553, section 2.8.1).
"""


class Anniversary(JSContactObject):
    """A memorable date of the entity's, such as a birthday (RFC 9553, 2.8.1)."""

    kind: Reference[Self, str] = Reference(str)
    """What it is of: see `AnniversaryKind`."""
    date: Reference[Self, AnniversaryDate] = Reference(AnniversaryDate)
    place: NullReference[Self, Address] = NullReference(Address, default=None)
    """Where it took place, such as the place of birth."""


class Author(JSContactObject):
    """Who wrote a note (RFC 9553, section 2.8.3)."""

    name: NullReference[Self, str] = NullReference(str, default=None)
    uri: NullReference[Self, str] = NullReference(str, default=None)
    """What identifies them, such as a ``mailto:`` URI."""


class Note(JSContactObject):
    """A note about the entity, in free text (RFC 9553, section 2.8.3)."""

    note: Reference[Self, str] = Reference(str)
    created: NullReference[Self, UTCDate] = NullReference(UTCDate, default=None)
    """When it was written."""
    author: NullReference[Self, Author] = NullReference(Author, default=None)


class PersonalInfo(JSContactObject):
    """
    Something the entity knows or likes (RFC 9553, section 2.8.4).

    A field of expertise, a hobby or an interest.
    """

    kind: Reference[Self, str] = Reference(str)
    """What it is: see `PersonalInfoKind`."""
    value: Reference[Self, str] = Reference(str)
    level: NullReference[Self, str] = NullReference(str, default=None)
    """How expert or engaged the entity is: see `PersonalInfoLevel`."""
    list_as: NullReference[Self, int] = NullReference(int, default=None)
    """Its place, from 1, among the card's information of the same kind."""
    label: NullReference[Self, str] = NullReference(str, default=None)
    """A label to show with it."""
