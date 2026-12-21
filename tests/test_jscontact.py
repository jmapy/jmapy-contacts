# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

"""
The objects of JSContact: what each sends, and what it reads.

The examples of RFC 9553, object by object, are in test_specification.py.
"""

import datetime as dt

import pytest
from pydantic import TypeAdapter, ValidationError

from jmapy.capability.contacts import jscontact
from jmapy.capability.contacts.jscontact import (
    Address,
    AddressComponent,
    AddressComponentKind,
    Anniversary,
    AnniversaryKind,
    Author,
    Calendar,
    CalendarKind,
    CardKind,
    Context,
    CryptoKey,
    Directory,
    DirectoryKind,
    EmailAddress,
    GrammaticalGender,
    JSContactObject,
    Link,
    LinkKind,
    Media,
    MediaKind,
    Name,
    NameComponent,
    NameComponentKind,
    Nickname,
    Note,
    PartialDate,
    PersonalInfo,
    PersonalInfoKind,
    PersonalInfoLevel,
    PhoneFeature,
    PhoneticSystem,
    RelationType,
    Resource,
    Timestamp,
    TitleKind,
)

# The values each enumeration of RFC 9553 has, by the section that lists them.
# All may be extended, by a registration or by a vendor (sections 1.7.5 and
# 1.8.2), so the properties are strings and these are the names to use.
ENUMERATIONS = {
    # 1.5.1, and 2.5.1.1 for the two of an address
    Context: {"private", "work", "billing", "delivery"},
    # 1.5.4
    PhoneticSystem: {"ipa", "jyut", "piny"},
    # 2.1.4
    CardKind: {"individual", "group", "org", "location", "device", "application"},
    # 2.1.8
    RelationType: {
        "acquaintance",
        "agent",
        "child",
        "co-resident",
        "co-worker",
        "colleague",
        "contact",
        "crush",
        "date",
        "emergency",
        "friend",
        "kin",
        "me",
        "met",
        "muse",
        "neighbor",
        "parent",
        "sibling",
        "spouse",
        "sweetheart",
    },
    # 2.2.1.2
    NameComponentKind: {
        "title",
        "given",
        "given2",
        "surname",
        "surname2",
        "credential",
        "generation",
        "separator",
    },
    # 2.2.4
    GrammaticalGender: {
        "animate",
        "common",
        "feminine",
        "inanimate",
        "masculine",
        "neuter",
    },
    # 2.2.5
    TitleKind: {"title", "role"},
    # 2.3.3
    PhoneFeature: {
        "mobile",
        "voice",
        "text",
        "video",
        "main-number",
        "textphone",
        "fax",
        "pager",
    },
    # 2.4.1
    CalendarKind: {"calendar", "freeBusy"},
    # 2.5.1.2
    AddressComponentKind: {
        "room",
        "apartment",
        "floor",
        "building",
        "number",
        "name",
        "block",
        "subdistrict",
        "district",
        "locality",
        "region",
        "postcode",
        "country",
        "direction",
        "landmark",
        "postOfficeBox",
        "separator",
    },
    # 2.6.2
    DirectoryKind: {"directory", "entry"},
    # 2.6.3
    LinkKind: {"contact"},
    # 2.6.4
    MediaKind: {"photo", "sound", "logo"},
    # 2.8.1
    AnniversaryKind: {"birth", "death", "wedding"},
    # 2.8.4
    PersonalInfoKind: {"expertise", "hobby", "interest"},
    PersonalInfoLevel: {"high", "medium", "low"},
}


def test_the_values_of_each_enumeration() -> None:
    for constants, values in ENUMERATIONS.items():
        named = {
            value
            for name, value in vars(constants).items()  # pyright: ignore[reportAny]
            if not name.startswith("_")
        }
        assert named == values, constants.__name__
    # None is left out
    assert {constants.__name__ for constants in ENUMERATIONS} == {
        name
        for name in jscontact.__all__
        if name.endswith(("Kind", "Level", "System", "Feature", "Gender", "Context"))
        or name == "RelationType"
    }


def test_a_value_no_enumeration_names_is_read() -> None:
    # A vendor's (RFC 9553, section 1.8.2), which Stalwart accepts too
    component = TypeAdapter(NameComponent).validate_python(
        {"kind": "example.com:clan", "value": "Fraser"}
    )
    assert component.kind == "example.com:clan"


