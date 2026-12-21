# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from typing import Any

import pytest
from jmapy.orm import ChangesResponse, GetResponse, SetResponse
from jmapy.orm.base import DEFAULT
from pydantic import TypeAdapter, ValidationError

from jmapy.capability.contacts.address_book import AddressBook, AddressBookRights

READ_ONLY = AddressBookRights(
    may_read=True, may_write=False, may_share=False, may_delete=False
)

# What each method sends.


def test_get_asks_for_every_address_book() -> None:
    # "The ids argument may be null to fetch all at once" (RFC 9610, section 2.1)
    (call,) = AddressBook.get().calls
    assert call.method_name == "AddressBook/get"
    assert call.resp_cls is GetResponse[AddressBook]
    assert call.args == {"accountId": DEFAULT, "ids": None}


def test_get_by_id_and_property() -> None:
    (call,) = AddressBook.get(
        ids=["b1"],
        properties=[AddressBook.name, AddressBook.my_rights],
        account_id="a0x9",
    ).calls
    assert call.args == {
        "accountId": "a0x9",
        "ids": ["b1"],
        "properties": ["name", "myRights"],
    }


def test_every_property_has_its_name_in_the_rfc() -> None:
    # The property names of RFC 9610, section 2, in its order
    properties = [
        AddressBook.id,
        AddressBook.name,
        AddressBook.description,
        AddressBook.sort_order,
        AddressBook.is_default,
        AddressBook.is_subscribed,
        AddressBook.share_with,
        AddressBook.my_rights,
    ]
    (call,) = AddressBook.get(properties=properties).calls
    assert call.args["properties"] == [
        "id",
        "name",
        "description",
        "sortOrder",
        "isDefault",
        "isSubscribed",
        "shareWith",
        "myRights",
    ]
    rights = [
        AddressBookRights.may_read,
        AddressBookRights.may_write,
        AddressBookRights.may_share,
        AddressBookRights.may_delete,
    ]
    assert [right.attr_name for right in rights] == [
        "mayRead",
        "mayWrite",
        "mayShare",
        "mayDelete",
    ]


def test_changes() -> None:
    (call,) = AddressBook.changes("~4144", max_changes=50).calls
    assert call.method_name == "AddressBook/changes"
    assert call.resp_cls is ChangesResponse
    assert call.args == {
        "accountId": DEFAULT,
        "sinceState": "~4144",
        "maxChanges": 50,
    }


def test_a_create_sends_only_what_it_was_given() -> None:
    # The rest is the server's to default (RFC 8620, section 5.3)
    (call,) = AddressBook.set(create={"k1": AddressBook(name="Work")}).calls
    assert call.method_name == "AddressBook/set"
    assert call.resp_cls is SetResponse[AddressBook]
    assert call.args == {"accountId": DEFAULT, "create": {"k1": {"name": "Work"}}}


def test_a_create_with_every_property_a_client_may_set() -> None:
    book = AddressBook(
        name="Work",
        description="Colleagues and customers",
        sort_order=2,
        is_subscribed=True,
        share_with={"p3": READ_ONLY},
    )
    (call,) = AddressBook.set(create={"k1": book}).calls
    assert call.args["create"] == {
        "k1": {
            "name": "Work",
            "description": "Colleagues and customers",
            "sortOrder": 2,
            "isSubscribed": True,
            "shareWith": {
                "p3": {
                    "mayRead": True,
                    "mayWrite": False,
                    "mayShare": False,
                    "mayDelete": False,
                }
            },
        }
    }


def test_an_update_is_a_patch() -> None:
    (call,) = AddressBook.set(
        if_in_state="~4144",
        update={
            "b1": {
                AddressBook.name: "Friends",
                AddressBook.description: None,
                # One principal's rights, and one right of another's
                AddressBook.share_with["p3"]: READ_ONLY,
                AddressBook.share_with["p4"]["mayWrite"]: True,
            },
            "b2": {AddressBook.share_with: None, "isSubscribed": False},
        },
        destroy=["b3"],
        account_id="a0x9",
    ).calls
    assert call.args == {
        "accountId": "a0x9",
        "ifInState": "~4144",
        "update": {
            "b1": {
                "name": "Friends",
                "description": None,
                "shareWith/p3": {
                    "mayRead": True,
                    "mayWrite": False,
                    "mayShare": False,
                    "mayDelete": False,
                },
                "shareWith/p4/mayWrite": True,
            },
            "b2": {"shareWith": None, "isSubscribed": False},
        },
        "destroy": ["b3"],
    }


def test_set_takes_the_two_arguments_the_rfc_adds() -> None:
    # RFC 9610, section 2.3
    (call,) = AddressBook.set(
        destroy=["b3"],
        on_destroy_remove_contents=True,
        on_success_set_is_default="b1",
    ).calls
    assert call.args == {
        "accountId": DEFAULT,
        "destroy": ["b3"],
        "onDestroyRemoveContents": True,
        "onSuccessSetIsDefault": "b1",
    }


def test_the_default_can_be_an_address_book_the_call_creates() -> None:
    # By "#" and its creation id (RFC 9610, section 2.3)
    (call,) = AddressBook.set(
        create={"k1": AddressBook(name="Work")},
        on_destroy_remove_contents=False,
        on_success_set_is_default="#k1",
    ).calls
    assert call.args == {
        "accountId": DEFAULT,
        "create": {"k1": {"name": "Work"}},
        "onDestroyRemoveContents": False,
        "onSuccessSetIsDefault": "#k1",
    }


