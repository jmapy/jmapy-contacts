# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

import datetime as dt

import pytest
from jmapy.orm import (
    ChangesResponse,
    CopyResponse,
    GetResponse,
    QueryChangesResponse,
    QueryResponse,
    SetResponse,
    and_,
)
from jmapy.orm.base import DEFAULT
from jmapy.orm.filtering import Comparator, FilterCondition, FilterOperator
from pydantic import TypeAdapter, ValidationError

from jmapy.capability.contacts.contact_card import ContactCard
from jmapy.capability.contacts.jscontact import (
    CardKind,
    EmailAddress,
    JSContactObject,
    Media,
    MediaKind,
    Name,
    PartialDate,
    Phone,
    Timestamp,
)

NOON = dt.datetime(2026, 10, 30, 12, tzinfo=dt.UTC)

# What each method sends.


def test_get_asks_for_every_card() -> None:
    (call,) = ContactCard.get().calls
    assert call.method_name == "ContactCard/get"
    assert call.resp_cls is GetResponse[ContactCard]
    assert call.args == {"accountId": DEFAULT, "ids": None}


def test_get_by_id_and_property() -> None:
    (call,) = ContactCard.get(
        ids=["3"],
        properties=[ContactCard.name, ContactCard.address_book_ids],
        account_id="a0x9",
    ).calls
    assert call.args == {
        "accountId": "a0x9",
        "ids": ["3"],
        "properties": ["name", "addressBookIds"],
    }


def test_every_property_has_its_name_in_the_rfcs() -> None:
    # What RFC 9610 adds to a Card (section 3), then the properties of RFC 9553,
    # section 2, in its order
    properties = [
        ContactCard.id,
        ContactCard.address_book_ids,
        ContactCard.data_type,
        ContactCard.version,
        ContactCard.created,
        ContactCard.kind,
        ContactCard.language,
        ContactCard.members,
        ContactCard.prod_id,
        ContactCard.related_to,
        ContactCard.uid,
        ContactCard.updated,
        ContactCard.name,
        ContactCard.nicknames,
        ContactCard.organizations,
        ContactCard.speak_to_as,
        ContactCard.titles,
        ContactCard.emails,
        ContactCard.online_services,
        ContactCard.phones,
        ContactCard.preferred_languages,
        ContactCard.calendars,
        ContactCard.scheduling_addresses,
        ContactCard.addresses,
        ContactCard.crypto_keys,
        ContactCard.directories,
        ContactCard.links,
        ContactCard.media,
        ContactCard.localizations,
        ContactCard.anniversaries,
        ContactCard.keywords,
        ContactCard.notes,
        ContactCard.personal_info,
    ]
    (call,) = ContactCard.get(properties=properties).calls
    assert call.args["properties"] == [
        "id",
        "addressBookIds",
        "@type",
        "version",
        "created",
        "kind",
        "language",
        "members",
        "prodId",
        "relatedTo",
        "uid",
        "updated",
        "name",
        "nicknames",
        "organizations",
        "speakToAs",
        "titles",
        "emails",
        "onlineServices",
        "phones",
        "preferredLanguages",
        "calendars",
        "schedulingAddresses",
        "addresses",
        "cryptoKeys",
        "directories",
        "links",
        "media",
        "localizations",
        "anniversaries",
        "keywords",
        "notes",
        "personalInfo",
    ]
    # And the class declares no other
    assert len(ContactCard.__refs__) == len(properties)


def test_changes() -> None:
    (call,) = ContactCard.changes("ewarbckaqJ::112", max_changes=50).calls
    assert call.method_name == "ContactCard/changes"
    assert call.resp_cls is ChangesResponse
    assert call.args == {
        "accountId": DEFAULT,
        "sinceState": "ewarbckaqJ::112",
        "maxChanges": 50,
    }


