# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

"""
The objects of JSContact (RFC 9553) that a contact card is made of.

Each module has the objects of one section of the RFC, and the values its
enumerations name. `ContactCard`, in `jmapy.capability.contacts`, is the card
itself.
"""

from .additional import (
    Anniversary,
    AnniversaryDate,
    AnniversaryKind,
    Author,
    Note,
    PartialDate,
    PersonalInfo,
    PersonalInfoKind,
    PersonalInfoLevel,
    Timestamp,
)
from .addresses import Address, AddressComponent, AddressComponentKind
from .common import Context, JSContactObject, PhoneticSystem, Resource
from .contact import EmailAddress, LanguagePref, OnlineService, Phone, PhoneFeature
from .metadata import CardKind, Relation, RelationType
from .names import (
    GrammaticalGender,
    Name,
    NameComponent,
    NameComponentKind,
    Nickname,
    Organization,
    OrgUnit,
    Pronouns,
    SpeakToAs,
    Title,
    TitleKind,
)
from .resources import (
    CryptoKey,
    Directory,
    DirectoryKind,
    Link,
    LinkKind,
    Media,
    MediaKind,
)
from .scheduling import Calendar, CalendarKind, SchedulingAddress

__all__ = (
    "Address",
    "AddressComponent",
    "AddressComponentKind",
    "Anniversary",
    "AnniversaryDate",
    "AnniversaryKind",
    "Author",
    "Calendar",
    "CalendarKind",
    "CardKind",
    "Context",
    "CryptoKey",
    "Directory",
    "DirectoryKind",
    "EmailAddress",
    "GrammaticalGender",
    "JSContactObject",
    "LanguagePref",
    "Link",
    "LinkKind",
    "Media",
    "MediaKind",
    "Name",
    "NameComponent",
    "NameComponentKind",
    "Nickname",
    "Note",
    "OnlineService",
    "OrgUnit",
    "Organization",
    "PartialDate",
    "PersonalInfo",
    "PersonalInfoKind",
    "PersonalInfoLevel",
    "Phone",
    "PhoneFeature",
    "PhoneticSystem",
    "Pronouns",
    "Relation",
    "RelationType",
    "Resource",
    "SchedulingAddress",
    "SpeakToAs",
    "Timestamp",
    "Title",
    "TitleKind",
)