# In the International Phonetic Alphabet (RFC 9553, section 1.5.4)
GOGH = "/vɑŋ ɣɔx/"  # noqa: RUF001


def test_an_object_sends_what_it_was_given() -> None:
    name = Name(
        components=[
            NameComponent(kind=NameComponentKind.GIVEN, value="Vincent"),
            NameComponent(
                kind=NameComponentKind.SURNAME, value="van Gogh", phonetic=GOGH
            ),
        ],
        is_ordered=True,
        sort_as={NameComponentKind.SURNAME: "Gogh"},
        phonetic_system=PhoneticSystem.IPA,
    )
    assert name.to_dict() == {
        "components": [
            {"kind": "given", "value": "Vincent"},
            {"kind": "surname", "value": "van Gogh", "phonetic": GOGH},
        ],
        "isOrdered": True,
        "sortAs": {"surname": "Gogh"},
        "phoneticSystem": "ipa",
    }
    # No @type: it is implied by where the object is (RFC 9553, section 1.3.4)
    assert "@type" not in EmailAddress(address="joe@example.com").to_dict()


def test_none_is_not_sent() -> None:
    # JSContact has no null: a property is there or it isn't
    email = EmailAddress(address="joe@example.com", label=None, pref=None)
    assert email.to_dict() == {"address": "joe@example.com"}
    # Nor inside a list or a map
    address = Address(
        components=[AddressComponent(kind="locality", value="Reston", phonetic=None)],
        full=None,
    )
    assert address.to_dict() == {
        "components": [{"kind": "locality", "value": "Reston"}]
    }
    # False and an empty map are values, and sent
    assert Name(full="Joe", is_ordered=False, sort_as={}).to_dict() == {
        "full": "Joe",
        "isOrdered": False,
        "sortAs": {},
    }


def test_an_object_read_says_what_it_does_not_have_as_none() -> None:
    nickname = TypeAdapter(Nickname).validate_python({"name": "Johnny"})
    assert (nickname.name, nickname.contexts, nickname.pref) == ("Johnny", None, None)
    assert nickname.data_type is None
    assert nickname.to_dict() == {"name": "Johnny"}


def test_the_type_an_object_says_it_is_goes_back_with_it() -> None:
    # A server may say it of any object, and Stalwart keeps what a client says
    data = {"@type": "Nickname", "name": "Johnny", "contexts": {"private": True}}
    nickname = TypeAdapter(Nickname).validate_python(data)
    assert nickname.data_type == "Nickname"
    assert nickname.contexts == {Context.PRIVATE: True}
    assert nickname.to_dict() == data


def test_a_mandatory_property_the_server_left_out_is_unset() -> None:
    # As any jmapy property is that wasn't asked for, or wasn't sent
    component = TypeAdapter(NameComponent).validate_python({"kind": "given"})
    with pytest.raises(TypeError):
        _ = component.value
    assert component.value_of(NameComponent.value) is None


def test_a_value_of_the_wrong_type_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = TypeAdapter(Name).validate_python({"components": "Joe Bloggs"})
    with pytest.raises(ValidationError):
        _ = TypeAdapter(EmailAddress).validate_python(
            {"address": "joe@example.com", "contexts": ["work"]}
        )


def test_the_resources_are_resources() -> None:
    # RFC 9553, section 1.4.4: each has its properties, and a kind of its own
    for resource in (Calendar, CryptoKey, Directory, Link, Media):
        assert issubclass(resource, Resource)
        assert issubclass(resource, JSContactObject)
    calendar = Calendar(
        uri="webcal://calendar.example.com/calA.ics",
        kind=CalendarKind.CALENDAR,
        media_type="text/calendar",
        contexts={Context.WORK: True},
        pref=1,
        label="Team",
    )
    assert calendar.to_dict() == {
        "uri": "webcal://calendar.example.com/calA.ics",
        "kind": "calendar",
        "mediaType": "text/calendar",
        "contexts": {"work": True},
        "pref": 1,
        "label": "Team",
    }
    key = CryptoKey(uri="https://www.example.com/keys/jdoe.cer")
    assert key.to_dict() == {"uri": "https://www.example.com/keys/jdoe.cer"}
    directory = Directory(
        uri="https://dir.example.com/addrbook/jdoe/Jean%20Dupont.vcf",
        kind=DirectoryKind.ENTRY,
        list_as=1,
    )
    assert directory.to_dict() == {
        "uri": "https://dir.example.com/addrbook/jdoe/Jean%20Dupont.vcf",
        "kind": "entry",
        "listAs": 1,
    }
    link = Link(uri="mailto:contact@example.com", kind=LinkKind.CONTACT)
    assert link.to_dict() == {"uri": "mailto:contact@example.com", "kind": "contact"}