@pytest.mark.parametrize(
    ("condition", "sent"),
    [
        # The conditions of RFC 9610, section 3.3.1, in its order
        (ContactCard.in_address_book("b1"), {"inAddressBook": "b1"}),
        (ContactCard.uid == "urn:uuid:1", {"uid": "urn:uuid:1"}),
        (ContactCard.has_member("urn:uuid:1"), {"hasMember": "urn:uuid:1"}),
        (ContactCard.kind == CardKind.GROUP, {"kind": "group"}),
        (ContactCard.created_before(NOON), {"createdBefore": "2026-10-30T12:00:00Z"}),
        (ContactCard.created_after(NOON), {"createdAfter": "2026-10-30T12:00:00Z"}),
        (ContactCard.updated_before(NOON), {"updatedBefore": "2026-10-30T12:00:00Z"}),
        # A UTCDate, whatever the time zone it was given in
        (
            ContactCard.updated_after(
                NOON.astimezone(dt.timezone(dt.timedelta(hours=8)))
            ),
            {"updatedAfter": "2026-10-30T12:00:00Z"},
        ),
        (ContactCard.text_contains("joe"), {"text": "joe"}),
        (ContactCard.name_contains("joe"), {"name": "joe"}),
        (ContactCard.given_name_contains("joe"), {"name/given": "joe"}),
        (ContactCard.surname_contains("bloggs"), {"name/surname": "bloggs"}),
        (ContactCard.surname2_contains("rivera"), {"name/surname2": "rivera"}),
        (ContactCard.nickname_contains("joey"), {"nickname": "joey"}),
        (ContactCard.organization_contains("acme"), {"organization": "acme"}),
        (ContactCard.email_contains("example.com"), {"email": "example.com"}),
        (ContactCard.phone_contains("555"), {"phone": "555"}),
        (
            ContactCard.online_service_contains("mastodon"),
            {"onlineService": "mastodon"},
        ),
        (ContactCard.address_contains("reston"), {"address": "reston"}),
        (ContactCard.note_contains("conference"), {"note": "conference"}),
    ],
)
def test_filters(condition: FilterCondition, sent: dict[str, str]) -> None:
    (call,) = ContactCard.query(filter=condition).calls
    assert call.method_name == "ContactCard/query"
    assert call.resp_cls is QueryResponse
    assert call.args == {"accountId": DEFAULT, "filter": sent}


def test_a_date_to_filter_by_needs_a_time_zone() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        _ = ContactCard.created_before(dt.datetime(2026, 10, 30, 12))  # noqa: DTZ001


def test_a_card_that_is_not_of_a_kind() -> None:
    condition = ContactCard.kind != CardKind.GROUP
    assert isinstance(condition, FilterOperator)
    assert condition.to_dict() == {
        "operator": "NOT",
        "conditions": [{"kind": "group"}],
    }


def test_query_by_several_conditions_sorted() -> None:
    # The five sorts of RFC 9610, section 3.3.2: two are properties, and three
    # are a part of the name
    (call,) = ContactCard.query(
        filter=and_(
            ContactCard.in_address_book("b1"), ContactCard.email_contains("example")
        ),
        sort=[
            ContactCard.by_surname(),
            ContactCard.by_surname2(collation="i;unicode-casemap"),
            ContactCard.by_given_name(is_ascending=False),
            ContactCard.updated,
            Comparator("created", is_ascending=False),
        ],
        position=10,
        limit=10,
        calculate_total=True,
        account_id="a0x9",
    ).calls
    assert call.args == {
        "accountId": "a0x9",
        "filter": {
            "operator": "AND",
            "conditions": [{"inAddressBook": "b1"}, {"email": "example"}],
        },
        "sort": [
            {"property": "name/surname"},
            {"property": "name/surname2", "collation": "i;unicode-casemap"},
            {"property": "name/given", "isAscending": False},
            {"property": "updated"},
            {"property": "created", "isAscending": False},
        ],
        "position": 10,
        "limit": 10,
        "calculateTotal": True,
    }


