# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

# The examples are in the scripts the RFCs print them in.
# ruff: noqa: RUF001

"""
The examples of RFC 9610 and of RFC 9553, each as a test.

RFC 9610, section 4, prints two exchanges: fetching the address books and the
cards of an account (4.1), and changing the default address book (4.2). For
each request, the library builds the same request: `sent` gives a chain's calls
as they go to the server, to compare with the example's JSON whole. For each
response, `read` reads it as the answers to that chain's calls.

A ContactCard is a JSContact Card, so the examples of RFC 9553 are examples of
what a card holds. It has 44 figures, and all but two are JSON (Figures 2 and 5
are ABNF): one whole Card, and 41 that show some of a Card's properties. For
each, the constructors make a card that sends the properties as printed, and the
models read them, into the classes that declare them, and send them back the
same. `FIGURES` has them in the RFC's order, and what follows it tests them.

The JSON here is copied from the RFCs, not written from the library's classes,
so a name the library has wrong fails. Where a verified erratum corrects a
figure, the corrected text is the one here, and a comment says so.
"""

import datetime as dt
from functools import partial
from typing import Any, cast

import pytest
from jmapy.orm.base import DEFAULT_ACCOUNT, AnyChain, MethodChain
from pydantic import TypeAdapter

from jmapy.capability.contacts import AddressBook, ContactCard
from jmapy.capability.contacts.jscontact import (
    Address,
    AddressComponent,
    Anniversary,
    Author,
    Calendar,
    CryptoKey,
    Directory,
    EmailAddress,
    JSContactObject,
    LanguagePref,
    Link,
    Media,
    Name,
    NameComponent,
    Nickname,
    Note,
    OnlineService,
    Organization,
    OrgUnit,
    PartialDate,
    PersonalInfo,
    Phone,
    Pronouns,
    Relation,
    SchedulingAddress,
    SpeakToAs,
    Timestamp,
    Title,
)

type JSON = dict[str, Any]


def sent(chain: AnyChain, account: str) -> list[list[object]]:
    """
    Return the calls of `chain` as a request sends them: its methodCalls.

    In `account` where a call names none, as a session fills in. The call ids
    are "0", "1" and so on, in the result references too, as the examples of
    most specifications number them: jmapy's own are random, and a client may
    use any (RFC 8620, section 3.2). If an example has other ids, compare with
    it renumbered, and say so.
    """
    ids = {call.call_id: str(place) for place, call in enumerate(chain.calls)}
    return [
        [
            call.method_name,
            {
                # A result reference is the value of an argument named "#..."
                key: {**value, "resultOf": ids[value["resultOf"]]}
                if key.startswith("#")
                else account
                if isinstance(value, DEFAULT_ACCOUNT)
                else value
                for key, value in call.args.items()  # pyright: ignore[reportAny]
            },
            ids[call.call_id],
        ]
        for call in chain.calls
    ]


def read[*Ts](chain: MethodChain[*Ts], responses: list[list[object]]) -> tuple[*Ts]:
    """
    Read an example's responses, its methodResponses, as the answers to `chain`.

    Each is read as the response of the call in its place, so the example must
    answer every call, in order.
    """
    answers: list[object] = []
    for call, response in zip(chain.calls, responses, strict=True):
        name, args, _ = response
        assert name == call.method_name
        answer = cast("object", TypeAdapter(call.resp_cls).validate_python(args))
        answers.append(answer)
    return cast("tuple[*Ts]", tuple(answers))


# RFC 9610, section 4. The account of its examples has the id "a0x9".

ACCOUNT = "a0x9"
PERSONAL = "062adcfa-105d-455c-bc60-6db68b69c3f3"
AUTOSAVED = "cd40089d-35f9-4fd7-980b-ba3a9f1d74fe"


