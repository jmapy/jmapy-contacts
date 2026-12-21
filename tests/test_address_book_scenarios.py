# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

"""
Address book scenarios, run through jmapy against the fake server.

Each starts a session the way an application does, so the requests this
library builds go over HTTP and their answers come back through its models.
"""

from typing import TYPE_CHECKING, cast

import pytest
from jmapy.errors import JMAPYMethodError
from jmapy.session import JMAPSession

from jmapy.capability.contacts import AddressBook, AddressBookRights
from tests.fakes import (
    ACCOUNT,
    COLLEAGUE,
    CORE_URN,
    DEFAULT_BOOK_NAME,
    OWNER,
    SHARED,
    URN,
    USER,
    FakeContactsServer,
    eventually,
    pushing,
    run,
)

if TYPE_CHECKING:
    from jmapy.orm.base import AnyChain

READ_ONLY = AddressBookRights(
    may_read=True, may_write=False, may_share=False, may_delete=False
)


def shared_with(
    server: FakeContactsServer, book: str, account: str = ACCOUNT
) -> dict[str, dict[str, bool]]:
    """Whom the server has an address book shared with, whoever may see it."""
    return cast(
        "dict[str, dict[str, bool]]", server.address_books(account)[book]["shareWith"]
    )


def test_list_the_address_books(server: FakeContactsServer) -> None:
    # What a contacts app does first: the account starts with a default one
    work = server.add_address_book("Work", sortOrder=1, description="Colleagues")

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(AddressBook.get())
        own, added = response.expect_first().list
        assert (own.id, own.name) == (server.default_book, DEFAULT_BOOK_NAME)
        assert own.is_default
        assert own.is_subscribed
        assert own.description is None
        assert own.share_with is None
        # The user's own, so with every right
        assert own.my_rights.may_read
        assert own.my_rights.may_write
        assert own.my_rights.may_share
        assert own.my_rights.may_delete
        assert (added.id, added.name, added.sort_order) == (work, "Work", 1)
        assert added.description == "Colleagues"
        assert not added.is_default
        # A request names core and this capability, and no other
        (request,) = server.api_requests
        assert set(cast("list[str]", request["using"])) == {CORE_URN, URN}

    run(server, scenario)


def test_create_an_address_book(server: FakeContactsServer) -> None:
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(
                create={"work": AddressBook(name="Work", is_subscribed=True)}
            ).then(AddressBook.get())
        )
        made, got = response.expect_all()
        assert made.created is not None
        created = made.created["work"]
        # The server says what it set: the id, and what the create left out
        assert created.description is None
        assert created.sort_order == 0
        assert not created.is_default
        assert created.share_with is None
        assert created.my_rights.may_delete
        assert server.address_books()[created.id] == {
            "id": created.id,
            "name": "Work",
            "description": None,
            "sortOrder": 0,
            "isDefault": False,
            "isSubscribed": True,
            "shareWith": None,
        }
        assert [book.name for book in got.list] == [DEFAULT_BOOK_NAME, "Work"]

    run(server, scenario)


def test_a_new_address_book_is_not_subscribed_to_unless_told(
    server: FakeContactsServer,
) -> None:
    # As on Stalwart. RFC 9610 has it default to true for the user's own
    # (section 2), so a program that wants it shown says so.
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(create={"k": AddressBook(name="Archive")})
        )
        created = response.expect_first().created
        assert created is not None
        assert not created["k"].is_subscribed

    run(server, scenario)


def test_change_an_address_book(server: FakeContactsServer) -> None:
    work = server.add_address_book("Work")

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(
                update={
                    work: {
                        AddressBook.name: "Office",
                        AddressBook.description: "Everyone at the office",
                        AddressBook.sort_order: 5,
                        AddressBook.is_subscribed: False,
                    }
                }
            )
        )
        changed = response.expect_first()
        # Nothing changed but what the patch asked for
        assert changed.updated == {work: None}
        book = server.address_books()[work]
        assert (book["name"], book["sortOrder"]) == ("Office", 5)
        assert book["description"] == "Everyone at the office"
        assert not book["isSubscribed"]

    run(server, scenario)