def test_query_changes() -> None:
    (call,) = ContactCard.query_changes(
        "ewarbckaqJ::112",
        filter=ContactCard.name_contains("joe"),
        sort=[ContactCard.by_given_name()],
        max_changes=50,
        up_to_id="3",
        calculate_total=True,
    ).calls
    assert call.method_name == "ContactCard/queryChanges"
    assert call.resp_cls is QueryChangesResponse[ContactCard]
    assert call.args == {
        "accountId": DEFAULT,
        "filter": {"name": "joe"},
        "sort": [{"property": "name/given"}],
        "sinceQueryState": "ewarbckaqJ::112",
        "maxChanges": 50,
        "upToId": "3",
        "calculateTotal": True,
    }


def test_a_new_card_says_what_it_is_and_no_more() -> None:
    # A Card must have its @type and its version (RFC 9553, sections 2.1.1 and
    # 2.1.2). What else it wasn't given isn't sent.
    card = ContactCard(address_book_ids={"b1": True})
    (call,) = ContactCard.set(create={"k1": card}).calls
    assert call.method_name == "ContactCard/set"
    assert call.resp_cls is SetResponse[ContactCard]
    assert call.args == {
        "accountId": DEFAULT,
        "create": {
            "k1": {"@type": "Card", "version": "1.0", "addressBookIds": {"b1": True}}
        },
    }
    assert (card.data_type, card.version) == ("Card", "1.0")
    # Unset, as on any jmapy object made here
    with pytest.raises(TypeError):
        _ = card.uid


def test_a_new_card_of_a_version_given() -> None:
    card = ContactCard(address_book_ids={"b1": True}, version="1.1", uid="urn:uuid:1")
    assert card.to_dict() == {
        "@type": "Card",
        "version": "1.1",
        "uid": "urn:uuid:1",
        "addressBookIds": {"b1": True},
    }


def test_an_update_is_a_patch() -> None:
    (call,) = ContactCard.set(
        if_in_state="ewarbckaqJ::112",
        update={
            "3": {
                ContactCard.kind: None,
                ContactCard.name: Name(full="Joe Bloggs"),
                # An entry of a map, a property of one, and one to remove
                ContactCard.emails["e2"]: EmailAddress(address="joe@example.net"),
                ContactCard.emails["e1"]["address"]: "joe.bloggs@example.com",
                ContactCard.phones["p1"]: None,
                ContactCard.address_book_ids["b2"]: True,
                # A key is escaped as a JSON pointer has it (RFC 6901)
                ContactCard.keywords["a/b~c"]: True,
                ContactCard.updated: NOON,
            }
        },
        destroy=["4"],
        account_id="a0x9",
    ).calls
    assert call.args == {
        "accountId": "a0x9",
        "ifInState": "ewarbckaqJ::112",
        "update": {
            "3": {
                "kind": None,
                "name": {"full": "Joe Bloggs"},
                "emails/e2": {"address": "joe@example.net"},
                "emails/e1/address": "joe.bloggs@example.com",
                "phones/p1": None,
                "addressBookIds/b2": True,
                "keywords/a~1b~0c": True,
                "updated": "2026-10-30T12:00:00Z",
            }
        },
        "destroy": ["4"],
    }


