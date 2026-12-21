# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

"""
Contact card scenarios, run through jmapy against the fake server.

Each starts a session the way an application does, so the requests this
library builds go over HTTP and their answers come back through its models.
"""

import datetime as dt
from collections.abc import Callable
from typing import TYPE_CHECKING, cast

import pytest
from jmapy.errors import JMAPYMethodError
from jmapy.orm import SetResponse, and_, not_, or_
from jmapy.orm.filtering import Comparator, FilterCondition, FilterOperator
from jmapy.session import JMAPSession

from jmapy.capability.contacts import AddressBook, ContactCard, ContactsCapability
from jmapy.capability.contacts.jscontact import (
    Address,
    AddressComponent,
    AddressComponentKind,
    Anniversary,
    AnniversaryKind,
    CardKind,
    Context,
    EmailAddress,
    Media,
    MediaKind,
    Name,
    NameComponent,
    NameComponentKind,
    Nickname,
    Note,
    Organization,
    PartialDate,
    Phone,
    PhoneFeature,
    Timestamp,
)
from tests.fakes import (
    ACCOUNT,
    SHARED,
    FakeContactsServer,
    eventually,
    pushing,
    run,
)

if TYPE_CHECKING:
    from jmapy.orm.base import AnyChain

JOE = "urn:uuid:03a0e51f-d1aa-4385-8a53-e29025acd8af"
DIEGO = "urn:uuid:b8767877-b4a1-4c70-9acc-505d3819e519"
FAMILY = "urn:uuid:ab4310aa-fa43-11e9-8f0b-362b9e155667"
ACME = "urn:uuid:f81d4fae-7dec-11d0-a765-00a0c91e6bf6"
NEW = "urn:uuid:0e4d8b0c-7a52-4b3b-9c36-1f2f6f0a9d11"

# A PNG file's first bytes, and something that is no picture
PNG = b"\x89PNG\r\n\x1a\n" + bytes(16)
TEXT = b"Not a picture."


def people(server: FakeContactsServer) -> dict[str, str]:
    """Stage two people, a group of them and a company, and return their ids."""
    book = server.default_book
    work = server.add_address_book("Work")
    return {
        "work": work,
        "joe": server.add_card(
            book,
            {
                "uid": JOE,
                "kind": "individual",
                "created": "2024-01-10T09:00:00Z",
                "updated": "2025-06-01T12:00:00Z",
                "name": {
                    "components": [
                        {"kind": "given", "value": "Joe"},
                        {"kind": "surname", "value": "Bloggs"},
                    ],
                    "isOrdered": True,
                    "full": "Joe Bloggs",
                },
                "nicknames": {"n1": {"name": "Joey"}},
                "organizations": {"o1": {"name": "Acme Widgets"}},
                "emails": {
                    "e1": {"address": "joe.bloggs@example.com", "label": "office"}
                },
                "phones": {"p1": {"number": "tel:+1-555-0100", "label": "desk"}},
                "onlineServices": {
                    "s1": {
                        "service": "Mastodon",
                        "user": "@joe@example.social",
                        "uri": "https://example.social/@joe",
                    }
                },
                "addresses": {
                    "a1": {
                        "components": [
                            {"kind": "locality", "value": "Reston"},
                            {"kind": "region", "value": "VA"},
                        ],
                        "full": "54321 Oak St, Reston, VA",
                    }
                },
                "notes": {"t1": {"note": "Met at the conference"}},
            },
        ),
        "diego": server.add_card(
            book,
            {
                "uid": DIEGO,
                "created": "2025-03-01T00:00:00Z",
                "updated": "2025-03-02T00:00:00Z",
                "name": {
                    "components": [
                        {"kind": "given", "value": "Diego"},
                        {"kind": "surname", "value": "Rivera"},
                        {"kind": "surname2", "value": "Barrientos"},
                    ],
                    "isOrdered": True,
                },
                "emails": {"e1": {"address": "diego@example.org"}},
            },
        ),
        "family": server.add_card(
            book,
            {
                "uid": FAMILY,
                "kind": "group",
                "name": {"full": "The Doe family"},
                "members": {JOE: True, DIEGO: True},
            },
        ),
        "acme": server.add_card(
            work,
            {"uid": ACME, "kind": "org", "name": {"full": "Acme Widgets Inc."}},
        ),
    }


# Adding, reading and changing cards.