def test_fetching_initial_data() -> None:
    # RFC 9610, section 4.1, Figure 1: "fetch all the address books and
    # contacts". The RFC prints both calls with no "ids" at all, where jmapy
    # sends "ids": null. Both ask for every record: "If null, then all records
    # of the data type are returned" (RFC 8620, section 5.1).
    chain = AddressBook.get().then(ContactCard.get())
    assert sent(chain, ACCOUNT) == [
        ["AddressBook/get", {"accountId": "a0x9", "ids": None}, "0"],
        ["ContactCard/get", {"accountId": "a0x9", "ids": None}, "1"],
    ]

    # Figure 2: its response, whole. The card has no "@type", "version" or
    # "uid", though a Card must have all three (RFC 9553, section 2.1).
    books, cards = read(
        chain,
        [
            [
                "AddressBook/get",
                {
                    "accountId": "a0x9",
                    "list": [
                        {
                            "id": "062adcfa-105d-455c-bc60-6db68b69c3f3",
                            "name": "Personal",
                            "description": None,
                            "sortOrder": 0,
                            "isDefault": True,
                            "isSubscribed": True,
                            "shareWith": {
                                "3f1502e0-63fe-4335-9ff3-e739c188f5dd": {
                                    "mayRead": True,
                                    "mayWrite": False,
                                    "mayShare": False,
                                    "mayDelete": False,
                                }
                            },
                            "myRights": {
                                "mayRead": True,
                                "mayWrite": True,
                                "mayShare": True,
                                "mayDelete": False,
                            },
                        },
                        {
                            "id": "cd40089d-35f9-4fd7-980b-ba3a9f1d74fe",
                            "name": "Autosaved",
                            "description": None,
                            "sortOrder": 1,
                            "isDefault": False,
                            "isSubscribed": True,
                            "shareWith": None,
                            "myRights": {
                                "mayRead": True,
                                "mayWrite": True,
                                "mayShare": True,
                                "mayDelete": False,
                            },
                        },
                    ],
                    "notFound": [],
                    "state": "~4144",
                },
                "0",
            ],
            [
                "ContactCard/get",
                {
                    "accountId": "a0x9",
                    "list": [
                        {
                            "id": "3",
                            "addressBookIds": {
                                "062adcfa-105d-455c-bc60-6db68b69c3f3": True
                            },
                            "name": {
                                "components": [
                                    {"kind": "given", "value": "Joe"},
                                    {"kind": "surname", "value": "Bloggs"},
                                ],
                                "isOrdered": True,
                            },
                            "emails": {
                                "0": {
                                    "contexts": {"private": True},
                                    "address": "joe.bloggs@example.com",
                                }
                            },
                        }
                    ],
                    "notFound": [],
                    "state": "ewarbckaqJ::112",
                },
                "1",
            ],
        ],
    )
    assert (books.account_id, books.state, books.not_found) == ("a0x9", "~4144", [])
    personal, autosaved = books.list
    assert (personal.id, personal.name) == (PERSONAL, "Personal")
    assert personal.description is None
    assert personal.sort_order == 0
    assert personal.is_default
    assert personal.is_subscribed
    assert personal.share_with is not None
    (shared,) = personal.share_with.values()
    assert list(personal.share_with) == ["3f1502e0-63fe-4335-9ff3-e739c188f5dd"]
    assert shared.may_read
    assert (shared.may_write, shared.may_share, shared.may_delete) == (
        False,
        False,
        False,
    )
    mine = personal.my_rights
    assert (mine.may_read, mine.may_write, mine.may_share) == (True, True, True)
    assert not mine.may_delete
    assert (autosaved.id, autosaved.name) == (AUTOSAVED, "Autosaved")
    assert autosaved.sort_order == 1
    assert not autosaved.is_default
    assert autosaved.share_with is None

    assert (cards.account_id, cards.state) == ("a0x9", "ewarbckaqJ::112")
    assert cards.not_found == []
    (joe,) = cards.list
    assert joe.id == "3"
    assert joe.address_book_ids == {PERSONAL: True}
    assert joe.name is not None
    assert joe.name.components is not None
    assert [(part.kind, part.value) for part in joe.name.components] == [
        ("given", "Joe"),
        ("surname", "Bloggs"),
    ]
    assert joe.name.is_ordered
    assert joe.emails is not None
    assert joe.emails["0"].contexts == {"private": True}
    assert joe.emails["0"].address == "joe.bloggs@example.com"
    assert joe.uid is None


def test_changing_the_default_address_book() -> None:
    # RFC 9610, section 4.2, Figure 3: "change the default address book from
    # 'Personal' to 'Autosaved' (and makes no other change)"
    chain = AddressBook.set(on_success_set_is_default=AUTOSAVED)
    assert sent(chain, ACCOUNT) == [
        [
            "AddressBook/set",
            {
                "accountId": "a0x9",
                "onSuccessSetIsDefault": "cd40089d-35f9-4fd7-980b-ba3a9f1d74fe",
            },
            "0",
        ],
    ]

    # Figure 4: its response, as the RFC prints it. "oldState" and "newState"
    # are inside "updated", which maps the id of an address book to an object;
    # they are properties of the response (RFC 8620, section 5.3). That is a
    # slip of the figure, with no erratum, and no client can read it so.
    printed: list[list[object]] = [
        [
            "AddressBook/set",
            {
                "accountId": "a0x9",
                "updated": {
                    "cd40089d-35f9-4fd7-980b-ba3a9f1d74fe": {"isDefault": True},
                    "062adcfa-105d-455c-bc60-6db68b69c3f3": {"isDefault": False},
                    "oldState": "~4144",
                    "newState": "~4148",
                },
            },
            "0",
        ],
    ]
    with pytest.raises(TypeError, match="Expected dict or AddressBook"):
        _ = read(chain, printed)

    # With the two states where a server sends them
    (changed,) = read(
        chain,
        [
            [
                "AddressBook/set",
                {
                    "accountId": "a0x9",
                    "oldState": "~4144",
                    "newState": "~4148",
                    "updated": {
                        "cd40089d-35f9-4fd7-980b-ba3a9f1d74fe": {"isDefault": True},
                        "062adcfa-105d-455c-bc60-6db68b69c3f3": {"isDefault": False},
                    },
                },
                "0",
            ],
        ],
    )
    assert (changed.account_id, changed.old_state) == ("a0x9", "~4144")
    assert changed.new_state == "~4148"
    # "Any changes ... MUST be reported in the 'updated' argument" (section
    # 2.3): the server sets isDefault, on the one address book and on the other
    assert changed.updated is not None
    autosaved, personal = changed.updated[AUTOSAVED], changed.updated[PERSONAL]
    assert autosaved is not None
    assert autosaved.is_default
    assert personal is not None
    assert not personal.is_default


# RFC 9553. A ContactCard is in an address book, which a Card isn't, so each
# card made here is in this one.

BOOK = {"b1": True}
card = partial(ContactCard, address_book_ids=BOOK)

