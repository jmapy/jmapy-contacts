# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from collections.abc import Iterable, Mapping
from typing import Any, Self, override

from jmapy.models import ID
from jmapy.orm import (
    DataType,
    DictReference,
    ListReference,
    NullDictReference,
    NullReference,
    Reference,
    SetResponse,
    SettableData,
)
from jmapy.orm.base import (
    DEFAULT,
    DEFAULT_ACCOUNT,
    MethodCall,
    MethodChain,
    bind_arg,
)
from jmapy.orm.set import Patch, resolve_update
from jmapy.repository import CachableDataType


class AddressBookRights(DataType):
    """
    What a user may do with an address book (RFC 9610, section 2).

    The user's own are an address book's `my_rights`, and those of each principal
    it is shared with are in its `share_with`.
    """

    may_read: Reference[Self, bool] = Reference(bool)
    """Fetch the cards in the address book."""
    may_write: Reference[Self, bool] = Reference(bool)
    """Create, change and destroy its cards, and move cards in and out of it."""
    may_share: Reference[Self, bool] = Reference(bool)
    """Change its `share_with`."""
    may_delete: Reference[Self, bool] = Reference(bool)
    """Destroy the address book itself."""


class AddressBook(  # pyright: ignore[reportUnsafeMultipleInheritance]
    CachableDataType, SettableData, DataType
):
    """
    A named collection of contact cards (RFC 9610, section 2).

    A new one needs only a `name`. The server sets `is_default`, which at most one
    of an account's has, and `my_rights`. ``await session.add_repo(AddressBook)``
    keeps a copy of them all.

    `share_with` shares it with other principals (RFC 9670), by their ids. Once
    it is shared, a patch of ``AddressBook.share_with[principal_id]`` adds or
    changes one, and None removes one. The server refuses, with ``forbidden``,
    a change to it by a user without `may_share`, and a right given that
    neither the principal nor the user has.
    `is_subscribed` is the user's own, whoever the address book belongs to.
    """

    # The defaults are RFC 9610's (section 2), for the constructor: what isn't
    # given isn't sent, and the server applies its own.
    id: Reference[Self, ID] = Reference(ID, init=False)  # pyright: ignore[reportIncompatibleVariableOverride]
    name: Reference[Self, str] = Reference(str)
    """Not empty, and at most 255 octets of UTF-8."""
    description: NullReference[Self, str] = NullReference(str, default=None)
    sort_order: Reference[Self, int] = Reference(int, default=0)
    """Where to show it among the others: lower first, and by name where equal."""
    is_default: Reference[Self, bool] = Reference(bool, init=False)
    """
    Whether it is the address book to use when nothing says which. Change it
    with the ``on_success_set_is_default`` of `set`.
    """
    # No default in the RFC: a server "SHOULD" make a user's new address book
    # subscribed. Stalwart 0.16 and 1.3 make it unsubscribed unless told.
    is_subscribed: Reference[Self, bool] = Reference(bool, default=True)
    """Whether the user wants to see it. Give it when creating, to be sure."""
    # Null if it is shared with nobody, or the server has no sharing (RFC 9670).
    # Stalwart 0.16 sends {} instead.
    share_with: NullDictReference[Self, ID, AddressBookRights] = NullDictReference(
        ID, AddressBookRights, default=None
    )
    """The rights of each principal it is shared with, by the principal's id."""
    my_rights: Reference[Self, AddressBookRights] = Reference(
        AddressBookRights, init=False
    )

    @override
    @classmethod
    def set(  # pyright: ignore[reportIncompatibleMethodOverride]
        cls,
        if_in_state: str | Reference[Any, str] | None = None,
        create: Mapping[ID, Self] | DictReference[Any, ID, Self] | None = None,
        update: Mapping[ID, Patch[Self]] | None = None,
        destroy: Iterable[ID] | ListReference[Any, ID] | None = None,
        account_id: ID | Reference[Any, ID] | DEFAULT_ACCOUNT = DEFAULT,
        on_destroy_remove_contents: bool | Reference[Any, bool] | None = None,
        on_success_set_is_default: ID | Reference[Any, ID] | None = None,
    ) -> MethodChain[SetResponse[Self]]:
        """
        Create, update and destroy address books (``AddressBook/set``, section 2.3).

        Destroying one that has cards is refused with ``addressBookHasContents``,
        unless `on_destroy_remove_contents`: then its cards are taken out of it,
        and those in no other address book are destroyed.

        `on_success_set_is_default` is the id of the address book to make the
        default, if everything else in the call succeeds: for one the call
        creates, ``"#"`` and its creation id. The response's `updated`, or
        `created`, then has the `is_default` of each one that changed. A server
        that doesn't allow the change ignores it, without an error.
        """
        resolved_updates = None if update is None else resolve_update(update)

        return MethodChain(
            [
                MethodCall(
                    "AddressBook/set",
                    {
                        **bind_arg("accountId", account_id),
                        **bind_arg("ifInState", if_in_state),
                        **bind_arg("create", create),
                        **bind_arg("update", resolved_updates),
                        **bind_arg("destroy", destroy),
                        **bind_arg(
                            "onDestroyRemoveContents", on_destroy_remove_contents
                        ),
                        **bind_arg("onSuccessSetIsDefault", on_success_set_is_default),
                    },
                    cls.__new_call_id__(),
                    SetResponse[cls],
                    None,
                )
            ]
        )