def test_add_a_contact(server: FakeContactsServer) -> None:
    # What most programs install this for
    book = server.default_book

    async def scenario(session: JMAPSession) -> None:
        card = ContactCard(
            address_book_ids={book: True},
            uid=JOE,
            name=Name(
                components=[
                    NameComponent(kind=NameComponentKind.GIVEN, value="Joe"),
                    NameComponent(kind=NameComponentKind.SURNAME, value="Bloggs"),
                ],
                is_ordered=True,
            ),
            emails={
                "e1": EmailAddress(
                    address="joe.bloggs@example.com",
                    contexts={Context.WORK: True},
                    pref=1,
                )
            },
            phones={
                "p1": Phone(
                    number="tel:+1-555-0100",
                    features={PhoneFeature.MOBILE: True, PhoneFeature.VOICE: True},
                )
            },
            addresses={
                "a1": Address(
                    components=[
                        AddressComponent(
                            kind=AddressComponentKind.LOCALITY, value="Reston"
                        ),
                        AddressComponent(
                            kind=AddressComponentKind.COUNTRY, value="USA"
                        ),
                    ],
                    country_code="US",
                )
            },
            anniversaries={
                "b": Anniversary(
                    kind=AnniversaryKind.BIRTH, date=PartialDate(month=4, day=15)
                ),
                "w": Anniversary(
                    kind=AnniversaryKind.WEDDING,
                    date=Timestamp(
                        utc=dt.datetime(2019, 10, 15, 23, 10, tzinfo=dt.UTC)
                    ),
                ),
            },
            keywords={"conference": True},
        )
        response = await session.execute(
            ContactCard.set(create={"joe": card}).then(ContactCard.get())
        )
        made, got = response.expect_all()
        assert made.created is not None
        card_id = made.created["joe"].id
        # The server has what was given, and what a Card must say of itself
        assert server.cards()[card_id] == {
            "id": card_id,
            "@type": "Card",
            "version": "1.0",
            "uid": JOE,
            "addressBookIds": {book: True},
            "name": {
                "components": [
                    {"kind": "given", "value": "Joe"},
                    {"kind": "surname", "value": "Bloggs"},
                ],
                "isOrdered": True,
            },
            "emails": {
                "e1": {
                    "address": "joe.bloggs@example.com",
                    "contexts": {"work": True},
                    "pref": 1,
                }
            },
            "phones": {
                "p1": {
                    "number": "tel:+1-555-0100",
                    "features": {"mobile": True, "voice": True},
                }
            },
            "addresses": {
                "a1": {
                    "components": [
                        {"kind": "locality", "value": "Reston"},
                        {"kind": "country", "value": "USA"},
                    ],
                    "countryCode": "US",
                }
            },
            "anniversaries": {
                "b": {"kind": "birth", "date": {"month": 4, "day": 15}},
                "w": {
                    "kind": "wedding",
                    "date": {"@type": "Timestamp", "utc": "2019-10-15T23:10:00Z"},
                },
            },
            "keywords": {"conference": True},
        }
        (read,) = got.list
        assert (read.id, read.uid, read.version) == (card_id, JOE, "1.0")
        assert read.address_book_ids == {book: True}
        assert read.name is not None
        assert read.name.components is not None
        assert [part.value for part in read.name.components] == ["Joe", "Bloggs"]
        assert read.name.is_ordered
        # What the card doesn't have is None
        assert read.name.full is None
        assert read.kind is None
        assert read.nicknames is None
        assert read.emails is not None
        assert read.emails["e1"].address == "joe.bloggs@example.com"
        assert read.emails["e1"].label is None
        assert read.anniversaries is not None
        birth, wedding = read.anniversaries["b"].date, read.anniversaries["w"].date
        assert isinstance(birth, PartialDate)
        assert (birth.year, birth.month, birth.day) == (None, 4, 15)
        assert isinstance(wedding, Timestamp)
        assert wedding.utc == dt.datetime(2019, 10, 15, 23, 10, tzinfo=dt.UTC)

    run(server, scenario)


def test_the_server_gives_a_uid_to_a_card_without_one(
    server: FakeContactsServer,
) -> None:
    # As Stalwart 1.3 does, and says which in `created`
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(
                create={
                    "k": ContactCard(
                        address_book_ids={server.default_book: True},
                        name=Name(full="Joe Bloggs"),
                    )
                }
            )
        )
        created = response.expect_first().created
        assert created is not None
        uid = created["k"].uid
        assert uid is not None
        assert uid.startswith("urn:uuid:")
        assert server.cards()[created["k"].id]["uid"] == uid

    run(server, scenario)


def test_create_an_address_book_and_a_card_in_it_at_once(
    server: FakeContactsServer,
) -> None:
    # The card names the address book by "#" and its creation id (RFC 8620, 5.3)
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(create={"club": AddressBook(name="Chess club")}).then(
                ContactCard.set(
                    create={
                        "k": ContactCard(
                            address_book_ids={"#club": True},
                            uid=JOE,
                            name=Name(full="Joe Bloggs"),
                        )
                    }
                )
            )
        )
        books, cards = response.expect_all()
        assert books.created is not None
        assert cards.created is not None
        card = server.cards()[cards.created["k"].id]
        assert card["addressBookIds"] == {books.created["club"].id: True}

    run(server, scenario)


def test_read_only_some_properties_of_the_cards(server: FakeContactsServer) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.get(
                ids=[ids["joe"], "nosuch"],
                properties=[ContactCard.name, ContactCard.emails],
            )
        )
        got = response.expect_first()
        assert got.not_found == ["nosuch"]
        (joe,) = got.list
        assert joe.id == ids["joe"]
        assert joe.name is not None
        assert joe.name.full == "Joe Bloggs"
        assert joe.emails is not None
        assert joe.emails["e1"].label == "office"
        # Not asked for: an optional property is None either way, and the
        # address books, which every card has, aren't there to read
        assert joe.phones is None
        with pytest.raises(TypeError):
            _ = joe.address_book_ids

    run(server, scenario)


def test_change_a_card(server: FakeContactsServer) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(
                update={
                    ids["joe"]: {
                        # One property of one entry of a map
                        ContactCard.emails["e1"]["address"]: "joe@example.net",
                        # A new entry
                        ContactCard.phones["p2"]: Phone(
                            number="tel:+1-555-0199", contexts={Context.PRIVATE: True}
                        ),
                        # A whole property
                        ContactCard.organizations: {"o1": Organization(name="Initech")},
                        # None removes: an entry, and a property
                        ContactCard.nicknames["n1"]: None,
                        ContactCard.notes: None,
                        ContactCard.updated: dt.datetime(2026, 1, 2, tzinfo=dt.UTC),
                    }
                }
            )
        )
        assert response.expect_first().updated == {ids["joe"]: None}
        joe = server.cards()[ids["joe"]]
        assert joe["emails"] == {
            "e1": {"address": "joe@example.net", "label": "office"}
        }
        assert joe["phones"] == {
            "p1": {"number": "tel:+1-555-0100", "label": "desk"},
            "p2": {"number": "tel:+1-555-0199", "contexts": {"private": True}},
        }
        assert joe["organizations"] == {"o1": {"name": "Initech"}}
        # The map went with its last entry
        assert "nicknames" not in joe
        assert "notes" not in joe
        assert joe["updated"] == "2026-01-02T00:00:00Z"

    run(server, scenario)