# A key that isn't an OpenPGP one was printed in Figure 35: erratum 9323 has
# this in its place. The RFC wraps it, as here.
PGP_KEY = (
    "data:application/pgp-keys;base64,LS0tLS1CRUdJTiBQR1AgUF"
    "VCTElDIEtFWSBCTE9DSy0tLS0tCgp4bElFWmVFYWdCTUlLb1pJemowR"
    "EFRY0NBd1QvdGVlMGtDVVd1dVp4RWViK2dVTCtiTWZvRlVpZzR2Zyt2"
    "RitUCk04QU8ycGYxSFkyb1R2eFRyZkZ1dE1sZlhPZkd0NTgwbjF3M0g"
    "rNE1vcTQ4UmR1N3pSdEtiMmh1SUVSdlpTQTgKYW1SdlpVQmxlR0Z0Y0"
    "d4bExtTnZiVDdDWVFRVEV3Z0FDUVVDWmVFYWdBSWJBd0FLQ1JEY2EwS"
    "TYxL0Rtd0JzQwpBUURWeDBldEk1c2g1TVhpZlFvVVJVRG80SVl5bXNw"
    "eFc2Rnc5bEw1ZDFwa1VnRUE5dG0yZlpMRGUwYTUzTGpSCmdDYkNEek9"
    "ucGV3QzJ2dXFUZStscGhHb0VjTT0KPXhLQWEKLS0tLS1FTkQgUEdQIF"
    "BVQkxJQyBLRVkgQkxPQ0stLS0tLQo="
)

