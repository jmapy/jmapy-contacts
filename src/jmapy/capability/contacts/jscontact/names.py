# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from typing import Self, final

from jmapy.models import ID
from jmapy.orm import (
    NullDictReference,
    NullListReference,
    NullReference,
    Reference,
)

from .common import JSContactObject


@final
class NameComponentKind:
    """The parts a name has: a `NameComponent`'s ``kind`` (RFC 9553, 2.2.1.2)."""

    TITLE = "title"
    """An honorific, such as "Mr." or "Dr."."""
    GIVEN = "given"
    """A given name, also called the first or personal name."""
    GIVEN2 = "given2"
    """A further given name: a middle name, a patronymic."""
    SURNAME = "surname"
    """A surname, also called the last or family name."""
    SURNAME2 = "surname2"
    """A secondary surname, as in Spanish and Portuguese names."""
    CREDENTIAL = "credential"
    """A degree or qualification, such as "PhD"."""
    GENERATION = "generation"
    """What tells namesakes of a family apart, such as "Jr." or "III"."""
    SEPARATOR = "separator"
    """What to put between two other components, in an ordered name only."""


@final
class GrammaticalGender:
    """How to address an entity in a gendered language (RFC 9553, section 2.2.4)."""

    ANIMATE = "animate"
    COMMON = "common"
    FEMININE = "feminine"
    INANIMATE = "inanimate"
    MASCULINE = "masculine"
    NEUTER = "neuter"


@final
class TitleKind:
    """What a `Title` names: its ``kind`` (RFC 9553, section 2.2.5)."""

    TITLE = "title"
    """A job title or position. What a title without a kind is."""
    ROLE = "role"
    """A role, the function or part played in an organization."""


class NameComponent(JSContactObject):
    """A part of a name, such as the given name (RFC 9553, section 2.2.1.2)."""

    value: Reference[Self, str] = Reference(str)
    """The name, which may be several words, or the separator's characters."""
    kind: Reference[Self, str] = Reference(str)
    """Which part of the name it is: see `NameComponentKind`."""
    phonetic: NullReference[Self, str] = NullReference(str, default=None)
    """How to say it, in the script or system the `Name` says."""


class Name(JSContactObject):
    """
    The name of a card's entity (RFC 9553, section 2.2.1.1).

    It has `components`, `full` or both. The components should be in the order
    that reads as the full name, and `is_ordered` then must be True.
    """

    components: NullListReference[Self, NameComponent] = NullListReference(
        NameComponent, default=None
    )
    is_ordered: NullReference[Self, bool] = NullReference(bool, default=None)
    """
    Whether the components are in the order of the full name. None means False.
    Only an ordered name may have separators.
    """
    default_separator: NullReference[Self, str] = NullReference(str, default=None)
    """What to put between two components that have no separator of their own."""
    full: NullReference[Self, str] = NullReference(str, default=None)
    """The whole name as one string, such as "Mr. John Q. Public, Esq."."""
    sort_as: NullDictReference[Self, str, str] = NullDictReference(
        str, str, default=None
    )
    """
    What to sort the name by, for each kind of component it may be sorted by:
    ``{"surname": "Gogh", "given": "Vincent"}``.
    """
    phonetic_script: NullReference[Self, str] = NullReference(str, default=None)
    """The script of the components' `phonetic`, a subtag of RFC 5646."""
    phonetic_system: NullReference[Self, str] = NullReference(str, default=None)
    """The system of the components' `phonetic`: see `.PhoneticSystem`."""


class Nickname(JSContactObject):
    """A name used in place of the entity's own (RFC 9553, section 2.2.2)."""

    name: Reference[Self, str] = Reference(str)
    contexts: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Where to use it: see `.Context`."""
    pref: NullReference[Self, int] = NullReference(int, default=None)
    """Its place among the nicknames, 1 to 100: the lowest is preferred."""


class OrgUnit(JSContactObject):
    """A unit of an organization, such as a department (RFC 9553, section 2.2.3)."""

    name: Reference[Self, str] = Reference(str)
    sort_as: NullReference[Self, str] = NullReference(str, default=None)
    """What to sort it by among the units of the same level."""


class Organization(JSContactObject):
    """
    A company or organization the entity belongs to (RFC 9553, section 2.2.3).

    It has a `name`, `units` or both.
    """

    name: NullReference[Self, str] = NullReference(str, default=None)
    units: NullListReference[Self, OrgUnit] = NullListReference(OrgUnit, default=None)
    """Its units the entity is in, from the highest to the lowest."""
    sort_as: NullReference[Self, str] = NullReference(str, default=None)
    """What to sort it by among organizations."""
    contexts: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Where it applies: see `.Context`."""


class Pronouns(JSContactObject):
    """The pronouns to speak of the entity with (RFC 9553, section 2.2.4)."""

    pronouns: Reference[Self, str] = Reference(str)
    """In any form, such as "they/them" or "xe/xir"."""
    contexts: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Where to use them: see `.Context`."""
    pref: NullReference[Self, int] = NullReference(int, default=None)
    """Their place among the pronouns, 1 to 100: the lowest is preferred."""


class SpeakToAs(JSContactObject):
    """
    How to address or refer to the entity (RFC 9553, section 2.2.4).

    It has a `grammatical_gender`, `pronouns` or both.
    """

    grammatical_gender: NullReference[Self, str] = NullReference(str, default=None)
    """For salutations and the like: see `GrammaticalGender`."""
    pronouns: NullDictReference[Self, ID, Pronouns] = NullDictReference(
        ID, Pronouns, default=None
    )


class Title(JSContactObject):
    """A job title or role of the entity (RFC 9553, section 2.2.5)."""

    name: Reference[Self, str] = Reference(str)
    kind: NullReference[Self, str] = NullReference(str, default=None)
    """A title or a role: see `TitleKind`. None means a title."""
    organization_id: NullReference[Self, ID] = NullReference(ID, default=None)
    """The key, in the card's `organizations`, of the one it is held in."""