def test_change_what_was_read_and_send_it_back(server: FakeContactsServer) -> None:
    # A part of a card read from the server goes back as it came, with the
    # change: what it doesn't have is None here, and isn't sent
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(ContactCard.get(ids=[ids["diego"]]))
        (diego,) = response.expect_first().list
        name = diego.name
        assert name is not None
        assert name.full is None
        name.full = "Diego Rivera Barrientos"
        response = await session.execute(
            ContactCard.set(update={diego.id: {ContactCard.name: name}})
        )
        assert response.expect_first().updated == {diego.id: None}
        (sent,) = server.calls("ContactCard/set")
        assert sent["update"][diego.id] == {
            "name": {
                "components": [
                    {"kind": "given", "value": "Diego"},
                    {"kind": "surname", "value": "Rivera"},
                    {"kind": "surname2", "value": "Barrientos"},
                ],
                "isOrdered": True,
                "full": "Diego Rivera Barrientos",
            }
        }
        assert server.cards()[diego.id]["name"]["full"] == "Diego Rivera Barrientos"

    run(server, scenario)


def test_move_a_card_to_another_address_book(server: FakeContactsServer) -> None:
    ids = people(server)
    book, work = server.default_book, ids["work"]

    async def scenario(session: JMAPSession) -> None:
        # Into a second one, then out of the first
        response = await session.execute(
            ContactCard.set(
                update={ids["joe"]: {ContactCard.address_book_ids[work]: True}}
            )
        )
        assert response.expect_first().updated == {ids["joe"]: None}
        assert server.cards()[ids["joe"]]["addressBookIds"] == {book: True, work: True}
        response = await session.execute(
            ContactCard.set(
                update={ids["joe"]: {ContactCard.address_book_ids[book]: None}}
            )
        )
        assert server.cards()[ids["joe"]]["addressBookIds"] == {work: True}
        # Out of the last one it can't go: "A card MUST belong to at least one
        # AddressBook at all times" (RFC 9610, section 3)
        response = await session.execute(
            ContactCard.set(
                update={ids["joe"]: {ContactCard.address_book_ids[work]: None}}
            )
        )
        refused = response.expect_first().not_updated
        assert refused is not None
        assert refused[ids["joe"]].type == "invalidProperties"
        assert refused[ids["joe"]].properties == ["addressBookIds"]
        assert server.cards()[ids["joe"]]["addressBookIds"] == {work: True}

    run(server, scenario)


def test_a_patch_goes_into_what_the_card_has(server: FakeContactsServer) -> None:
    # A path must exist but for its last part (RFC 8620, section 5.3): an entry
    # can be put in a map the card has, and not in one it doesn't have yet
    ids = people(server)
    note = Note(note="Likes chess")

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(update={ids["diego"]: {ContactCard.notes["n1"]: note}})
        )
        refused = response.expect_first().not_updated
        assert refused is not None
        assert refused[ids["diego"]].type == "invalidPatch"
        assert refused[ids["diego"]].properties == ["notes/n1"]
        # The whole map, then
        response = await session.execute(
            ContactCard.set(update={ids["diego"]: {ContactCard.notes: {"n1": note}}})
        )
        assert response.expect_first().updated == {ids["diego"]: None}
        assert server.cards()[ids["diego"]]["notes"] == {"n1": {"note": "Likes chess"}}

    run(server, scenario)


def test_destroy_a_card(server: FakeContactsServer) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(destroy=[ids["joe"], "nosuch"])
        )
        answer = response.expect_first()
        assert answer.destroyed == [ids["joe"]]
        assert answer.not_destroyed is not None
        assert answer.not_destroyed["nosuch"].type == "notFound"
        assert ids["joe"] not in server.cards()

    run(server, scenario)


def test_a_vendor_specific_property_is_kept(server: FakeContactsServer) -> None:
    # Any JSContact object may have one, and it must be preserved (RFC 9553,
    # section 1.8.1). The class doesn't declare it, so a patch names it by path.
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(
                update={ids["joe"]: {"example.com:customprop": {"shoeSize": 44}}}
            ).then(ContactCard.get(ids=[ids["joe"]]))
        )
        changed, got = response.expect_all()
        assert changed.updated == {ids["joe"]: None}
        (joe,) = got.list
        assert joe.to_dict()["example.com:customprop"] == {"shoeSize": 44}
        # And goes back with the card, if the card is sent again
        assert server.cards()[ids["joe"]]["example.com:customprop"] == {"shoeSize": 44}

    run(server, scenario)


def test_the_card_in_other_languages(server: FakeContactsServer) -> None:
    # Each language has a patch of what differs in it (RFC 9553, section 2.7.1),
    # which is sent and read as it is
    ids = people(server)
    patch = {"name/full": "ジョー・ブロッグス", "nicknames/n1/name": "ジョーイ"}

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(
                update={
                    ids["joe"]: {
                        ContactCard.language: "en",
                        ContactCard.localizations: {"ja": patch},
                    }
                }
            ).then(ContactCard.get(ids=[ids["joe"]]))
        )
        _, got = response.expect_all()
        (joe,) = got.list
        assert joe.language == "en"
        assert joe.localizations == {"ja": patch}

    run(server, scenario)


# Groups (RFC 9610, section 3).


def test_make_a_group_and_find_who_is_in_it(server: FakeContactsServer) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(
                create={
                    "team": ContactCard(
                        address_book_ids={server.default_book: True},
                        uid="urn:uuid:5a6b4c1e-0000-4000-8000-000000000001",
                        kind=CardKind.GROUP,
                        name=Name(full="Chess club"),
                        # By uid, not id: a member may be in another account
                        members={JOE: True, "urn:uuid:not-here": True},
                    )
                }
            )
        )
        created = response.expect_first().created
        assert created is not None
        team = created["team"].id
        # The groups, and the cards of one
        response = await session.execute(
            ContactCard.query(filter=ContactCard.kind == CardKind.GROUP)
            .then(lambda found: ContactCard.get(ids=found.ids))
            .then(ContactCard.query(filter=ContactCard.has_member(JOE)))
        )
        _, groups, with_joe = response.expect_all()
        assert {group.id for group in groups.list} == {ids["family"], team}
        assert set(with_joe.ids) == {ids["family"], team}
        club = next(group for group in groups.list if group.id == team)
        assert club.members is not None
        response = await session.execute(
            ContactCard.query(
                filter=or_(*(ContactCard.uid == uid for uid in club.members))
            )
        )
        # A uid that isn't found is "ignored but preserved"
        assert response.expect_first().ids == [ids["joe"]]
        # One more member, and one less
        response = await session.execute(
            ContactCard.set(
                update={
                    team: {
                        ContactCard.members[DIEGO]: True,
                        ContactCard.members[JOE]: None,
                    }
                }
            )
        )
        assert server.cards()[team]["members"] == {
            "urn:uuid:not-here": True,
            DIEGO: True,
        }

    run(server, scenario)