def test_make_another_address_book_the_default(server: FakeContactsServer) -> None:
    # RFC 9610, section 4.2: the call does nothing else
    work = server.add_address_book("Work")

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(on_success_set_is_default=work).then(AddressBook.get())
        )
        changed, got = response.expect_all()
        # Both that changed are reported, with what each now is
        assert changed.updated is not None
        new, old = changed.updated[work], changed.updated[server.default_book]
        assert new is not None
        assert new.is_default
        assert old is not None
        assert not old.is_default
        assert changed.old_state != changed.new_state
        assert {book.id: book.is_default for book in got.list} == {
            server.default_book: False,
            work: True,
        }

    run(server, scenario)


def test_create_an_address_book_as_the_default(server: FakeContactsServer) -> None:
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(
                create={"new": AddressBook(name="Everyone")},
                on_success_set_is_default="#new",
            )
        )
        changed = response.expect_first()
        # The one created says so in `created`, the other in `updated`
        assert changed.created is not None
        assert changed.created["new"].is_default
        assert changed.updated is not None
        previous = changed.updated[server.default_book]
        assert previous is not None
        assert not previous.is_default
        assert server.address_books()[changed.created["new"].id]["isDefault"]
        assert not server.address_books()[server.default_book]["isDefault"]

    run(server, scenario)


def test_a_default_that_cannot_be_set_is_ignored(server: FakeContactsServer) -> None:
    # "No error is returned to the client in this case" (RFC 9610, section 2.3)
    theirs = server.share("Team")

    async def scenario(session: JMAPSession) -> None:
        # An id that isn't found
        response = await session.execute(
            AddressBook.set(on_success_set_is_default="nosuch")
        )
        unknown = response.expect_first()
        assert unknown.updated is None
        assert unknown.old_state == unknown.new_state
        # The one that is the default already
        response = await session.execute(
            AddressBook.set(on_success_set_is_default=server.default_book)
        )
        assert response.expect_first().updated is None
        # One the server doesn't let the user choose: another account's
        response = await session.execute(
            AddressBook.set(on_success_set_is_default=theirs, account_id=SHARED)
        )
        assert response.expect_first().updated is None
        assert server.address_books()[server.default_book]["isDefault"]
        assert not server.address_books(SHARED)[theirs]["isDefault"]

    run(server, scenario)


def test_the_default_is_not_set_if_anything_failed(server: FakeContactsServer) -> None:
    # Only if "all creates, updates, and destroys (if any) succeed without error"
    work = server.add_address_book("Work")

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(destroy=["nosuch"], on_success_set_is_default=work)
        )
        answer = response.expect_first()
        assert answer.not_destroyed is not None
        assert answer.not_destroyed["nosuch"].type == "notFound"
        assert answer.updated is None
        assert not server.address_books()[work]["isDefault"]

    run(server, scenario)


def test_an_address_book_with_cards_is_not_destroyed(
    server: FakeContactsServer,
) -> None:
    # The SetError RFC 9610 adds (section 2.3)
    work = server.add_address_book("Work")
    card = server.add_card(work)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(AddressBook.set(destroy=[work]))
        answer = response.expect_first()
        assert answer.destroyed is None
        assert answer.not_destroyed is not None
        assert answer.not_destroyed[work].type == "addressBookHasContents"
        assert work in server.address_books()
        assert card in server.cards()
        # The same with the argument said to be false, its default
        response = await session.execute(
            AddressBook.set(destroy=[work], on_destroy_remove_contents=False)
        )
        refused = response.expect_first().not_destroyed
        assert refused is not None
        assert refused[work].type == "addressBookHasContents"

    run(server, scenario)


