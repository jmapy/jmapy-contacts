# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

import datetime as dt
from typing import TYPE_CHECKING, Any, Literal, Self

from jmapy.models import ID, UTCDate
from jmapy.orm import (
    CopyableData,
    DictReference,
    NullDictReference,
    NullReference,
    QueryableData,
    QueryChangableData,
    Reference,
    SettableData,
)
from jmapy.orm.base import utc_date
from jmapy.orm.filtering import Comparator, FilterCondition
from jmapy.repository import CachableDataType

from .jscontact import (
    Address,
    Anniversary,
    Calendar,
    CryptoKey,
    Directory,
    EmailAddress,
    JSContactObject,
    LanguagePref,
    Link,
    Media,
    Name,
    Nickname,
    Note,
    OnlineService,
    Organization,
    PersonalInfo,
    Phone,
    Relation,
    SchedulingAddress,
    SpeakToAs,
    Title,
)

VERSION = "1.0"
"""The version of JSContact a card made here is of (RFC 9553, section 1.9.2)."""


class ContactCard(
    CachableDataType,
    QueryableData,
    QueryChangableData,
    SettableData,
    CopyableData,
    JSContactObject,
):
    """
    A person, an organization or a group of them (RFC 9610, section 3).

    It is a JSContact Card (RFC 9553, section 2), kept in one address book or
    more: `address_book_ids` is all a new card must be given. Give it a `uid`
    too, such as ``f"urn:uuid:{uuid.uuid4()}"``, which RFC 9553 requires and
    a server may or may not make up. No two cards of an account have the same,
    and Stalwart refuses to change one. Everything else is optional: what a
    card doesn't have reads as None.

    A card of `kind` ``"group"`` is a group, and its `members` are the uids of
    the cards in it, which may be in any account (section 3).

    Most properties are maps of objects by ids the client chooses, such as
    ``emails={"e1": EmailAddress(address="joe@example.com")}``. A patch can
    name one entry, ``ContactCard.emails["e1"]``, or a property of one,
    ``ContactCard.emails["e1"]["address"]``, and None removes what it names.

    ``await session.add_repo(ContactCard)`` keeps a copy of them all.
    """

    # The properties RFC 9610 adds to the Card (section 3). The rest are RFC
    # 9553's, in its order, and optional but for the three it makes mandatory:
    # `@type` and `version`, which a card made here always has, and `uid`.
    address_book_ids: DictReference[Self, ID, bool] = DictReference(ID, bool)
    """The address books it is in, at least one: each id with the value True."""
    # The server sets it, so a create leaves it out. It can be given all the
    # same, for ContactCard/copy, whose create names the card to copy by it
    # (RFC 8620, section 5.4). The default only makes it optional: nothing is
    # sent for it unless it is given.
    id: Reference[Self, ID] = Reference(ID, default=...)  # pyright: ignore[reportIncompatibleVariableOverride]
    """Set by the server. Give it only to `copy`, as the card to copy."""

    # Metadata (RFC 9553, section 2.1)
    data_type: Reference[Self, Literal["Card"]] = Reference(  # pyright: ignore[reportIncompatibleVariableOverride]
        Literal["Card"], attr_name="@type", init=False
    )
    """Its ``@type``."""
    version: Reference[Self, str] = Reference(str, default=VERSION)
    """The version of JSContact it is of."""
    created: NullReference[Self, UTCDate] = NullReference(UTCDate, default=None)
    """When it was made. The client's to set: Stalwart doesn't."""
    kind: NullReference[Self, str] = NullReference(str, default=None)
    """What it stands for: see `.CardKind`. None means an individual."""
    language: NullReference[Self, str] = NullReference(str, default=None)
    """The language its text is in, a tag of RFC 5646 such as ``en``."""
    members: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """The cards of a group: the uid of each, with the value True."""
    prod_id: NullReference[Self, str] = NullReference(str, default=None)
    """The product that made it."""
    related_to: NullDictReference[Self, str, Relation] = NullDictReference(
        str, Relation, default=None
    )
    """The cards its entity is related to, and how, by the uid of each."""
    uid: NullReference[Self, str] = NullReference(str, default=None)
    """
    What names it across accounts and systems, best a ``urn:uuid:``. None only
    on a card the server keeps without one, as Stalwart 0.16 does of one
    created without.
    """
    updated: NullReference[Self, UTCDate] = NullReference(UTCDate, default=None)
    """When it last changed. The client's to set: Stalwart doesn't."""

    # Name and organization (section 2.2)
    name: NullReference[Self, Name] = NullReference(Name, default=None)
    nicknames: NullDictReference[Self, ID, Nickname] = NullDictReference(
        ID, Nickname, default=None
    )
    organizations: NullDictReference[Self, ID, Organization] = NullDictReference(
        ID, Organization, default=None
    )
    speak_to_as: NullReference[Self, SpeakToAs] = NullReference(SpeakToAs, default=None)
    titles: NullDictReference[Self, ID, Title] = NullDictReference(
        ID, Title, default=None
    )

    # Contact (section 2.3)
    emails: NullDictReference[Self, ID, EmailAddress] = NullDictReference(
        ID, EmailAddress, default=None
    )
    online_services: NullDictReference[Self, ID, OnlineService] = NullDictReference(
        ID, OnlineService, default=None
    )
    phones: NullDictReference[Self, ID, Phone] = NullDictReference(
        ID, Phone, default=None
    )
    preferred_languages: NullDictReference[Self, ID, LanguagePref] = NullDictReference(
        ID, LanguagePref, default=None
    )

    # Calendaring and scheduling (section 2.4)
    calendars: NullDictReference[Self, ID, Calendar] = NullDictReference(
        ID, Calendar, default=None
    )
    scheduling_addresses: NullDictReference[Self, ID, SchedulingAddress] = (
        NullDictReference(ID, SchedulingAddress, default=None)
    )

    # Addresses (section 2.5)
    addresses: NullDictReference[Self, ID, Address] = NullDictReference(
        ID, Address, default=None
    )

    # Resources (section 2.6)
    crypto_keys: NullDictReference[Self, ID, CryptoKey] = NullDictReference(
        ID, CryptoKey, default=None
    )
    directories: NullDictReference[Self, ID, Directory] = NullDictReference(
        ID, Directory, default=None
    )
    links: NullDictReference[Self, ID, Link] = NullDictReference(ID, Link, default=None)
    media: NullDictReference[Self, ID, Media] = NullDictReference(
        ID, Media, default=None
    )

    # Multilingual (section 2.7)
    localizations: NullDictReference[Self, str, dict[str, Any]] = NullDictReference(
        str, dict[str, Any], default=None
    )
    """
    The card in other languages: for each language tag, a patch of the
    properties that differ in it, such as ``{"es": {"titles/t1/name": "..."}}``.
    Each is a PatchObject of RFC 9553, section 1.4.3, sent and read as it is.
    """

    # Additional (section 2.8)
    anniversaries: NullDictReference[Self, ID, Anniversary] = NullDictReference(
        ID, Anniversary, default=None
    )
    keywords: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Its tags or categories: each with the value True."""
    notes: NullDictReference[Self, ID, Note] = NullDictReference(ID, Note, default=None)
    personal_info: NullDictReference[Self, ID, PersonalInfo] = NullDictReference(
        ID, PersonalInfo, default=None
    )

    if not TYPE_CHECKING:
        # A type checker takes the constructor's arguments from the properties
        # above, as for every data type. This makes the default it reads for
        # `version` true: a Card must say which version of JSContact it is
        # (RFC 9553, section 2.1.2), and jmapy sends only what an object has.
        def __init__(self, **kwargs: Any) -> None:  # noqa: ANN401
            super().__init__(**{"version": VERSION, **kwargs})

    # The filters of ContactCard/query (RFC 9610, section 3.3.1). "uid" and
    # "kind" match the whole of the property, so ContactCard.uid == text and
    # ContactCard.kind == CardKind.GROUP are those. The others have a name of
    # their own: a property's would be taken, and they don't mean equality.
    @classmethod
    def in_address_book(cls, address_book_id: ID) -> FilterCondition:
        """Match the cards in the address book (``inAddressBook``)."""
        return FilterCondition("inAddressBook", address_book_id)

    @classmethod
    def has_member(cls, uid: str) -> FilterCondition:
        """Match the groups with the card of this `uid` in them (``hasMember``)."""
        return FilterCondition("hasMember", uid)

    @classmethod
    def created_before(cls, moment: dt.datetime) -> FilterCondition:
        """Match the cards whose `created` is before `moment` (``createdBefore``)."""
        return FilterCondition("createdBefore", utc_date(moment))

    @classmethod
    def created_after(cls, moment: dt.datetime) -> FilterCondition:
        """Match the cards whose `created` is `moment` or later (``createdAfter``)."""
        return FilterCondition("createdAfter", utc_date(moment))

    @classmethod
    def updated_before(cls, moment: dt.datetime) -> FilterCondition:
        """Match the cards whose `updated` is before `moment` (``updatedBefore``)."""
        return FilterCondition("updatedBefore", utc_date(moment))

    @classmethod
    def updated_after(cls, moment: dt.datetime) -> FilterCondition:
        """Match the cards whose `updated` is `moment` or later (``updatedAfter``)."""
        return FilterCondition("updatedAfter", utc_date(moment))

    # How text matches is the server's to decide (section 3.3.1). It should
    # ignore case, take each word of `text` as a token that must be there, and
    # take words in quotes as a phrase.
    @classmethod
    def text_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` anywhere in them (``text``)."""
        return FilterCondition("text", text)

    @classmethod
    def name_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` in the name, part or whole (``name``)."""
        return FilterCondition("name", text)

    @classmethod
    def given_name_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` in a given name (``name/given``)."""
        return FilterCondition("name/given", text)

    @classmethod
    def surname_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` in a surname (``name/surname``)."""
        return FilterCondition("name/surname", text)

    @classmethod
    def surname2_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` in a second surname (``name/surname2``)."""
        return FilterCondition("name/surname2", text)

    @classmethod
    def nickname_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` in a nickname (``nickname``)."""
        return FilterCondition("nickname", text)

    @classmethod
    def organization_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` in an organization's name (``organization``)."""
        return FilterCondition("organization", text)

    @classmethod
    def email_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` in an email address or its label (``email``)."""
        return FilterCondition("email", text)

    @classmethod
    def phone_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` in a phone number or its label (``phone``)."""
        return FilterCondition("phone", text)

    @classmethod
    def online_service_contains(cls, text: str) -> FilterCondition:
        """
        Match the cards with `text` in an online service (``onlineService``).

        In its service, uri, user or label.
        """
        return FilterCondition("onlineService", text)

    @classmethod
    def address_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` in an address, part or whole (``address``)."""
        return FilterCondition("address", text)

    @classmethod
    def note_contains(cls, text: str) -> FilterCondition:
        """Match the cards with `text` in a note (``note``)."""
        return FilterCondition("note", text)

    # The sorts of ContactCard/query (section 3.3.2). A server must have
    # "created" and "updated", which are properties: sort=[ContactCard.updated].
    # It should have these three, which are not: each is by the first component
    # of that kind in the name. Stalwart 1.3 answers them with unsupportedSort.
    @classmethod
    def by_given_name(
        cls, *, is_ascending: bool | None = None, collation: str | None = None
    ) -> Comparator:
        """Sort by given name (``name/given``)."""
        return Comparator("name/given", is_ascending, collation)

    @classmethod
    def by_surname(
        cls, *, is_ascending: bool | None = None, collation: str | None = None
    ) -> Comparator:
        """Sort by surname (``name/surname``)."""
        return Comparator("name/surname", is_ascending, collation)

    @classmethod
    def by_surname2(
        cls, *, is_ascending: bool | None = None, collation: str | None = None
    ) -> Comparator:
        """Sort by second surname (``name/surname2``)."""
        return Comparator("name/surname2", is_ascending, collation)