def test_only_a_group_has_members(server: FakeContactsServer) -> None:
    # "If this property is set, then the value of the kind property MUST be
    # group" (RFC 9553, section 2.1.6)
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(
                create={
                    "k": ContactCard(
                        address_book_ids={server.default_book: True},
                        uid=FAMILY,
                        members={JOE: True},
                    )
                }
            )
        )
        refused = response.expect_first().not_created
        assert refused is not None
        assert refused["k"].type == "invalidProperties"
        assert refused["k"].properties == ["members"]

    run(server, scenario)


# Searching (RFC 9610, section 3.3).


@pytest.mark.parametrize(
    ("condition", "found"),
    [
        (ContactCard.uid == JOE, {"joe"}),
        (ContactCard.uid != JOE, {"diego", "family", "acme"}),
        (ContactCard.has_member(DIEGO), {"family"}),
        # "equals this string exactly": a card that doesn't say is not found as
        # an individual, though that is what it is
        (ContactCard.kind == CardKind.INDIVIDUAL, {"joe"}),
        (ContactCard.kind == CardKind.ORG, {"acme"}),
        # By the card's own dates, which not every card has
        (
            ContactCard.created_before(dt.datetime(2025, 1, 1, tzinfo=dt.UTC)),
            {"joe"},
        ),
        # "the same or after"
        (
            ContactCard.created_after(dt.datetime(2025, 3, 1, tzinfo=dt.UTC)),
            {"diego"},
        ),
        (
            ContactCard.updated_before(dt.datetime(2025, 3, 2, tzinfo=dt.UTC)),
            set[str](),
        ),
        (
            ContactCard.updated_after(
                # In any time zone
                dt.datetime(2025, 3, 2, 1, tzinfo=dt.timezone(dt.timedelta(hours=1)))
            ),
            {"joe", "diego"},
        ),
        # Anywhere in the card
        (ContactCard.text_contains("conference"), {"joe"}),
        (ContactCard.text_contains("widgets"), {"joe", "acme"}),
        # In a part of the name, or in the full name
        (ContactCard.name_contains("bloggs"), {"joe"}),
        (ContactCard.name_contains("doe"), {"family"}),
        (ContactCard.given_name_contains("diego"), {"diego"}),
        (ContactCard.given_name_contains("rivera"), set[str]()),
        (ContactCard.surname_contains("rivera"), {"diego"}),
        (ContactCard.surname2_contains("barrientos"), {"diego"}),
        (ContactCard.nickname_contains("joey"), {"joe"}),
        (ContactCard.organization_contains("acme"), {"joe"}),
        # The address or its label
        (ContactCard.email_contains("example.org"), {"diego"}),
        (ContactCard.email_contains("office"), {"joe"}),
        (ContactCard.phone_contains("555-0100"), {"joe"}),
        (ContactCard.phone_contains("desk"), {"joe"}),
        # The service, the user or the uri
        (ContactCard.online_service_contains("mastodon"), {"joe"}),
        (ContactCard.online_service_contains("example.social"), {"joe"}),
        # A part of an address, or the full one
        (ContactCard.address_contains("reston"), {"joe"}),
        (ContactCard.address_contains("oak"), {"joe"}),
        (ContactCard.note_contains("conference"), {"joe"}),
        # Several at once
        (
            and_(ContactCard.email_contains("example"), not_(ContactCard.uid == JOE)),
            {"diego"},
        ),
        (
            or_(ContactCard.kind == CardKind.GROUP, ContactCard.kind == CardKind.ORG),
            {"family", "acme"},
        ),
    ],
)
def test_find_cards(
    server: FakeContactsServer,
    condition: FilterCondition | FilterOperator,
    found: set[str],
) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(ContactCard.query(filter=condition))
        assert set(response.expect_first().ids) == {ids[name] for name in found}

    run(server, scenario)


def test_find_the_cards_of_an_address_book(server: FakeContactsServer) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.query(filter=ContactCard.in_address_book(ids["work"])).then(
                lambda found: ContactCard.get(
                    ids=found.ids, properties=[ContactCard.name]
                )
            )
        )
        found, got = response.expect_all()
        assert found.ids == [ids["acme"]]
        (acme,) = got.list
        assert acme.name is not None
        assert acme.name.full == "Acme Widgets Inc."

    run(server, scenario)


@pytest.mark.parametrize(
    ("text", "found"),
    [
        # Without regard to case
        ("BLOGGS", {"joe"}),
        # Every word must be there, in any order
        ("bloggs joe", {"joe"}),
        ("joe rivera", set[str]()),
        # Words in quotes are a phrase
        ('"joe bloggs"', {"joe"}),
        ('"bloggs joe"', set[str]()),
        ("'met at'", {"joe"}),
        # And a word may be part of a longer one
        ("widget", {"joe", "acme"}),
    ],
)
def test_how_text_matches(
    server: FakeContactsServer, text: str, found: set[str]
) -> None:
    # What a server should do: the RFC leaves the rest to it (section 3.3.1)
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.query(filter=ContactCard.text_contains(text))
        )
        assert set(response.expect_first().ids) == {ids[name] for name in found}

    run(server, scenario)


