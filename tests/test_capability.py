# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

import pytest
from jmapy.session import JMAPSession
from pydantic import ValidationError

from jmapy.capability.contacts import (
    AddressBook,
    ContactCard,
    ContactsAccountSettings,
    ContactsCapability,
    jscontact,
)
from jmapy.capability.contacts import __all__ as exported
from tests.fakes import ACCOUNT, SHARED, URN, FakeContactsServer, run


def test_the_capability() -> None:
    assert ContactsCapability.URN == "urn:ietf:params:jmap:contacts"
    # The types with methods: the objects of a card have none
    assert set(ContactsCapability.DATA_TYPES) == {AddressBook, ContactCard}
    assert set(exported) == {
        "AddressBook",
        "AddressBookRights",
        "ContactCard",
        "ContactsAccountSettings",
        "ContactsCapability",
        "ContactsSessionSettings",
    }


def test_jscontact_exports_every_object_of_rfc_9553() -> None:
    # The object types of RFC 9553, by the section that defines each
    objects = {
        # 1.4.4
        "Resource",
        # 2.1.8
        "Relation",
        # 2.2
        "Name",
        "NameComponent",
        "Nickname",
        "Organization",
        "OrgUnit",
        "SpeakToAs",
        "Pronouns",
        "Title",
        # 2.3
        "EmailAddress",
        "OnlineService",
        "Phone",
        "LanguagePref",
        # 2.4
        "Calendar",
        "SchedulingAddress",
        # 2.5
        "Address",
        "AddressComponent",
        # 2.6
        "CryptoKey",
        "Directory",
        "Link",
        "Media",
        # 2.8
        "Anniversary",
        "PartialDate",
        "Timestamp",
        "Note",
        "Author",
        "PersonalInfo",
    }
    # The values its enumerations name, each a class of constants
    values = {
        "Context",
        "PhoneticSystem",
        "CardKind",
        "RelationType",
        "NameComponentKind",
        "GrammaticalGender",
        "TitleKind",
        "PhoneFeature",
        "CalendarKind",
        "AddressComponentKind",
        "DirectoryKind",
        "LinkKind",
        "MediaKind",
        "AnniversaryKind",
        "PersonalInfoKind",
        "PersonalInfoLevel",
    }
    others = {"JSContactObject", "AnniversaryDate"}
    assert set(jscontact.__all__) == objects | values | others
    for name in objects:
        assert issubclass(getattr(jscontact, name), jscontact.JSContactObject)


def test_the_session_runs_the_capability(
    server: FakeContactsServer,
) -> None:
    async def scenario(session: JMAPSession) -> None:
        capability = session.capabilities[URN]
        assert isinstance(capability, ContactsCapability)
        assert capability.session is session
        # Its object in the session is empty (RFC 9610, section 1.4.1)
        assert capability.settings.model_dump() == {}
        assert capability.account_settings(ACCOUNT).model_dump() == {
            "max_address_books_per_card": 10,
            "may_create_address_book": True,
        }
        # The address books of another's account are theirs to create
        assert not capability.account_settings(SHARED).may_create_address_book

    run(server, scenario)


def test_an_account_may_have_no_limit_of_address_books() -> None:
    # Null means as many as the account has (RFC 9610, section 1.4.1), which is
    # what Stalwart 0.16 sends. Its 1.3 adds a capability the RFC doesn't have.
    settings = ContactsAccountSettings.model_validate(
        {"maxAddressBooksPerCard": None, "mayCreateAddressBook": True}
    )
    assert settings.max_address_books_per_card is None
    assert settings.may_create_address_book


def test_an_account_says_both_settings() -> None:
    # The object "MUST contain" both (RFC 9610, section 1.4.1)
    with pytest.raises(ValidationError):
        _ = ContactsAccountSettings.model_validate({"mayCreateAddressBook": True})
    with pytest.raises(ValidationError):
        _ = ContactsAccountSettings.model_validate({"maxAddressBooksPerCard": 3})