def test_destroy_an_address_book_and_what_is_in_it(server: FakeContactsServer) -> None:
    # A card in it alone is destroyed, and one in another too stays there
    work = server.add_address_book("Work")
    only_here = server.add_card(work)
    in_both = server.add_card(
        work, {"addressBookIds": {work: True, server.default_book: True}}
    )

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(destroy=[work], on_destroy_remove_contents=True)
        )
        assert response.expect_first().destroyed == [work]
        assert work not in server.address_books()
        assert only_here not in server.cards()
        assert server.cards()[in_both]["addressBookIds"] == {server.default_book: True}

    run(server, scenario)


def test_destroy_an_empty_address_book(server: FakeContactsServer) -> None:
    work = server.add_address_book("Work")

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(AddressBook.set(destroy=[work]))
        assert response.expect_first().destroyed == [work]
        assert list(server.address_books()) == [server.default_book]

    run(server, scenario)


def test_share_an_address_book(server: FakeContactsServer) -> None:
    # With a principal, by its id (RFC 9610, section 2)
    work = server.add_address_book("Work")

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(
                update={work: {AddressBook.share_with: {COLLEAGUE: READ_ONLY}}}
            )
        )
        assert response.expect_first().updated == {work: None}
        assert server.address_books()[work]["shareWith"] == {
            COLLEAGUE: {
                "mayRead": True,
                "mayWrite": False,
                "mayShare": False,
                "mayDelete": False,
            }
        }
        # One right of one principal, and another principal, without sending
        # the rest again
        response = await session.execute(
            AddressBook.set(
                update={
                    work: {
                        AddressBook.share_with[COLLEAGUE]["mayWrite"]: True,
                        AddressBook.share_with[OWNER]: READ_ONLY,
                    }
                }
            ).then(AddressBook.get(ids=[work]))
        )
        _, got = response.expect_all()
        (book,) = got.list
        assert book.share_with is not None
        assert book.share_with[COLLEAGUE].may_write
        assert not book.share_with[COLLEAGUE].may_share
        assert not book.share_with[OWNER].may_write
        # And with nobody again: one principal less, then none
        response = await session.execute(
            AddressBook.set(update={work: {AddressBook.share_with[OWNER]: None}})
        )
        assert list(shared_with(server, work)) == [COLLEAGUE]
        response = await session.execute(
            AddressBook.set(update={work: {AddressBook.share_with: None}})
        )
        assert server.address_books()[work]["shareWith"] is None

    run(server, scenario)


def test_create_an_address_book_shared_from_the_start(
    server: FakeContactsServer,
) -> None:
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(
                create={
                    "k": AddressBook(name="Team", share_with={COLLEAGUE: READ_ONLY})
                }
            )
        )
        created = response.expect_first().created
        assert created is not None
        assert list(shared_with(server, created["k"].id)) == [COLLEAGUE]

    run(server, scenario)


@pytest.mark.parametrize(
    "shared_with",
    [
        # The principal it belongs to "MUST NOT be in this set" (section 2)
        {USER: READ_ONLY},
        # A principal the server doesn't know
        {"nobody": READ_ONLY},
    ],
)
def test_an_address_book_is_not_shared_with_its_owner_or_a_stranger(
    server: FakeContactsServer, shared_with: dict[str, AddressBookRights]
) -> None:
    work = server.add_address_book("Work")

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(update={work: {AddressBook.share_with: shared_with}})
        )
        refused = response.expect_first().not_updated
        assert refused is not None
        assert refused[work].type == "invalidProperties"
        assert refused[work].properties == ["shareWith"]
        assert server.address_books()[work]["shareWith"] is None

    run(server, scenario)


def test_an_address_book_shared_with_the_user(server: FakeContactsServer) -> None:
    # It is in its owner's account, with the rights the user was given
    team = server.share("Team", may_write=True)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(AddressBook.get(account_id=SHARED))
        (book,) = response.expect_first().list
        assert (book.id, book.name) == (team, "Team")
        assert book.my_rights.may_read
        assert book.my_rights.may_write
        assert not book.my_rights.may_share
        assert not book.my_rights.may_delete
        # Who else it is shared with is for those who may change that
        assert book.share_with is None
        # Not subscribed to until the user says so, which is theirs to say
        assert not book.is_subscribed
        response = await session.execute(
            AddressBook.set(
                update={team: {AddressBook.is_subscribed: True}}, account_id=SHARED
            )
        )
        assert response.expect_first().updated == {team: None}
        assert server.address_books(SHARED)[team]["isSubscribed"]

    run(server, scenario)


