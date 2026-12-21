# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from typing import ClassVar

from jmapy.capability.base import CapabilityType
from jmapy.orm import DataType
from jmapy.session import JMAPSession
from pydantic import BaseModel
from pydantic.alias_generators import to_camel

from .address_book import AddressBook, AddressBookRights
from .contact_card import ContactCard

__all__ = (
    "AddressBook",
    "AddressBookRights",
    "ContactCard",
    "ContactsAccountSettings",
    "ContactsCapability",
    "ContactsSessionSettings",
)


class ContactsSessionSettings(BaseModel):
    """Its object in the session's capabilities, which is empty (RFC 9610, 1.4.1)."""


class ContactsAccountSettings(BaseModel):
    """
    What the user may do with contacts in an account (RFC 9610, section 1.4.1).

    Its object in the account's accountCapabilities.
    """

    max_address_books_per_card: int | None
    """
    How many address books a card may be in, at least 1. None means as many
    as the account has.
    """
    may_create_address_book: bool
    """Whether the user may create an address book in the account."""

    model_config = {"alias_generator": to_camel}  # pyright: ignore[reportUnannotatedClassAttribute]


class ContactsCapability[S: JMAPSession](
    CapabilityType[
        S,
        ContactsSessionSettings,
        ContactsAccountSettings,
    ]
):
    """
    The JMAP Contacts capability (RFC 9610).

    Its URN is ``urn:ietf:params:jmap:contacts``.

    A session started with it can use `.AddressBook` and `.ContactCard`. The
    objects a card is made of, JSContact's (RFC 9553), are in
    `jmapy.capability.contacts.jscontact`. Its ``account_settings(account_id)``
    say how many address books a card may be in and whether the user may
    create one, in that account.
    """

    URN: ClassVar[str] = "urn:ietf:params:jmap:contacts"
    SessionInformation: ClassVar[type[BaseModel]] = ContactsSessionSettings
    AccountInformation: ClassVar[type[BaseModel]] = ContactsAccountSettings
    # Each type the session sends a request about names this capability in it.
    DATA_TYPES: Sequence[type[DataType]] = (AddressBook, ContactCard)

    def __init__(self, session: S) -> None:  # pyright: ignore[reportMissingSuperCall]
        self.session: S = session

    @asynccontextmanager
    async def lifespan(self) -> AsyncGenerator[None]:
        yield