@pytest.mark.parametrize(
    ("sort", "order"),
    [
        # A card without the date comes first
        ([ContactCard.created], ["family", "joe", "diego"]),
        ([Comparator("updated", is_ascending=False)], ["joe", "diego"]),
        # By the first component of that kind in the name
        ([ContactCard.by_given_name()], ["diego", "joe"]),
        ([ContactCard.by_surname(is_ascending=False)], ["diego", "joe"]),
        ([ContactCard.by_surname2(), ContactCard.by_given_name()], ["joe", "diego"]),
    ],
)
def test_sort_the_cards(
    server: FakeContactsServer,
    sort: list[Comparator],
    order: list[str],
) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(ContactCard.query(sort=sort))
        found = response.expect_first().ids
        wanted = [ids[name] for name in order]
        # Those the test names, in their order among all that were found
        assert [card for card in found if card in wanted] == wanted

    run(server, scenario)


def test_a_server_may_not_sort_by_name(server: FakeContactsServer) -> None:
    # The three are a "SHOULD" (RFC 9610, section 3.3.2). Stalwart 1.3 has none.
    server.sorts_by_name = False

    async def scenario(session: JMAPSession) -> None:
        for comparator in (
            ContactCard.by_given_name(),
            ContactCard.by_surname(),
            ContactCard.by_surname2(),
        ):
            response = await session.execute(ContactCard.query(sort=[comparator]))
            with pytest.raises(JMAPYMethodError) as error:
                _ = response.expect_first()
            assert error.value.type == "unsupportedSort"
        # The two it must have still work
        response = await session.execute(
            ContactCard.query(sort=[ContactCard.created, ContactCard.updated])
        )
        assert response.expect_first().ids == []

    run(server, scenario)


def test_page_through_the_cards(server: FakeContactsServer) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        by_date = [ContactCard.created]
        response = await session.execute(
            ContactCard.query(sort=by_date, limit=2, calculate_total=True)
        )
        first = response.expect_first()
        assert first.total == 4
        assert first.position == 0
        assert len(first.ids) == 2
        response = await session.execute(
            ContactCard.query(sort=by_date, position=2, limit=2)
        )
        second = response.expect_first()
        assert second.ids == [ids["joe"], ids["diego"]]
        # From a card on, wherever it now is
        response = await session.execute(
            ContactCard.query(sort=by_date, anchor=ids["joe"], anchor_offset=1)
        )
        assert response.expect_first().ids == [ids["diego"]]

    run(server, scenario)


def test_what_a_query_refuses(server: FakeContactsServer) -> None:
    async def scenario(session: JMAPSession) -> None:
        refused: list[tuple[AnyChain, str]] = [
            (
                ContactCard.query(filter=FilterCondition("shoeSize", 44)),
                "unsupportedFilter",
            ),
            (ContactCard.query(sort=[Comparator("shoeSize")]), "unsupportedSort"),
            (ContactCard.query(anchor="nosuch"), "anchorNotFound"),
            (ContactCard.query_changes("nosuch"), "cannotCalculateChanges"),
            (
                ContactCard.query(filter=FilterCondition("createdBefore", "today")),
                "invalidArguments",
            ),
        ]
        for chain, kind in refused:
            _ = server.add_card(
                server.default_book, {"created": "2025-01-01T00:00:00Z"}
            )
            response = await session.execute(chain)
            with pytest.raises(JMAPYMethodError) as error:
                _ = cast("object", response.expect_first())
            assert error.value.type == kind

    run(server, scenario)


# Keeping up with changes.


def test_how_the_results_of_a_query_changed(server: FakeContactsServer) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        query = ContactCard.email_contains("example")
        response = await session.execute(
            ContactCard.query(filter=query, sort=[ContactCard.created])
        )
        before = response.expect_first()
        assert before.ids == [ids["joe"], ids["diego"]]
        assert before.can_calculate_changes
        # One more matches, and one no longer does
        new = server.add_card(
            server.default_book,
            {
                "created": "2024-06-01T00:00:00Z",
                "emails": {"e": {"address": "new@example.com"}},
            },
        )
        response = await session.execute(ContactCard.set(destroy=[ids["diego"]]))
        assert response.expect_first().destroyed == [ids["diego"]]
        response = await session.execute(
            ContactCard.query_changes(
                before.query_state,
                filter=query,
                sort=[ContactCard.created],
                calculate_total=True,
            )
        )
        changes = response.expect_first()
        assert changes.old_query_state == before.query_state
        assert changes.removed == [ids["diego"]]
        assert [(added.id, added.index) for added in changes.added] == [(new, 1)]
        assert changes.total == 2

    run(server, scenario)


def test_keep_up_with_the_cards(server: FakeContactsServer) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(ContactCard.get(ids=[]))
        state = response.expect_first().state
        new = server.add_card(server.default_book, {"name": {"full": "New"}})
        response = await session.execute(
            ContactCard.set(
                update={ids["joe"]: {ContactCard.kind: None}}, destroy=[ids["acme"]]
            )
        )
        assert response.expect_first().new_state != state
        response = await session.execute(
            ContactCard.changes(state).then(
                lambda changed: ContactCard.get(ids=changed.created)
            )
        )
        changed, got = response.expect_all()
        assert changed.created == [new]
        assert changed.updated == [ids["joe"]]
        assert changed.destroyed == [ids["acme"]]
        (card,) = got.list
        assert card.name is not None
        assert card.name.full == "New"

    run(server, scenario)


def test_a_repository_follows_the_cards(server: FakeContactsServer) -> None:
    # The server pushes each change, as Stalwart does
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        cards = await session.add_repo(ContactCard)
        assert {card.id for card in await cards.get_all()} == {
            ids["joe"],
            ids["diego"],
            ids["family"],
            ids["acme"],
        }
        await pushing(session)
        new = server.add_card(server.default_book, {"name": {"full": "New"}})
        await eventually(lambda: cards.need_sync)
        name = (await cards.get(new)).name
        assert name is not None
        assert name.full == "New"
        # A change made through the session is known at once
        response = await session.execute(ContactCard.set(destroy=[new]))
        assert response.expect_first().destroyed == [new]
        assert new not in {card.id for card in await cards.get_all()}

    run(server, scenario)


# Pictures (RFC 9610, sections 3 and 3.5).