def test_what_a_user_may_not_do_with_a_shared_address_book(
    server: FakeContactsServer,
) -> None:
    # Each is refused with "forbidden" (RFC 9610, section 2.3)
    team = server.share("Team", may_subscribe=False)

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(
                # Create one in an account whose mayCreateAddressBook is false
                create={"k": AddressBook(name="Mine")},
                # Change who it is shared with, without mayShare
                update={team: {AddressBook.share_with[COLLEAGUE]: READ_ONLY}},
                # Destroy it, without mayDelete
                destroy=[team],
                account_id=SHARED,
            )
        )
        answer = response.expect_first()
        assert answer.not_created is not None
        assert answer.not_created["k"].type == "forbidden"
        assert answer.not_updated is not None
        assert answer.not_updated[team].type == "forbidden"
        assert answer.not_destroyed is not None
        assert answer.not_destroyed[team].type == "forbidden"
        # Subscribe to one the server lets nobody subscribe to
        response = await session.execute(
            AddressBook.set(
                update={team: {AddressBook.is_subscribed: True}}, account_id=SHARED
            )
        )
        refused = response.expect_first().not_updated
        assert refused is not None
        assert refused[team].type == "forbidden"
        assert list(server.address_books(SHARED)) == [team]

    run(server, scenario)


def test_a_user_gives_no_right_they_do_not_have(server: FakeContactsServer) -> None:
    # "the user cannot give a right to a Principal if the Principal did not
    # already have that right and the user making the change also does not have
    # that right" (RFC 9610, section 2.3)
    team = server.share("Team", may_share=True)

    async def scenario(session: JMAPSession) -> None:
        # With mayShare, the user sees who it is shared with
        response = await session.execute(AddressBook.get(account_id=SHARED))
        (book,) = response.expect_first().list
        assert book.share_with is not None
        assert list(book.share_with) == [USER]
        # Reading, which the user has, can be given
        response = await session.execute(
            AddressBook.set(
                update={team: {AddressBook.share_with[COLLEAGUE]: READ_ONLY}},
                account_id=SHARED,
            )
        )
        assert response.expect_first().updated == {team: None}
        # Writing, which the user doesn't have, cannot
        response = await session.execute(
            AddressBook.set(
                update={team: {AddressBook.share_with[COLLEAGUE]["mayWrite"]: True}},
                account_id=SHARED,
            )
        )
        refused = response.expect_first().not_updated
        assert refused is not None
        assert refused[team].type == "forbidden"
        assert not shared_with(server, team, SHARED)[COLLEAGUE]["mayWrite"]

    run(server, scenario)


def test_an_address_book_the_user_cannot_read_is_not_there(
    server: FakeContactsServer,
) -> None:
    team = server.share("Team")
    server.address_books(SHARED)[team]["shareWith"] = {COLLEAGUE: READ_ONLY.to_dict()}

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.get(ids=[team], account_id=SHARED).then(
                AddressBook.set(
                    update={team: {AddressBook.name: "Mine"}},
                    destroy=[team],
                    account_id=SHARED,
                )
            )
        )
        got, changed = response.expect_all()
        assert got.list == []
        assert got.not_found == [team]
        assert changed.not_updated is not None
        assert changed.not_updated[team].type == "notFound"
        assert changed.not_destroyed is not None
        assert changed.not_destroyed[team].type == "notFound"

    run(server, scenario)