def test_copy_names_the_card_by_its_id() -> None:
    # "The Foo object MUST contain an id property" (RFC 8620, section 5.4),
    # which is why the constructor takes one. A card to copy says nothing else
    # but what the copy is to have in place of the original's.
    (call,) = ContactCard.copy(
        from_account_id="a0x9",
        account_id="b7y2",
        create={"k1": ContactCard(id="3", address_book_ids={"b9": True})},
        if_from_in_state="ewarbckaqJ::112",
        if_in_state="~4144",
        on_success_destroy_original=True,
        destroy_from_if_in_state="ewarbckaqJ::112",
    ).calls
    assert call.method_name == "ContactCard/copy"
    assert call.resp_cls is CopyResponse[ContactCard]
    assert call.args == {
        "fromAccountId": "a0x9",
        "ifFromInState": "ewarbckaqJ::112",
        "accountId": "b7y2",
        "ifInState": "~4144",
        "create": {
            "k1": {
                "id": "3",
                "@type": "Card",
                "version": "1.0",
                "addressBookIds": {"b9": True},
            }
        },
        "onSuccessDestroyOriginal": True,
        "destroyFromIfInState": "ewarbckaqJ::112",
    }


# What the models read.

# As Stalwart 1.3 answered a ContactCard/get, abridged, with the ids replaced.
# It says the @type of a PartialDate, which needn't be said.
STALWART = {
    "id": "c",
    "addressBookIds": {"b": True},
    "@type": "Card",
    "version": "1.0",
    "uid": "urn:uuid:22b2c7df-9120-4969-8460-05956fe6b065",
    "kind": "individual",
    "created": "2022-09-30T14:35:10Z",
    "updated": "2021-10-31T22:27:10Z",
    "language": "en",
    "prodId": "probe",
    "name": {
        "full": "John Doe Barrientos",
        "components": [
            {"kind": "given", "value": "John"},
            {"kind": "surname", "value": "Doe"},
            {"kind": "surname2", "value": "Barrientos"},
        ],
        "isOrdered": True,
    },
    "nicknames": {"k391": {"name": "Johnny"}},
    "emails": {
        "e1": {
            "address": "john@example.com",
            "contexts": {"work": True},
            "label": "office",
        }
    },
    "phones": {
        "tel0": {
            "number": "tel:+1-555-555-5555",
            "contexts": {"private": True},
            "features": {"voice": True},
            "pref": 1,
        }
    },
    "media": {
        "res47": {
            "uri": "https://www.example.com/pub/logos/abccorp.jpg",
            "kind": "logo",
        },
        "photo": {"kind": "photo", "blobId": "cq4s", "mediaType": "image/png"},
    },
    "anniversaries": {
        "k8": {
            "date": {"@type": "PartialDate", "year": 1953, "month": 4, "day": 15},
            "kind": "birth",
        },
        "k9": {
            "date": {"@type": "Timestamp", "utc": "2019-10-15T23:10:00Z"},
            "kind": "death",
        },
    },
    "keywords": {"internet": True, "IETF": True},
}


def test_a_card_as_stalwart_sends_it() -> None:
    card = TypeAdapter(ContactCard).validate_python(STALWART)
    assert (card.id, card.data_type, card.version) == ("c", "Card", "1.0")
    assert card.address_book_ids == {"b": True}
    assert card.uid == "urn:uuid:22b2c7df-9120-4969-8460-05956fe6b065"
    assert card.kind == CardKind.INDIVIDUAL
    assert card.created == dt.datetime(2022, 9, 30, 14, 35, 10, tzinfo=dt.UTC)
    assert card.updated == dt.datetime(2021, 10, 31, 22, 27, 10, tzinfo=dt.UTC)
    assert (card.language, card.prod_id) == ("en", "probe")
    assert card.name is not None
    assert card.name.full == "John Doe Barrientos"
    assert card.name.is_ordered
    assert card.name.components is not None
    assert [(part.kind, part.value) for part in card.name.components] == [
        ("given", "John"),
        ("surname", "Doe"),
        ("surname2", "Barrientos"),
    ]
    assert card.nicknames is not None
    assert card.nicknames["k391"].name == "Johnny"
    assert card.emails is not None
    email = card.emails["e1"]
    assert (email.address, email.label) == ("john@example.com", "office")
    assert email.contexts == {"work": True}
    assert email.pref is None
    assert card.phones is not None
    phone = card.phones["tel0"]
    assert isinstance(phone, Phone)
    assert (phone.number, phone.pref) == ("tel:+1-555-555-5555", 1)
    assert phone.features == {"voice": True}
    assert card.media is not None
    logo, photo = card.media["res47"], card.media["photo"]
    assert isinstance(logo, Media)
    assert (logo.kind, logo.blob_id) == (MediaKind.LOGO, None)
    assert logo.uri == "https://www.example.com/pub/logos/abccorp.jpg"
    # In place of a uri (RFC 9610, section 3)
    assert (photo.uri, photo.blob_id, photo.media_type) == (None, "cq4s", "image/png")
    assert card.anniversaries is not None
    birth, death = card.anniversaries["k8"], card.anniversaries["k9"]
    assert isinstance(birth.date, PartialDate)
    assert birth.date.data_type == "PartialDate"
    assert (birth.date.year, birth.date.month, birth.date.day) == (1953, 4, 15)
    assert isinstance(death.date, Timestamp)
    assert death.date.utc == dt.datetime(2019, 10, 15, 23, 10, tzinfo=dt.UTC)
    assert card.keywords == {"internet": True, "IETF": True}
    # What the card doesn't have
    assert card.members is None
    assert card.organizations is None
    assert card.localizations is None
    # And it goes back as it came
    assert card.to_dict() == STALWART