def test_give_a_card_a_photo(server: FakeContactsServer) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        uploaded = await session.upload(PNG, content_type="image/png")
        assert uploaded.blob_id is not None
        response = await session.execute(
            ContactCard.set(
                update={
                    ids["joe"]: {
                        ContactCard.media: {
                            "photo": Media(
                                kind=MediaKind.PHOTO, blob_id=uploaded.blob_id
                            )
                        }
                    }
                }
            ).then(ContactCard.get(ids=[ids["joe"]], properties=[ContactCard.media]))
        )
        changed, got = response.expect_all()
        # The server says what it set: the media type, which it knows of the blob
        assert changed.updated is not None
        echo = changed.updated[ids["joe"]]
        assert echo is not None
        assert echo.media is not None
        assert echo.media["photo"].media_type == "image/png"
        (joe,) = got.list
        assert joe.media is not None
        photo = joe.media["photo"]
        assert (photo.kind, photo.media_type) == ("photo", "image/png")
        assert photo.uri is None
        assert photo.blob_id is not None
        assert photo.blob_id == uploaded.blob_id
        data = b"".join([block async for block in session.download(photo.blob_id)])
        assert data == PNG

    run(server, scenario)


def test_a_picture_sent_in_a_uri_comes_back_as_a_blob(
    server: FakeContactsServer,
) -> None:
    # "any Media with a URI that uses the data: URL scheme SHOULD return a
    # blobId property and omit the uri property" (RFC 9610, section 3)
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(
                create={
                    "k": ContactCard(
                        address_book_ids={server.default_book: True},
                        uid=JOE,
                        media={
                            "logo": Media(
                                kind=MediaKind.LOGO,
                                uri="data:image/gif;base64,R0lGODdhAQABAAAAACw=",
                            ),
                            "sound": Media(
                                kind=MediaKind.SOUND,
                                uri="https://www.example.com/pub/sounds/joe.ogg",
                                media_type="audio/ogg",
                            ),
                        },
                    )
                }
            )
        )
        created = response.expect_first().created
        assert created is not None
        media = created["k"].media
        assert media is not None
        logo, sound = media["logo"], media["sound"]
        assert logo.uri is None
        assert logo.blob_id is not None
        assert logo.media_type == "image/gif"
        # One at a place of its own stays there
        assert sound.uri == "https://www.example.com/pub/sounds/joe.ogg"
        assert sound.blob_id is None
        data = b"".join([block async for block in session.download(logo.blob_id)])
        assert data.startswith(b"GIF87a")

    run(server, scenario)


def test_a_photo_must_be_a_picture(server: FakeContactsServer) -> None:
    # "The server MUST reject attempts to set a file that is not a recognised
    # image type as the photo for a card" (RFC 9610, section 3.5)
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        uploaded = await session.upload(TEXT, content_type="text/plain")
        assert uploaded.blob_id is not None
        for media in (
            Media(kind=MediaKind.PHOTO, blob_id=uploaded.blob_id),
            Media(kind=MediaKind.PHOTO, uri="data:,Not%20a%20picture."),
            # Nor a blob the account doesn't have
            Media(kind=MediaKind.PHOTO, blob_id="nosuch"),
            # And a Media is somewhere: at a uri, or in a blob
            Media(kind=MediaKind.PHOTO),
        ):
            response = await session.execute(
                ContactCard.set(update={ids["joe"]: {ContactCard.media: {"m": media}}})
            )
            refused = response.expect_first().not_updated
            assert refused is not None
            assert refused[ids["joe"]].type == "invalidProperties"
            assert refused[ids["joe"]].properties == ["media"]
        assert "media" not in server.cards()[ids["joe"]]
        # Anything may be kept as a sound, say, with the type the upload gave
        response = await session.execute(
            ContactCard.set(
                update={
                    ids["joe"]: {
                        ContactCard.media: {
                            "m": Media(
                                kind=MediaKind.SOUND,
                                blob_id=uploaded.blob_id,
                                media_type="text/plain",
                            )
                        }
                    }
                }
            )
        )
        assert response.expect_first().updated == {ids["joe"]: None}

    run(server, scenario)


# What the server refuses of a card.


# Each is made for the address book it is to go in, and has one fault.
REFUSED_CARDS: list[tuple[Callable[[str], ContactCard], str]] = [
    # "A card MUST belong to at least one AddressBook" (RFC 9610, section 3)
    (lambda _: ContactCard(address_book_ids={}, uid=NEW), "addressBookIds"),
    # One of the account's
    (
        lambda _: ContactCard(address_book_ids={"nosuch": True}, uid=NEW),
        "addressBookIds",
    ),
    # "The value for each key in the object MUST be true"
    (
        lambda book: ContactCard(address_book_ids={book: False}, uid=NEW),
        "addressBookIds",
    ),
    # "there MUST NOT be more than one ContactCard with the same uid in an
    # Account"
    (lambda book: ContactCard(address_book_ids={book: True}, uid=JOE), "uid"),
    # The server sets the id
    (lambda book: ContactCard(id="mine", address_book_ids={book: True}), "id"),
    # A version of JSContact the server doesn't know
    (
        lambda book: ContactCard(address_book_ids={book: True}, version="9.9"),
        "version",
    ),
    # A value that isn't of the property's type (RFC 9553, section 1.7.2)
    (
        lambda book: ContactCard(
            address_book_ids={book: True},
            notes={"n": Note(note="Hello", created=dt.datetime.now(dt.UTC))},
            created="yesterday",  # pyright: ignore[reportArgumentType]
        ),
        "created",
    ),
    # A mandatory property that is missing (section 1.7)
    (
        lambda book: ContactCard(
            address_book_ids={book: True},
            nicknames={"n": Nickname()},  # pyright: ignore[reportCallIssue]
        ),
        "nicknames",
    ),
]