# For each figure: the properties of a Card as the RFC prints them, and a card
# made here that is to send them.
FIGURES = [
    pytest.param(
        # Section 1.5.4, Figure 1: "Example of a phonetic Property for the
        # Name 'John Smith' as Pronounced in the USA"
        {
            "name": {
                "components": [
                    {"kind": "given", "value": "John", "phonetic": "/ˈdʒɑːn/"},
                    {"kind": "surname", "value": "Smith", "phonetic": "/smɪθ/"},
                ],
                "phoneticSystem": "ipa",
            }
        },
        card(
            name=Name(
                components=[
                    NameComponent(kind="given", value="John", phonetic="/ˈdʒɑːn/"),
                    NameComponent(kind="surname", value="Smith", phonetic="/smɪθ/"),
                ],
                phonetic_system="ipa",
            )
        ),
        id="1-phonetic",
    ),
    pytest.param(
        # Section 1.8.2, Figure 4: "Example of a Vendor-Specific Value"
        {"kind": "example.com:baz"},
        card(kind="example.com:baz"),
        id="4-vendor-specific-value",
    ),
    pytest.param(
        # Section 2, Figure 6: "Example of a Basic Card", the one figure that
        # is a whole Card
        {
            "@type": "Card",
            "version": "1.0",
            "uid": "22B2C7DF-9120-4969-8460-05956FE6B065",
            "kind": "individual",
            "name": {
                "components": [
                    {"kind": "given", "value": "John"},
                    {"kind": "surname", "value": "Doe"},
                ],
                "isOrdered": True,
            },
        },
        card(
            uid="22B2C7DF-9120-4969-8460-05956FE6B065",
            kind="individual",
            name=Name(
                components=[
                    NameComponent(kind="given", value="John"),
                    NameComponent(kind="surname", value="Doe"),
                ],
                is_ordered=True,
            ),
        ),
        id="6-basic-card",
    ),
    pytest.param(
        # Section 2.1.2, Figure 7: "Example for the version Property". A card
        # made here has it without being told.
        {"version": "1.0"},
        card(),
        id="7-version",
    ),
    pytest.param(
        # Section 2.1.3, Figure 8: "Example for the created Property"
        {"created": "2022-09-30T14:35:10Z"},
        card(created=dt.datetime(2022, 9, 30, 14, 35, 10, tzinfo=dt.UTC)),
        id="8-created",
    ),
    pytest.param(
        # Section 2.1.4, Figure 9: "Example for the kind Property"
        {"kind": "individual"},
        card(kind="individual"),
        id="9-kind",
    ),
    pytest.param(
        # Section 2.1.5, Figure 10: "Example for the language Property"
        {"language": "de-AT"},
        card(language="de-AT"),
        id="10-language",
    ),
    pytest.param(
        # Section 2.1.6, Figure 11: "Example for the members Property"
        {
            "kind": "group",
            "name": {"full": "The Doe family"},
            "uid": "urn:uuid:ab4310aa-fa43-11e9-8f0b-362b9e155667",
            "members": {
                "urn:uuid:03a0e51f-d1aa-4385-8a53-e29025acd8af": True,
                "urn:uuid:b8767877-b4a1-4c70-9acc-505d3819e519": True,
            },
        },
        card(
            kind="group",
            name=Name(full="The Doe family"),
            uid="urn:uuid:ab4310aa-fa43-11e9-8f0b-362b9e155667",
            members={
                "urn:uuid:03a0e51f-d1aa-4385-8a53-e29025acd8af": True,
                "urn:uuid:b8767877-b4a1-4c70-9acc-505d3819e519": True,
            },
        ),
        id="11-members",
    ),
    pytest.param(
        # Section 2.1.7, Figure 12: "Example for the prodId Property"
        {"prodId": "ACME Contacts App version 1.23.5"},
        card(prod_id="ACME Contacts App version 1.23.5"),
        id="12-prodId",
    ),
    pytest.param(
        # Section 2.1.8, Figure 13: "Example for the relatedTo Property". The
        # second relation is of no named kind, and its set is printed empty.
        {
            "relatedTo": {
                "urn:uuid:f81d4fae-7dec-11d0-a765-00a0c91e6bf6": {
                    "relation": {"friend": True}
                },
                "8cacdfb7d1ffdb59@example.com": {"relation": {}},
            }
        },
        card(
            related_to={
                "urn:uuid:f81d4fae-7dec-11d0-a765-00a0c91e6bf6": Relation(
                    relation={"friend": True}
                ),
                "8cacdfb7d1ffdb59@example.com": Relation(relation={}),
            }
        ),
        id="13-relatedTo",
    ),
    pytest.param(
        # Section 2.1.9, Figure 14: "Example for the uid Property"
        {"uid": "urn:uuid:f81d4fae-7dec-11d0-a765-00a0c91e6bf6"},
        card(uid="urn:uuid:f81d4fae-7dec-11d0-a765-00a0c91e6bf6"),
        id="14-uid",
    ),
    pytest.param(
        # Section 2.1.10, Figure 15: "Example for the updated Property"
        {"updated": "2021-10-31T22:27:10Z"},
        card(updated=dt.datetime(2021, 10, 31, 22, 27, 10, tzinfo=dt.UTC)),
        id="15-updated",
    ),
    pytest.param(
        # Section 2.2.1.1, Figure 16: "Example of a Surname with Two Words"
        {
            "name": {
                "components": [
                    {"kind": "given", "value": "Vincent"},
                    {"kind": "surname", "value": "van Gogh"},
                ],
                "isOrdered": True,
            }
        },
        card(
            name=Name(
                components=[
                    NameComponent(kind="given", value="Vincent"),
                    NameComponent(kind="surname", value="van Gogh"),
                ],
                is_ordered=True,
            )
        ),
        id="16-surname-with-two-words",
    ),
    pytest.param(
        # Section 2.2.1.1, Figure 17: "Example of a Second Surname"
        {
            "name": {
                "components": [
                    {"kind": "given", "value": "Diego"},
                    {"kind": "surname", "value": "Rivera"},
                    {"kind": "surname2", "value": "Barrientos"},
                ],
                "isOrdered": True,
            }
        },
        card(
            name=Name(
                components=[
                    NameComponent(kind="given", value="Diego"),
                    NameComponent(kind="surname", value="Rivera"),
                    NameComponent(kind="surname2", value="Barrientos"),
                ],
                is_ordered=True,
            )
        ),
        id="17-second-surname",
    ),
    pytest.param(
        # Section 2.2.1.1, Figure 18: "Example for the full Property". The RFC
        # prints the property alone; it is in a name (erratum 8265).
        {"name": {"full": "Mr. John Q. Public, Esq."}},
        card(name=Name(full="Mr. John Q. Public, Esq.")),
        id="18-full",
    ),
    pytest.param(
        # Section 2.2.1.1, Figure 19: "Example for the sortAs Property"
        {
            "name": {
                "components": [
                    {"kind": "given", "value": "Robert"},
                    {"kind": "given2", "value": "Pau"},
                    {"kind": "surname", "value": "Shou Chang"},
                ],
                "sortAs": {"surname": "Pau Shou Chang", "given": "Robert"},
                "isOrdered": True,
            }
        },
        card(
            name=Name(
                components=[
                    NameComponent(kind="given", value="Robert"),
                    NameComponent(kind="given2", value="Pau"),
                    NameComponent(kind="surname", value="Shou Chang"),
                ],
                sort_as={"surname": "Pau Shou Chang", "given": "Robert"},
                is_ordered=True,
            )
        ),
        id="19-sortAs",
    ),
    pytest.param(
        # Section 2.2.1.1, Figure 20: "Example for the phonetic and
        # localizations Properties". The RFC prints it in braces, with an
        # "@type" and without the rest of what a Card must have; it is some of a
        # Card's properties, as the other figures are (erratum 8263).
        {
            "language": "zh-Hant",
            "name": {
                "components": [
                    {"kind": "surname", "value": "孫"},
                    {"kind": "given", "value": "中山"},
                    {"kind": "given2", "value": "文"},
                    {"kind": "given2", "value": "逸仙"},
                ]
            },
            "localizations": {
                "yue": {
                    "name/phoneticSystem": "jyut",
                    "name/phoneticScript": "Latn",
                    "name/components/0/phonetic": "syun1",
                    "name/components/1/phonetic": "zung1saan1",
                    "name/components/2/phonetic": "man4",
                    "name/components/3/phonetic": "jat6sin1",
                }
            },
        },
        card(
            language="zh-Hant",
            name=Name(
                components=[
                    NameComponent(kind="surname", value="孫"),
                    NameComponent(kind="given", value="中山"),
                    NameComponent(kind="given2", value="文"),
                    NameComponent(kind="given2", value="逸仙"),
                ]
            ),
            localizations={
                "yue": {
                    "name/phoneticSystem": "jyut",
                    "name/phoneticScript": "Latn",
                    "name/components/0/phonetic": "syun1",
                    "name/components/1/phonetic": "zung1saan1",
                    "name/components/2/phonetic": "man4",
                    "name/components/3/phonetic": "jat6sin1",
                }
            },
        ),
        id="20-phonetic-and-localizations",
    ),
    pytest.param(
        # Section 2.2.2, Figure 21: "Example for the nicknames Property"
        {"nicknames": {"k391": {"name": "Johnny"}}},
        card(nicknames={"k391": Nickname(name="Johnny")}),
        id="21-nicknames",
    ),
    pytest.param(
        # Section 2.2.3, Figure 22: "Example for the organizations Property"
        {
            "organizations": {
                "o1": {
                    "name": "ABC, Inc.",
                    "units": [
                        {"name": "North American Division"},
                        {"name": "Marketing"},
                    ],
                    "sortAs": "ABC",
                }
            }
        },
        card(
            organizations={
                "o1": Organization(
                    name="ABC, Inc.",
                    units=[
                        OrgUnit(name="North American Division"),
                        OrgUnit(name="Marketing"),
                    ],
                    sort_as="ABC",
                )
            }
        ),
        id="22-organizations",
    ),
    pytest.param(
        # Section 2.2.4, Figure 23: "Example for the speakToAs Property"
        {
            "speakToAs": {
                "grammaticalGender": "neuter",
                "pronouns": {
                    "k19": {"pronouns": "they/them", "pref": 2},
                    "k32": {"pronouns": "xe/xir", "pref": 1},
                },
            }
        },
        card(
            speak_to_as=SpeakToAs(
                grammatical_gender="neuter",
                pronouns={
                    "k19": Pronouns(pronouns="they/them", pref=2),
                    "k32": Pronouns(pronouns="xe/xir", pref=1),
                },
            )
        ),
        id="23-speakToAs",
    ),
    pytest.param(
        # Section 2.2.5, Figure 24: "Example for the titles Property"
        {
            "titles": {
                "le9": {"kind": "title", "name": "Research Scientist"},
                "k2": {
                    "kind": "role",
                    "name": "Project Leader",
                    "organizationId": "o2",
                },
            },
            "organizations": {"o2": {"name": "ABC, Inc."}},
        },
        card(
            titles={
                "le9": Title(kind="title", name="Research Scientist"),
                "k2": Title(kind="role", name="Project Leader", organization_id="o2"),
            },
            organizations={"o2": Organization(name="ABC, Inc.")},
        ),
        id="24-titles",
    ),
    pytest.param(
        # Section 2.3.1, Figure 25: "Example for the emails Property"
        {
            "emails": {
                "e1": {
                    "contexts": {"work": True},
                    "address": "jqpublic@xyz.example.com",
                },
                "e2": {"address": "jane_doe@example.com", "pref": 1},
            }
        },
        card(
            emails={
                "e1": EmailAddress(
                    contexts={"work": True}, address="jqpublic@xyz.example.com"
                ),
                "e2": EmailAddress(address="jane_doe@example.com", pref=1),
            }
        ),
        id="25-emails",
    ),
    pytest.param(
        # Section 2.3.2, Figure 26: "Example for the onlineServices Property"
        {
            "onlineServices": {
                "x1": {"uri": "xmpp:alice@example.com"},
                "x2": {
                    "service": "Mastodon",
                    "user": "@alice@example2.com",
                    "uri": "https://example2.com/@alice",
                },
            }
        },
        card(
            online_services={
                "x1": OnlineService(uri="xmpp:alice@example.com"),
                "x2": OnlineService(
                    service="Mastodon",
                    user="@alice@example2.com",
                    uri="https://example2.com/@alice",
                ),
            }
        ),
        id="26-onlineServices",
    ),
    pytest.param(
        # Section 2.3.3, Figure 27: "Example for the phones Property"
        {
            "phones": {
                "tel0": {
                    "contexts": {"private": True},
                    "features": {"voice": True},
                    "number": "tel:+1-555-555-5555;ext=5555",
                    "pref": 1,
                },
                "tel3": {"contexts": {"work": True}, "number": "tel:+1-201-555-0123"},
            }
        },
        card(
            phones={
                "tel0": Phone(
                    contexts={"private": True},
                    features={"voice": True},
                    number="tel:+1-555-555-5555;ext=5555",
                    pref=1,
                ),
                "tel3": Phone(contexts={"work": True}, number="tel:+1-201-555-0123"),
            }
        ),
        id="27-phones",
    ),
    pytest.param(
        # Section 2.3.4, Figure 28: "Example for the preferredLanguages
        # Property"
        {
            "preferredLanguages": {
                "l1": {"language": "en", "contexts": {"work": True}, "pref": 1},
                "l2": {"language": "fr", "contexts": {"work": True}, "pref": 2},
                "l3": {"language": "fr", "contexts": {"private": True}},
            }
        },
        card(
            preferred_languages={
                "l1": LanguagePref(language="en", contexts={"work": True}, pref=1),
                "l2": LanguagePref(language="fr", contexts={"work": True}, pref=2),
                "l3": LanguagePref(language="fr", contexts={"private": True}),
            }
        ),
        id="28-preferredLanguages",
    ),
    pytest.param(
        # Section 2.4.1, Figure 29: "Example for the calendars Property"
        {
            "calendars": {
                "calA": {
                    "kind": "calendar",
                    "uri": "webcal://calendar.example.com/calA.ics",
                },
                "project-a": {
                    "kind": "freeBusy",
                    "uri": "https://calendar.example.com/busy/project-a",
                },
            }
        },
        card(
            calendars={
                "calA": Calendar(
                    kind="calendar", uri="webcal://calendar.example.com/calA.ics"
                ),
                "project-a": Calendar(
                    kind="freeBusy", uri="https://calendar.example.com/busy/project-a"
                ),
            }
        ),
        id="29-calendars",
    ),
    pytest.param(
        # Section 2.4.2, Figure 30: "Example for the schedulingAddresses
        # Property"
        {"schedulingAddresses": {"sched1": {"uri": "mailto:janedoe@example.com"}}},
        card(
            scheduling_addresses={
                "sched1": SchedulingAddress(uri="mailto:janedoe@example.com")
            }
        ),
        id="30-schedulingAddresses",
    ),
    pytest.param(
        # Section 2.5.1.1, Figure 31: "Example of an Address in the USA"
        {
            "addresses": {
                "k23": {
                    "contexts": {"work": True},
                    "components": [
                        {"kind": "number", "value": "54321"},
                        {"kind": "separator", "value": " "},
                        {"kind": "name", "value": "Oak St"},
                        {"kind": "locality", "value": "Reston"},
                        {"kind": "region", "value": "VA"},
                        {"kind": "separator", "value": " "},
                        {"kind": "postcode", "value": "20190"},
                        {"kind": "country", "value": "USA"},
                    ],
                    "countryCode": "US",
                    "defaultSeparator": ", ",
                    "isOrdered": True,
                }
            }
        },
        card(
            addresses={
                "k23": Address(
                    contexts={"work": True},
                    components=[
                        AddressComponent(kind="number", value="54321"),
                        AddressComponent(kind="separator", value=" "),
                        AddressComponent(kind="name", value="Oak St"),
                        AddressComponent(kind="locality", value="Reston"),
                        AddressComponent(kind="region", value="VA"),
                        AddressComponent(kind="separator", value=" "),
                        AddressComponent(kind="postcode", value="20190"),
                        AddressComponent(kind="country", value="USA"),
                    ],
                    country_code="US",
                    default_separator=", ",
                    is_ordered=True,
                )
            }
        ),
        id="31-address-in-the-usa",
    ),
    pytest.param(
        # Section 2.5.1.3, Figure 32: "Example of an Address in Thailand". The
        # RFC prints the district with a space before it (erratum 9326).
        {
            "addresses": {
                "k25": {
                    "components": [
                        {"kind": "number", "value": "46"},
                        {"kind": "name", "value": "1 Sukhumvit 51 Alley"},
                        {"kind": "subdistrict", "value": "Khlong Tan Nuea"},
                        {"kind": "district", "value": "Watthana"},
                        {"kind": "locality", "value": "Bangkok"},
                        {"kind": "country", "value": "Thailand"},
                        {"kind": "postcode", "value": "10110"},
                    ],
                    "defaultSeparator": ", ",
                    "isOrdered": True,
                }
            }
        },
        card(
            addresses={
                "k25": Address(
                    components=[
                        AddressComponent(kind="number", value="46"),
                        AddressComponent(kind="name", value="1 Sukhumvit 51 Alley"),
                        AddressComponent(kind="subdistrict", value="Khlong Tan Nuea"),
                        AddressComponent(kind="district", value="Watthana"),
                        AddressComponent(kind="locality", value="Bangkok"),
                        AddressComponent(kind="country", value="Thailand"),
                        AddressComponent(kind="postcode", value="10110"),
                    ],
                    default_separator=", ",
                    is_ordered=True,
                )
            }
        ),
        id="32-address-in-thailand",
    ),
    pytest.param(
        # Section 2.5.1.3, Figure 33: "Example of an Address in Tokyo and Its
        # Localization in Japanese". The RFC prints the language as "jp", which
        # is the country; the language is "ja" (erratum 9321). A localization
        # may be given as the objects it stands for.
        {
            "addresses": {
                "k26": {
                    "components": [
                        {"kind": "block", "value": "2-7"},
                        {"kind": "separator", "value": "-"},
                        {"kind": "number", "value": "2"},
                        {"kind": "separator", "value": " "},
                        {"kind": "district", "value": "Marunouchi"},
                        {"kind": "locality", "value": "Chiyoda-ku"},
                        {"kind": "region", "value": "Tokyo"},
                        {"kind": "separator", "value": " "},
                        {"kind": "postcode", "value": "100-8994"},
                    ],
                    "defaultSeparator": ", ",
                    "full": "2-7-2 Marunouchi, Chiyoda-ku, Tokyo 100-8994",
                    "isOrdered": True,
                }
            },
            "localizations": {
                "ja": {
                    "addresses/k26": {
                        "components": [
                            {"kind": "region", "value": "東京都"},
                            {"kind": "locality", "value": "千代田区"},
                            {"kind": "district", "value": "丸ノ内"},
                            {"kind": "block", "value": "2-7"},
                            {"kind": "separator", "value": "-"},
                            {"kind": "number", "value": "2"},
                            {"kind": "postcode", "value": "〒100-8994"},
                        ],
                        "defaultSeparator": "",
                        "full": "〒100-8994東京都千代田区丸ノ内2-7-2",
                        "isOrdered": True,
                    }
                }
            },
        },
        card(
            addresses={
                "k26": Address(
                    components=[
                        AddressComponent(kind="block", value="2-7"),
                        AddressComponent(kind="separator", value="-"),
                        AddressComponent(kind="number", value="2"),
                        AddressComponent(kind="separator", value=" "),
                        AddressComponent(kind="district", value="Marunouchi"),
                        AddressComponent(kind="locality", value="Chiyoda-ku"),
                        AddressComponent(kind="region", value="Tokyo"),
                        AddressComponent(kind="separator", value=" "),
                        AddressComponent(kind="postcode", value="100-8994"),
                    ],
                    default_separator=", ",
                    full="2-7-2 Marunouchi, Chiyoda-ku, Tokyo 100-8994",
                    is_ordered=True,
                )
            },
            localizations={
                "ja": {
                    "addresses/k26": Address(
                        components=[
                            AddressComponent(kind="region", value="東京都"),
                            AddressComponent(kind="locality", value="千代田区"),
                            AddressComponent(kind="district", value="丸ノ内"),
                            AddressComponent(kind="block", value="2-7"),
                            AddressComponent(kind="separator", value="-"),
                            AddressComponent(kind="number", value="2"),
                            AddressComponent(kind="postcode", value="〒100-8994"),
                        ],
                        default_separator="",
                        full="〒100-8994東京都千代田区丸ノ内2-7-2",
                        is_ordered=True,
                    )
                }
            },
        ),
        id="33-address-in-tokyo-localized",
    ),
    pytest.param(
        # Section 2.6.1, Figure 34: "Example of cryptoKeys with External Data"
        {"cryptoKeys": {"mykey1": {"uri": "https://www.example.com/keys/jdoe.cer"}}},
        card(
            crypto_keys={
                "mykey1": CryptoKey(uri="https://www.example.com/keys/jdoe.cer")
            }
        ),
        id="34-cryptoKeys-external",
    ),
    pytest.param(
        # Section 2.6.1, Figure 35: "Example of cryptoKeys with Embedded Data"
        {"cryptoKeys": {"mykey2": {"uri": PGP_KEY}}},
        card(crypto_keys={"mykey2": CryptoKey(uri=PGP_KEY)}),
        id="35-cryptoKeys-embedded",
    ),
    pytest.param(
        # Section 2.6.2, Figure 36: "Example for the directories Property". The
        # RFC prints it without its last brace (erratum 8266).
        {
            "directories": {
                "dir1": {
                    "kind": "entry",
                    "uri": "https://dir.example.com/addrbook/jdoe/Jean%20Dupont.vcf",
                },
                "dir2": {
                    "kind": "directory",
                    "uri": "ldap://ldap.example/o=Example%20Tech,ou=Engineering",
                    "pref": 1,
                },
            }
        },
        card(
            directories={
                "dir1": Directory(
                    kind="entry",
                    uri="https://dir.example.com/addrbook/jdoe/Jean%20Dupont.vcf",
                ),
                "dir2": Directory(
                    kind="directory",
                    uri="ldap://ldap.example/o=Example%20Tech,ou=Engineering",
                    pref=1,
                ),
            }
        ),
        id="36-directories",
    ),
    pytest.param(
        # Section 2.6.3, Figure 37: "Example for the links Property"
        {
            "links": {
                "link3": {
                    "kind": "contact",
                    "uri": "mailto:contact@example.com",
                    "pref": 1,
                }
            }
        },
        card(
            links={
                "link3": Link(kind="contact", uri="mailto:contact@example.com", pref=1)
            }
        ),
        id="37-links",
    ),
    pytest.param(
        # Section 2.6.4, Figure 38: "Example for the media Property". The data
        # of the photo is cut short with "...", as printed.
        {
            "media": {
                "res45": {
                    "kind": "sound",
                    "uri": "CID:JOHNQ.part8.19960229T080000.xyzMail@example.com",
                },
                "res47": {
                    "kind": "logo",
                    "uri": "https://www.example.com/pub/logos/abccorp.jpg",
                },
                "res1": {
                    "kind": "photo",
                    "uri": "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAASABIAAD/4...",
                },
            }
        },
        card(
            media={
                "res45": Media(
                    kind="sound",
                    uri="CID:JOHNQ.part8.19960229T080000.xyzMail@example.com",
                ),
                "res47": Media(
                    kind="logo", uri="https://www.example.com/pub/logos/abccorp.jpg"
                ),
                "res1": Media(
                    kind="photo",
                    uri="data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAASABIAAD/4...",
                ),
            }
        ),
        id="38-media",
    ),
    pytest.param(
        # Section 2.7.1, Figure 39: "Example of Localizing a Top-Level
        # Property". The RFC prints it in braces, though it isn't a whole Card
        # (erratum 8264), and with the Russian forms of the name under the tag
        # for Ukrainian; these are the Ukrainian (erratum 9322).
        {
            "name": {
                "components": [
                    {"kind": "title", "value": "Mr."},
                    {"kind": "given", "value": "Ivan"},
                    {"kind": "given2", "value": "Petrovich"},
                    {"kind": "surname", "value": "Vasiliev"},
                ]
            },
            "localizations": {
                "uk-Cyrl": {
                    "name": {
                        "components": [
                            {"kind": "title", "value": "пан"},
                            {"kind": "given", "value": "Іван"},
                            {"kind": "given2", "value": "Петрович"},
                            {"kind": "surname", "value": "Васильєв"},
                        ]
                    }
                }
            },
        },
        card(
            name=Name(
                components=[
                    NameComponent(kind="title", value="Mr."),
                    NameComponent(kind="given", value="Ivan"),
                    NameComponent(kind="given2", value="Petrovich"),
                    NameComponent(kind="surname", value="Vasiliev"),
                ]
            ),
            localizations={
                "uk-Cyrl": {
                    "name": Name(
                        components=[
                            NameComponent(kind="title", value="пан"),
                            NameComponent(kind="given", value="Іван"),
                            NameComponent(kind="given2", value="Петрович"),
                            NameComponent(kind="surname", value="Васильєв"),
                        ]
                    )
                }
            },
        ),
        id="39-localizing-a-top-level-property",
    ),
    pytest.param(
        # Section 2.7.1, Figure 40: "Example of Localizing a Nested Property"
        {
            "name": {"full": "Gabriel García Márquez"},
            "titles": {"t1": {"kind": "title", "name": "novelist"}},
            "localizations": {"es": {"titles/t1/name": "escritor"}},
        },
        card(
            name=Name(full="Gabriel García Márquez"),
            titles={"t1": Title(kind="title", name="novelist")},
            localizations={"es": {"titles/t1/name": "escritor"}},
        ),
        id="40-localizing-a-nested-property",
    ),
    pytest.param(
        # Section 2.8.1, Figure 41: "Example for the anniversaries Property". A
        # Timestamp says its "@type", and a PartialDate needn't.
        {
            "anniversaries": {
                "k8": {"kind": "birth", "date": {"year": 1953, "month": 4, "day": 15}},
                "k9": {
                    "kind": "death",
                    "date": {"@type": "Timestamp", "utc": "2019-10-15T23:10:00Z"},
                    "place": {"full": "4445 Tree Street\nNew England, ND 58647\nUSA"},
                },
            }
        },
        card(
            anniversaries={
                "k8": Anniversary(
                    kind="birth", date=PartialDate(year=1953, month=4, day=15)
                ),
                "k9": Anniversary(
                    kind="death",
                    date=Timestamp(
                        utc=dt.datetime(2019, 10, 15, 23, 10, tzinfo=dt.UTC)
                    ),
                    place=Address(full="4445 Tree Street\nNew England, ND 58647\nUSA"),
                ),
            }
        ),
        id="41-anniversaries",
    ),
    pytest.param(
        # Section 2.8.2, Figure 42: "Example for the keywords Property"
        {"keywords": {"internet": True, "IETF": True}},
        card(keywords={"internet": True, "IETF": True}),
        id="42-keywords",
    ),
    pytest.param(
        # Section 2.8.3, Figure 43: "Example for the notes Property"
        {
            "notes": {
                "n1": {
                    "note": "Open office hours are 1600 to 1715 EST, Mon-Fri",
                    "created": "2022-11-23T15:01:32Z",
                    "author": {"name": "John"},
                }
            }
        },
        card(
            notes={
                "n1": Note(
                    note="Open office hours are 1600 to 1715 EST, Mon-Fri",
                    created=dt.datetime(2022, 11, 23, 15, 1, 32, tzinfo=dt.UTC),
                    author=Author(name="John"),
                )
            }
        ),
        id="43-notes",
    ),
    pytest.param(
        # Section 2.8.4, Figure 44: "Example for the personalInfo Property"
        {
            "personalInfo": {
                "pi2": {"kind": "expertise", "value": "chemistry", "level": "high"},
                "pi1": {"kind": "hobby", "value": "reading", "level": "high"},
                "pi6": {"kind": "interest", "value": "r&b music", "level": "medium"},
            }
        },
        card(
            personal_info={
                "pi2": PersonalInfo(kind="expertise", value="chemistry", level="high"),
                "pi1": PersonalInfo(kind="hobby", value="reading", level="high"),
                "pi6": PersonalInfo(kind="interest", value="r&b music", level="medium"),
            }
        ),
        id="44-personalInfo",
    ),
]