@pytest.mark.parametrize(
    ("book", "invalid"),
    [
        # "MUST NOT be the empty string" (RFC 9610, section 2)
        (AddressBook(name=""), "name"),
        # Nor "greater than 255 octets in size when encoded as UTF-8"
        (AddressBook(name="é" * 128), "name"),
        # Nor a sortOrder that isn't "in the range 0 <= sortOrder < 2^31"
        (AddressBook(name="Work", sort_order=2**31), "sortOrder"),
        (AddressBook(name="Work", sort_order=-1), "sortOrder"),
    ],
)
def test_an_address_book_the_rfc_does_not_allow(
    server: FakeContactsServer, book: AddressBook, invalid: str
) -> None:
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(AddressBook.set(create={"k": book}))
        refused = response.expect_first().not_created
        assert refused is not None
        assert refused["k"].type == "invalidProperties"
        assert refused["k"].properties == [invalid]
        assert list(server.address_books()) == [server.default_book]

    run(server, scenario)


def test_what_the_server_sets_cannot_be_set(server: FakeContactsServer) -> None:
    # isDefault is "server-set" (RFC 9610, section 2): the way to change it is
    # onSuccessSetIsDefault
    work = server.add_address_book("Work")

    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(
                update={
                    work: {AddressBook.is_default: True},
                    server.default_book: {AddressBook.id: "other"},
                }
            )
        )
        refused = response.expect_first().not_updated
        assert refused is not None
        assert refused[work].type == "invalidProperties"
        assert refused[work].properties == ["isDefault"]
        assert refused[server.default_book].properties == ["id"]
        assert not server.address_books()[work]["isDefault"]

    run(server, scenario)


def test_keep_up_with_the_address_books(server: FakeContactsServer) -> None:
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(AddressBook.get())
        state = response.expect_first().state
        work = server.add_address_book("Work")
        server.address_books()[server.default_book]["name"] = "Personal"
        server._changed(ACCOUNT, "AddressBook", "updated", server.default_book)  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        response = await session.execute(
            AddressBook.changes(state).then(
                lambda changed: AddressBook.get(ids=changed.created)
            )
        )
        changed, got = response.expect_all()
        assert changed.created == [work]
        assert changed.updated == [server.default_book]
        assert changed.destroyed == []
        assert not changed.has_more_changes
        assert [book.name for book in got.list] == ["Work"]

    run(server, scenario)


def test_a_repository_follows_the_address_books(server: FakeContactsServer) -> None:
    # The server pushes each change, as Stalwart does
    async def scenario(session: JMAPSession) -> None:
        books = await session.add_repo(AddressBook)
        assert [book.name for book in await books.get_all()] == [DEFAULT_BOOK_NAME]
        await pushing(session)
        work = server.add_address_book("Work")
        await eventually(lambda: books.need_sync)
        assert [book.id for book in await books.get_all()] == [
            server.default_book,
            work,
        ]
        assert (await books.get(work)).name == "Work"

    run(server, scenario)


def test_a_set_in_the_wrong_state_does_nothing(server: FakeContactsServer) -> None:
    async def scenario(session: JMAPSession) -> None:
        response = await session.execute(
            AddressBook.set(if_in_state="0", create={"k": AddressBook(name="Work")})
        )
        with pytest.raises(JMAPYMethodError) as error:
            _ = response.expect_first()
        assert error.value.type == "stateMismatch"
        assert list(server.address_books()) == [server.default_book]

    run(server, scenario)


def test_what_the_server_refuses_of_a_request(server: FakeContactsServer) -> None:
    async def scenario(session: JMAPSession) -> None:
        refused: list[tuple[AnyChain, str]] = [
            (AddressBook.get(account_id="nosuch"), "accountNotFound"),
            (AddressBook.get(properties=["colour"]), "invalidArguments"),
            (AddressBook.changes("nosuch"), "cannotCalculateChanges"),
        ]
        for chain, kind in refused:
            response = await session.execute(chain)
            with pytest.raises(JMAPYMethodError) as error:
                _ = cast("object", response.expect_first())
            assert error.value.type == kind

    run(server, scenario)