@pytest.mark.parametrize(("make", "invalid"), REFUSED_CARDS)
def test_a_card_the_server_refuses(
    server: FakeContactsServer,
    make: Callable[[str], ContactCard],
    invalid: str,
) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        card = make(server.default_book)
        response = await session.execute(ContactCard.set(create={"k": card}))
        refused = response.expect_first().not_created
        assert refused is not None
        assert refused["k"].type == "invalidProperties"
        assert refused["k"].properties == [invalid]
        assert set(server.cards()) == {
            ids[name] for name in ("joe", "diego", "family", "acme")
        }

    run(server, scenario)


@pytest.mark.parametrize(
    ("patch", "invalid"),
    [
        # Stalwart lets no uid change, and no server two of the same
        ({ContactCard.uid: DIEGO}, "uid"),
        ({ContactCard.uid: "urn:uuid:another"}, "uid"),
        # RFC 9553 makes it mandatory (section 2.1.9)
        ({ContactCard.uid: None}, "uid"),
        ({ContactCard.id: "other"}, "id"),
        # A property that is neither JSContact's nor a vendor's
        ({"shoeSize": 44}, "shoeSize"),
        ({"name/shoeSize": 44}, "name"),
        # Nor one whose name differs only in case (section 1.7.1)
        ({"prodid": "ACME Contacts App version 1.23.5"}, "prodid"),
        # An object that says it is of another type (section 1.3.4)
        ({"name/@type": "Nickname"}, "name"),
    ],
)
def test_a_change_the_server_refuses(
    server: FakeContactsServer, patch: dict[object, object], invalid: str
) -> None:
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(update={ids["joe"]: patch, "nosuch": {}})  # pyright: ignore[reportArgumentType]
        )
        refused = response.expect_first().not_updated
        assert refused is not None
        assert refused[ids["joe"]].type == "invalidProperties"
        assert refused[ids["joe"]].properties == [invalid]
        assert refused["nosuch"].type == "notFound"
        assert server.cards()[ids["joe"]]["uid"] == JOE

    run(server, scenario)


def test_a_card_is_in_no_more_address_books_than_the_account_allows(
    server: FakeContactsServer,
) -> None:
    # Its maxAddressBooksPerCard (RFC 9610, section 1.4.1), which is 10 here
    books = [server.default_book] + [
        server.add_address_book(f"Book {number}") for number in range(10)
    ]

    async def scenario(session: JMAPSession) -> None:
        settings = session.capability(ContactsCapability).account_settings(ACCOUNT)
        assert settings.max_address_books_per_card == len(books) - 1
        response = await session.execute(
            ContactCard.set(
                create={
                    "most": ContactCard(
                        address_book_ids=dict.fromkeys(books[:-1], True), uid=JOE
                    ),
                    "all": ContactCard(
                        address_book_ids=dict.fromkeys(books, True), uid=DIEGO
                    ),
                }
            )
        )
        answer = response.expect_first()
        assert answer.created is not None
        assert list(answer.created) == ["most"]
        assert answer.not_created is not None
        assert answer.not_created["all"].properties == ["addressBookIds"]

    run(server, scenario)


# Another user's address books (RFC 9610, sections 1.3 and 2).


def test_the_cards_of_a_shared_address_book(server: FakeContactsServer) -> None:
    team = server.share("Team")
    hidden = server.share("Private")
    server.address_books(SHARED)[hidden]["shareWith"] = None
    seen = server.add_card(team, {"name": {"full": "Seen"}}, account=SHARED)
    unseen = server.add_card(hidden, account=SHARED)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.get(account_id=SHARED).then(
                ContactCard.query(account_id=SHARED)
            )
        )
        got, found = response.expect_all()
        assert [card.id for card in got.list] == [seen]
        assert found.ids == [seen]
        assert got.list[0].address_book_ids == {team: True}
        # Which the user may read, and no more
        response = await session.execute(
            ContactCard.set(
                create={
                    "k": ContactCard(
                        address_book_ids={team: True}, name=Name(full="Mine")
                    )
                },
                update={
                    seen: {ContactCard.name: Name(full="Changed")},
                    unseen: {ContactCard.name: Name(full="Changed")},
                },
                destroy=[seen, unseen],
                account_id=SHARED,
            )
        )
        answer = response.expect_first()
        assert answer.not_created is not None
        assert answer.not_created["k"].type == "forbidden"
        assert answer.not_updated is not None
        assert answer.not_updated[seen].type == "forbidden"
        assert answer.not_updated[unseen].type == "notFound"
        assert answer.not_destroyed is not None
        assert answer.not_destroyed[seen].type == "forbidden"
        assert answer.not_destroyed[unseen].type == "notFound"
        assert set(server.cards(SHARED)) == {seen, unseen}

    run(server, scenario)


def test_write_to_a_shared_address_book(server: FakeContactsServer) -> None:
    team = server.share("Team", may_write=True)
    theirs = server.add_card(team, {"name": {"full": "Theirs"}}, account=SHARED)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.set(
                create={
                    "k": ContactCard(
                        address_book_ids={team: True}, name=Name(full="Mine")
                    )
                },
                destroy=[theirs],
                account_id=SHARED,
            )
        )
        answer = response.expect_first()
        assert answer.created is not None
        assert answer.destroyed == [theirs]
        assert list(server.cards(SHARED)) == [answer.created["k"].id]

    run(server, scenario)


# Copying between accounts (RFC 9610, section 3.6).


def test_copy_a_card_from_a_shared_address_book(server: FakeContactsServer) -> None:
    team = server.share("Team")
    theirs = server.add_card(
        team,
        {
            "uid": JOE,
            "name": {"full": "Joe Bloggs"},
            "media": {
                "photo": {"kind": "photo", "blobId": "G0", "mediaType": "image/png"}
            },
        },
        account=SHARED,
    )
    server.accounts[SHARED].blobs["G0"] = ("image/png", PNG)

    async def scenario(session: JMAPSession) -> None:
        # The create names the card by its id in the other account, and gives
        # what the copy is to have in place of the original's
        response = await session.execute(
            ContactCard.copy(
                from_account_id=SHARED,
                account_id=ACCOUNT,
                create={
                    "k": ContactCard(
                        id=theirs, address_book_ids={server.default_book: True}
                    )
                },
            )
        )
        copied = response.expect_first()
        assert (copied.from_account_id, copied.account_id) == (SHARED, ACCOUNT)
        assert copied.old_state != copied.new_state
        assert copied.created is not None
        mine = copied.created["k"].id
        assert mine != theirs
        # The same card, by its uid, in an address book of this account
        assert server.cards()[mine] == {
            **server.cards(SHARED)[theirs],
            "id": mine,
            "addressBookIds": {server.default_book: True},
        }
        # With its picture
        data = b"".join([block async for block in session.download("G0")])
        assert data == PNG
        # The original is still there
        assert theirs in server.cards(SHARED)

    run(server, scenario)