def test_a_media_is_at_a_uri_or_in_a_blob() -> None:
    # RFC 9610 lets a client send a blobId instead of the uri (section 3)
    logo = Media(
        kind=MediaKind.LOGO, uri="https://www.example.com/pub/logos/abccorp.jpg"
    )
    assert logo.to_dict() == {
        "kind": "logo",
        "uri": "https://www.example.com/pub/logos/abccorp.jpg",
    }
    photo = Media(kind=MediaKind.PHOTO, blob_id="G4c6", media_type="image/png")
    assert photo.to_dict() == {
        "kind": "photo",
        "blobId": "G4c6",
        "mediaType": "image/png",
    }
    assert Media.blob_id.attr_name == "blobId"


def test_a_timestamp_says_that_it_is_one() -> None:
    # It "MUST have the @type property set": it isn't the default type of the
    # property it is in (RFC 9553, sections 1.3.4 and 2.8.1)
    moment = dt.datetime(2019, 10, 15, 23, 10, tzinfo=dt.UTC)
    wedding = Anniversary(kind=AnniversaryKind.WEDDING, date=Timestamp(utc=moment))
    assert wedding.to_dict() == {
        "kind": "wedding",
        "date": {"@type": "Timestamp", "utc": "2019-10-15T23:10:00Z"},
    }
    # A PartialDate, the default, needn't
    birth = Anniversary(
        kind=AnniversaryKind.BIRTH,
        date=PartialDate(year=1953, month=4, day=15, calendar_scale="hebrew"),
        place=Address(full="4445 Tree Street\nNew England, ND 58647\nUSA"),
    )
    assert birth.to_dict() == {
        "kind": "birth",
        "date": {"year": 1953, "month": 4, "day": 15, "calendarScale": "hebrew"},
        "place": {"full": "4445 Tree Street\nNew England, ND 58647\nUSA"},
    }


@pytest.mark.parametrize(
    ("date", "kind"),
    [
        ({"year": 1953, "month": 4, "day": 15}, PartialDate),
        ({"@type": "PartialDate", "month": 4, "day": 15}, PartialDate),
        ({"@type": "Timestamp", "utc": "2019-10-15T23:10:00Z"}, Timestamp),
        # An object made here, in data that is otherwise the server's
        (PartialDate(year=1953), PartialDate),
        (Timestamp(utc=dt.datetime(2019, 10, 15, 23, 10, tzinfo=dt.UTC)), Timestamp),
    ],
)
def test_the_date_of_an_anniversary_is_read_by_its_type(
    date: object, kind: type[PartialDate | Timestamp]
) -> None:
    anniversary = TypeAdapter(Anniversary).validate_python(
        {"kind": "birth", "date": date}
    )
    assert isinstance(anniversary.date, kind)


def test_a_timestamp_of_another_type_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = TypeAdapter(Timestamp).validate_python(
            {"@type": "PartialDate", "utc": "2019-10-15T23:10:00Z"}
        )


def test_a_note_with_its_author_and_date() -> None:
    note = Note(
        note="Open office hours are 1600 to 1715 EST, Mon-Fri.",
        created=dt.datetime(2022, 11, 23, 15, 1, 32, tzinfo=dt.UTC),
        author=Author(name="John", uri="mailto:john@example.com"),
    )
    data = {
        "note": "Open office hours are 1600 to 1715 EST, Mon-Fri.",
        "created": "2022-11-23T15:01:32Z",
        "author": {"name": "John", "uri": "mailto:john@example.com"},
    }
    assert note.to_dict() == data
    read = TypeAdapter(Note).validate_python(data)
    assert read.created == dt.datetime(2022, 11, 23, 15, 1, 32, tzinfo=dt.UTC)
    assert read.author is not None
    assert read.author.name == "John"


def test_personal_information() -> None:
    info = PersonalInfo(
        kind=PersonalInfoKind.EXPERTISE,
        value="chemistry",
        level=PersonalInfoLevel.HIGH,
        list_as=1,
        label="Work",
    )
    assert info.to_dict() == {
        "kind": "expertise",
        "value": "chemistry",
        "level": "high",
        "listAs": 1,
        "label": "Work",
    }