def test_the_default_can_be_the_result_of_an_earlier_call() -> None:
    chain = AddressBook.get(properties=[AddressBook.id]).then(
        lambda got: AddressBook.set(on_success_set_is_default=got.list[0].id)
    )
    first, second = chain.calls
    assert second.args == {
        "accountId": DEFAULT,
        "#onSuccessSetIsDefault": {
            "resultOf": first.call_id,
            "name": "AddressBook/get",
            "path": "/list/0/id",
        },
    }


# What the models read.

# As Stalwart 1.3 answered an AddressBook/get, with the ids replaced: the
# account's own address book, and one that was shared with a principal. It has
# a right the RFC doesn't, maySetMetadata.
STALWART: dict[str, Any] = {
    "accountId": "b",
    "state": "sn9",
    "list": [
        {
            "id": "b",
            "name": "Stalwart Address Book (alice@example.org)",
            "description": None,
            "sortOrder": 0,
            "isDefault": True,
            "isSubscribed": True,
            "shareWith": None,
            "myRights": {
                "mayRead": True,
                "mayWrite": True,
                "mayShare": True,
                "mayDelete": True,
                "maySetMetadata": True,
            },
        },
        {
            "id": "c",
            "name": "Team",
            "description": "Everyone on the team",
            "sortOrder": 3,
            "isDefault": False,
            "isSubscribed": False,
            "shareWith": {
                "d": {
                    "mayRead": True,
                    "mayWrite": True,
                    "mayShare": False,
                    "mayDelete": False,
                    "maySetMetadata": False,
                }
            },
            "myRights": {
                "mayRead": True,
                "mayWrite": True,
                "mayShare": True,
                "mayDelete": True,
                "maySetMetadata": True,
            },
        },
    ],
    "notFound": [],
}


def test_an_address_book_as_stalwart_sends_it() -> None:
    answer = TypeAdapter(GetResponse[AddressBook]).validate_python(STALWART)
    own, team = answer.list
    assert own.id == "b"
    assert own.name == "Stalwart Address Book (alice@example.org)"
    assert own.description is None
    assert own.sort_order == 0
    assert own.is_default
    assert own.is_subscribed
    assert own.share_with is None
    assert own.my_rights.may_read
    assert own.my_rights.may_write
    assert own.my_rights.may_share
    assert own.my_rights.may_delete
    # What the class doesn't declare is kept, by the name the server gives it
    assert own.my_rights.to_dict()["maySetMetadata"] is True

    assert team.description == "Everyone on the team"
    assert team.sort_order == 3
    assert not team.is_default
    assert not team.is_subscribed
    assert team.share_with is not None
    assert list(team.share_with) == ["d"]
    rights = team.share_with["d"]
    assert (rights.may_read, rights.may_write) == (True, True)
    assert (rights.may_share, rights.may_delete) == (False, False)


def test_an_address_book_shared_with_nobody_may_have_an_empty_map() -> None:
    # Stalwart 0.16 sends {} where the RFC has null (section 2)
    book = TypeAdapter(AddressBook).validate_python(
        {**STALWART["list"][0], "shareWith": {}}
    )
    assert book.share_with == {}


def test_an_address_book_of_only_some_properties() -> None:
    book = TypeAdapter(AddressBook).validate_python({"id": "b", "name": "Personal"})
    assert book.name == "Personal"
    # Not asked for, so not there to read
    with pytest.raises(TypeError):
        _ = book.my_rights
    assert book.value_of(AddressBook.is_default) is None


def test_rights_must_be_booleans() -> None:
    with pytest.raises(ValidationError):
        _ = TypeAdapter(AddressBookRights).validate_python({"mayRead": "sometimes"})


def test_a_set_response_says_which_address_books_changed_default() -> None:
    # The response of RFC 9610, section 2.3: each address book whose isDefault
    # the server set is in `created` or `updated`, as Stalwart 1.3 answers
    answer = TypeAdapter(SetResponse[AddressBook]).validate_python(
        {
            "accountId": "b",
            "oldState": "sn9",
            "newState": "sn12",
            "created": {
                "k1": {
                    "id": "e",
                    "description": None,
                    "sortOrder": 0,
                    "isSubscribed": False,
                    "shareWith": None,
                    "myRights": {
                        "mayRead": True,
                        "mayWrite": True,
                        "mayShare": True,
                        "mayDelete": True,
                    },
                    "isDefault": True,
                }
            },
            "updated": {"b": {"isDefault": False}, "c": None},
            "notDestroyed": {
                "d": {
                    "type": "addressBookHasContents",
                    "description": "Address book is not empty.",
                }
            },
        }
    )
    assert answer.created is not None
    created = answer.created["k1"]
    assert created.id == "e"
    assert created.is_default
    assert not created.is_subscribed
    assert answer.updated is not None
    previous = answer.updated["b"]
    assert previous is not None
    assert not previous.is_default
    assert answer.updated["c"] is None
    # The SetError RFC 9610 adds (section 2.3)
    assert answer.not_destroyed is not None
    assert answer.not_destroyed["d"].type == "addressBookHasContents"
    assert answer.not_destroyed["d"].description == "Address book is not empty."


def test_a_changes_response_as_stalwart_sends_it() -> None:
    # Stalwart 1.3 adds updatedProperties, which the RFC's /changes doesn't have
    answer = TypeAdapter(ChangesResponse).validate_python(
        {
            "accountId": "b",
            "oldState": "sn9",
            "newState": "sn12",
            "hasMoreChanges": False,
            "created": ["e"],
            "updated": ["b"],
            "destroyed": [],
            "updatedProperties": None,
        }
    )
    assert (answer.created, answer.updated, answer.destroyed) == (["e"], ["b"], [])
    assert answer.new_state == "sn12"