def test_move_a_card_to_another_account(server: FakeContactsServer) -> None:
    # A copy, then a ContactCard/set of the server's that destroys the original
    # (RFC 8620, section 5.4)
    team = server.share("Team", may_write=True)
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.copy(
                from_account_id=ACCOUNT,
                account_id=SHARED,
                create={"k": ContactCard(id=ids["joe"], address_book_ids={team: True})},
                on_success_destroy_original=True,
            )
        )
        copied = response.expect_first()
        assert copied.created is not None
        destroyed = response.implicit(SetResponse[ContactCard])
        assert destroyed.account_id == ACCOUNT
        assert destroyed.destroyed == [ids["joe"]]
        assert ids["joe"] not in server.cards()
        assert server.cards(SHARED)[copied.created["k"].id]["uid"] == JOE

    run(server, scenario)


def test_the_original_stays_if_it_changed_meanwhile(server: FakeContactsServer) -> None:
    # `destroy_from_if_in_state` is the ifInState of the server's /set
    team = server.share("Team", may_write=True)
    ids = people(server)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.copy(
                from_account_id=ACCOUNT,
                account_id=SHARED,
                create={"k": ContactCard(id=ids["joe"], address_book_ids={team: True})},
                on_success_destroy_original=True,
                destroy_from_if_in_state="0",
            )
        )
        assert response.expect_first().created is not None
        with pytest.raises(JMAPYMethodError) as error:
            _ = response.implicit(SetResponse[ContactCard])
        assert error.value.type == "stateMismatch"
        assert ids["joe"] in server.cards()

    run(server, scenario)


def test_a_card_the_account_already_has_is_not_copied(
    server: FakeContactsServer,
) -> None:
    # By its uid, which no two cards of an account share (RFC 9610, section 3)
    team = server.share("Team")
    ids = people(server)
    theirs = server.add_card(team, {"uid": JOE}, account=SHARED)
    create = {"k": ContactCard(id=theirs, address_book_ids={server.default_book: True})}

    async def scenario(session: JMAPSession) -> None:
        # RFC 8620 has an error for it, which names the card that is there
        response = await session.execute(
            ContactCard.copy(from_account_id=SHARED, account_id=ACCOUNT, create=create)
        )
        copied = response.expect_first()
        assert copied.created is None
        assert copied.not_created is not None
        assert copied.not_created["k"].type == "alreadyExists"
        assert copied.not_created["k"].existing_id == ids["joe"]
        # Stalwart 1.3 answers as it does for a create
        server.names_duplicates = False
        response = await session.execute(
            ContactCard.copy(
                from_account_id=SHARED,
                account_id=ACCOUNT,
                create=create,
                # Nothing was copied, so nothing is destroyed
                on_success_destroy_original=True,
            )
        )
        refused = response.expect_first().not_created
        assert refused is not None
        assert refused["k"].type == "invalidProperties"
        assert refused["k"].properties == ["uid"]
        assert theirs in server.cards(SHARED)

    run(server, scenario)


def test_what_a_copy_refuses(server: FakeContactsServer) -> None:
    team = server.share("Team")
    theirs = server.add_card(team, {"uid": JOE}, account=SHARED)
    book = server.default_book

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            ContactCard.copy(
                from_account_id=SHARED,
                account_id=ACCOUNT,
                create={
                    # The address books of the original are the other account's
                    "books": ContactCard(id=theirs),  # pyright: ignore[reportCallIssue]
                    "unknown": ContactCard(id="nosuch", address_book_ids={book: True}),
                },
            )
        )
        refused = response.expect_first().not_created
        assert refused is not None
        assert refused["books"].type == "invalidProperties"
        assert refused["books"].properties == ["addressBookIds"]
        assert refused["unknown"].type == "notFound"
        create = {"k": ContactCard(id=theirs, address_book_ids={book: True})}
        for chain, kind in [
            (
                ContactCard.copy(
                    from_account_id="nosuch", account_id=ACCOUNT, create=create
                ),
                "fromAccountNotFound",
            ),
            # The two accounts "MUST be different" (RFC 8620, section 5.4)
            (
                ContactCard.copy(
                    from_account_id=ACCOUNT, account_id=ACCOUNT, create=create
                ),
                "invalidArguments",
            ),
            (
                ContactCard.copy(
                    from_account_id=SHARED,
                    account_id=ACCOUNT,
                    create=create,
                    if_from_in_state="0",
                ),
                "stateMismatch",
            ),
            (
                ContactCard.copy(
                    from_account_id=SHARED,
                    account_id=ACCOUNT,
                    create=create,
                    if_in_state="nosuch",
                ),
                "stateMismatch",
            ),
        ]:
            response = await session.execute(chain)
            with pytest.raises(JMAPYMethodError) as error:
                _ = response.expect_first()
            assert error.value.type == kind
        assert server.cards() == {}
        # In the states they are in, it goes through
        response = await session.execute(
            ContactCard.get(ids=[], account_id=SHARED).then(ContactCard.get(ids=[]))
        )
        theirs_state, mine_state = (got.state for got in response.expect_all())
        response = await session.execute(
            ContactCard.copy(
                from_account_id=SHARED,
                account_id=ACCOUNT,
                create=create,
                if_from_in_state=theirs_state,
                if_in_state=mine_state,
            )
        )
        assert response.expect_first().created is not None

    run(server, scenario)