def undeclared(value: object) -> list[str]:
    """
    Return the properties, anywhere in what was read, that no class declares.

    The models keep a property they don't know, so an example can be read and
    sent back whole by classes that have its names wrong. This finds that.
    """
    if isinstance(value, JSContactObject):
        declared = {reference.attr_name for reference in type(value).__refs__}
        held = cast("dict[str, object]", vars(value))
        return [name for name in held if name not in declared] + undeclared(
            list(held.values())
        )
    if isinstance(value, dict):
        return undeclared(list(cast("dict[str, object]", value).values()))
    if isinstance(value, list):
        return [
            name for item in cast("list[object]", value) for name in undeclared(item)
        ]
    return []


@pytest.mark.parametrize(("printed", "made"), FIGURES)
def test_a_card_sends_the_properties_as_printed(
    printed: JSON, made: ContactCard
) -> None:
    # With what any ContactCard made here has: that it is a Card, of JSContact
    # 1.0, in an address book
    assert made.to_dict() == {
        "@type": "Card",
        "version": "1.0",
        "addressBookIds": {"b1": True},
        **printed,
    }


@pytest.mark.parametrize(("printed", "made"), FIGURES)
def test_a_card_reads_the_properties_as_printed(
    printed: JSON, made: ContactCard
) -> None:
    card = TypeAdapter(ContactCard).validate_python(printed)
    # Each into the class that declares it, and back as it came
    assert undeclared(card) == []
    assert card.to_dict() == printed
    # Which is the card made here, but for what the figure leaves out
    assert {**made.to_dict(), **card.to_dict()} == made.to_dict()


def test_every_json_figure_of_rfc_9553_is_here() -> None:
    # Figures 2 and 5 are ABNF, and Figure 3 is below
    numbers = [int(cast("str", figure.id).split("-")[0]) for figure in FIGURES]
    assert numbers == [1, 4, *range(6, 45)]


def test_vendor_specific_properties() -> None:
    # RFC 9553, section 1.8.1, Figure 3: "Examples of Vendor-Specific
    # Properties", which no class declares. A patch sets them by name.
    printed = {"example.com:foo": "bar", "example.com:foo2": {"bar": "baz"}}
    chain = ContactCard.set(
        update={
            "3": {
                "example.com:foo": "bar",
                "example.com:foo2": {"bar": "baz"},
            }
        }
    )
    ((_, args, _),) = sent(chain, ACCOUNT)
    assert args == {"accountId": "a0x9", "update": {"3": printed}}

    # A card that has them keeps them, "even if they do not understand their
    # semantics", and sends them back
    card = TypeAdapter(ContactCard).validate_python(printed)
    assert undeclared(card) == ["example.com:foo", "example.com:foo2"]
    assert card.to_dict() == printed