def test_a_card_with_only_what_rfc_9610_shows() -> None:
    # The card of its Figure 2 has no @type, version or uid, though RFC 9553
    # makes them mandatory. Stalwart 0.16 keeps a card without a uid too.
    card = TypeAdapter(ContactCard).validate_python(
        {"id": "3", "addressBookIds": {"062adcfa": True}}
    )
    assert card.uid is None
    assert card.name is None
    for unset in (ContactCard.data_type, ContactCard.version):
        assert card.value_of(unset) is None
    with pytest.raises(TypeError):
        _ = card.version
    assert card.to_dict() == {"id": "3", "addressBookIds": {"062adcfa": True}}


def test_a_null_the_server_sends_is_not_sent_back() -> None:
    # JSContact has no null. Stalwart 0.16 returns one for a property that was
    # created as null.
    card = TypeAdapter(ContactCard).validate_python(
        {"id": "3", "addressBookIds": {"b": True}, "language": None}
    )
    assert card.language is None
    assert "language" not in card.to_dict()


def test_a_property_the_class_does_not_declare_is_kept() -> None:
    # A vendor's (RFC 9553, section 1.8.1), or one registered since (1.7.4),
    # in the card or in an object of it
    data = {
        "id": "3",
        "addressBookIds": {"b": True},
        "example.com:customprop": {"shoeSize": 44, "width": None},
        "newProperty": ["a", "b"],
        "name": {"full": "Joe Bloggs", "example.com:rank": 2},
    }
    card = TypeAdapter(ContactCard).validate_python(data)
    assert card.name is not None
    assert card.name.full == "Joe Bloggs"
    # As it came: a null inside a value that isn't JSContact's is the vendor's
    assert card.to_dict() == data


def test_a_card_is_a_jscontact_object() -> None:
    assert issubclass(ContactCard, JSContactObject)
    with pytest.raises(ValidationError):
        _ = TypeAdapter(ContactCard).validate_python({"@type": "Group"})


def test_a_copy_response_as_stalwart_sends_it() -> None:
    answer = TypeAdapter(CopyResponse[ContactCard]).validate_python(
        {
            "fromAccountId": "c",
            "accountId": "b",
            "oldState": "sbq",
            "newState": "sbr",
            "created": {"k1": {"id": "g"}},
            "notCreated": {"k2": {"type": "invalidProperties", "properties": ["uid"]}},
        }
    )
    assert answer.created is not None
    assert answer.created["k1"].id == "g"
    assert answer.not_created is not None
    assert answer.not_created["k2"].properties == ["uid"]
