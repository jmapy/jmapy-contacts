# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

"""
The code of the docs, run as it is written.

docs/examples.rst is a sequence: each example uses what those before it made.
Its code blocks are run in that order, in one namespace, in a session on the
fake server, so an example the library no longer fits fails here. Each whole
program of the docs and the README, one that calls asyncio.run, is run too,
logged in to the fake server instead of the one it names. The other blocks are
fragments, and are only compiled.
"""

import ast
import asyncio
import inspect
import re
from collections.abc import Callable
from pathlib import Path
from textwrap import dedent
from types import CodeType
from typing import TYPE_CHECKING, cast

import jmapy.session
import pytest
from jmapy.auth import BasicLogin
from jmapy.session import JMAPSession, start_session

from jmapy.capability.contacts import AddressBook, ContactCard
from tests.fakes import (
    COLLEAGUE,
    CORE_URN,
    DEFAULT_BOOK_NAME,
    EMAIL,
    PASSWORD,
    SHARED,
    URN,
    FakeContactsServer,
    run,
    serve,
)

if TYPE_CHECKING:
    from jmapy.orm import GetResponse, QueryResponse

# A picture for the example that needs one: enough of a PNG to be called one
PNG = b"\x89PNG\r\n\x1a\n" + bytes(16)

ROOT = Path(__file__).parent.parent
HEADING = re.compile(r"^(.+)\n[=-]{3,}\n", re.MULTILINE)
RST_BLOCK = re.compile(
    r"^\.\. code-block:: python\n\n((?:(?: {3}.*)?\n)+)", re.MULTILINE
)
MARKDOWN_BLOCK = re.compile(r"^```py\n(.*?)^```", re.MULTILINE | re.DOTALL)


def _blocks(text: str, block: re.Pattern[str] = RST_BLOCK) -> list[str]:
    return [dedent(found) for found in cast("list[str]", block.findall(text))]


def _sections(page: Path) -> dict[str, list[str]]:
    """Return the code blocks of `page`, by the heading each is under."""
    parts = HEADING.split(page.read_text())
    return {
        title: _blocks(body)
        for title, body in zip(parts[1::2], parts[2::2], strict=True)
    }


def _compiled(source: str, name: str) -> CodeType:
    code = cast(
        "object", compile(source, name, "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
    )
    assert isinstance(code, CodeType)
    return code


PAGES = sorted((ROOT / "docs").glob("*.rst"))
EXAMPLES = _sections(ROOT / "docs" / "examples.rst")
FRAGMENTS = {
    f"{page.name}:{number}": source
    for page, pattern in [
        *((page, RST_BLOCK) for page in PAGES),
        (ROOT / "README.md", MARKDOWN_BLOCK),
    ]
    for number, source in enumerate(_blocks(page.read_text(), pattern), 1)
}
PROGRAMS = {
    name: source for name, source in FRAGMENTS.items() if "asyncio.run(" in source
}


class Examples:
    """Runs the examples, one after the other, as one script in a session."""

    def __init__(self, session: JMAPSession) -> None:
        self.names: dict[str, object] = {"session": session}
        self.ran: set[str] = set()

    async def run(self, title: str, *between: Callable[[], object]) -> None:
        """
        Run the blocks of the section `title`, in order.

        After each block but the last, the next of `between` is called: what
        happens on the server before the reader goes on, for the test to stage.
        """
        meanwhile = iter(between)
        for place, source in enumerate(EXAMPLES[title]):
            if place:
                _ = next(meanwhile, lambda: None)()
            code = _compiled(source, f"<{title}>")
            # The value of a block that awaits is a coroutine
            result = cast("object", eval(code, self.names))  # noqa: S307
            if inspect.isawaitable(result):
                await result
        self.ran.add(title)


def test_examples(  # noqa: PLR0915
    server: FakeContactsServer,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Another user shares an address book, with a contact in it
    team = server.share("Team", may_write=True)
    ada = server.add_card(team, {"name": {"full": "Ada Lovelace"}}, account=SHARED)
    first = server.default_book

    async def scenario(session: JMAPSession) -> None:  # noqa: PLR0915
        examples = Examples(session)
        names = examples.names

        # The imports
        await examples.run("Examples")

        await examples.run("Find the address books")
        default = names["default"]
        assert isinstance(default, AddressBook)
        assert default.id == first
        assert capsys.readouterr().out == f"{DEFAULT_BOOK_NAME} (default)\n"

        await examples.run("Create an address book")
        work = cast("str", names["work_id"])
        assert server.address_books()[work] == {
            "id": work,
            "name": "Work",
            "description": "Colleagues and clients",
            "sortOrder": 0,
            "isDefault": False,
            "isSubscribed": True,
            "shareWith": None,
        }

        await examples.run("Add contacts")
        diego, frida = cast("str", names["diego_id"]), cast("str", names["frida_id"])
        assert server.cards()[diego]["name"] == {
            "components": [
                {"kind": "given", "value": "Diego"},
                {"kind": "surname", "value": "Rivera"},
                {"kind": "surname2", "value": "Barrientos"},
            ],
            "isOrdered": True,
        }
        assert server.cards()[diego]["titles"] == {
            "t1": {"name": "Muralist", "kind": "role", "organizationId": "o1"}
        }
        assert server.cards()[diego]["anniversaries"] == {
            "birth": {"kind": "birth", "date": {"year": 1886, "month": 12, "day": 8}}
        }
        assert server.cards()[frida] == {
            "id": frida,
            "@type": "Card",
            "version": "1.0",
            "uid": names["frida_uid"],
            "addressBookIds": {first: True, work: True},
            "name": {"full": "Frida Kahlo"},
            "emails": {"home": {"address": "frida@example.org"}},
        }

        # Both are in the address book, and one has an address at example.com
        await examples.run("Find contacts")
        assert capsys.readouterr().out == f"{diego} ['diego@example.com']\n"

        await examples.run("Change a contact")
        assert server.cards()[diego]["emails"] == {
            "work": {
                "address": "diego.rivera@example.com",
                "contexts": {"work": True},
            },
            "home": {"address": "diego@example.net", "contexts": {"private": True}},
        }
        assert "phones" not in server.cards()[diego]
        assert server.cards()[diego]["notes"] == {
            "n1": {"note": "Met at the conference"}
        }

        await examples.run("Read a contact, change it and send it back")
        home = cast("dict[str, object]", server.cards()[diego]["addresses"]["home"])
        assert home["timeZone"] == "America/New_York"
        assert home["coordinates"] == "geo:38.9586,-77.3570"
        # With what it had
        assert (home["countryCode"], home["defaultSeparator"]) == ("US", ", ")
        assert len(cast("list[object]", home["components"])) == 8

        await examples.run("Put contacts in a group")
        artists = cast("str", names["artists_id"])
        assert server.cards()[artists]["members"] == {
            names["diego_uid"]: True,
            names["frida_uid"]: True,
        }
        assert cast("QueryResponse", names["groups"]).ids == [artists]

        names["picture"] = PNG
        await examples.run("Give a contact a photo")
        assert names["data"] == PNG
        photo = cast("dict[str, str]", server.cards()[frida]["media"]["photo"])
        assert (photo["kind"], photo["mediaType"]) == ("photo", "image/png")
        assert "blobId" in photo

        names["colleague_id"] = COLLEAGUE
        await examples.run("Share an address book")
        assert server.address_books()[work]["shareWith"] == {
            COLLEAGUE: {
                "mayRead": True,
                "mayWrite": True,
                "mayShare": False,
                "mayDelete": False,
            }
        }

        await examples.run("Read what is shared with you")
        assert names["their_account_id"] == SHARED
        assert capsys.readouterr().out == "Team read and write\n"

        await examples.run("Copy a contact from another account")
        copy = cast("str", names["copy_id"])
        assert server.cards()[copy]["name"] == {"full": "Ada Lovelace"}
        assert server.cards()[copy]["uid"] == server.cards(SHARED)[ada]["uid"]
        assert server.cards()[copy]["addressBookIds"] == {first: True}

        await examples.run("Move a contact to another address book")
        assert server.cards()[diego]["addressBookIds"] == {work: True}

        # Since the first two were added: two more, and changes to both
        await examples.run("See what changed")
        # The server lists each kind of change in the order of the ids
        listed = f"{sorted([artists, copy])} {sorted([diego, frida])} []\n"
        assert capsys.readouterr().out == listed
        kinds = {
            card.id: card.kind
            for card in cast("GetResponse[ContactCard]", names["new"]).list
        }
        assert kinds == {artists: "group", copy: None}

        await examples.run("Make another address book the default")
        # Both changed: the new default, and the old
        assert sorted(capsys.readouterr().out.splitlines()) == sorted(
            [f"{work} True", f"{first} False"]
        )
        assert server.address_books()[work]["isDefault"]

        await examples.run("Delete an address book")
        assert capsys.readouterr().out == "addressBookHasContents\n"
        assert list(server.address_books()) == [work]
        # The group and the copy were only in it. The other two were in Work.
        assert set(server.cards()) == {diego, frida}
        assert server.cards()[frida]["addressBookIds"] == {work: True}

        # None is left out
        assert examples.ran == set(EXAMPLES)

    run(server, scenario)


def test_programs(
    server: FakeContactsServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def main() -> None:
        async with serve(server) as endpoint:

            def on_the_fake(_login: object, *capabilities: object, **options: object):  # noqa: ANN202  # pyright: ignore[reportUnknownParameterType]
                """Start the session a program asks for, on the fake server."""
                options["jmap_session_endpoint"] = endpoint
                return start_session(  # pyright: ignore[reportUnknownVariableType]
                    BasicLogin(EMAIL, PASSWORD),
                    *capabilities,  # pyright: ignore[reportArgumentType]
                    **options,  # pyright: ignore[reportArgumentType]
                )

            # A program imports start_session when it runs, and so gets this one
            monkeypatch.setattr(jmapy.session, "start_session", on_the_fake)
            for name, source in PROGRAMS.items():
                code = _compiled(source, name)
                # It calls asyncio.run itself, so it has a thread of its own
                await asyncio.to_thread(exec, code, {"__name__": "__main__"})

    asyncio.run(main())
    # The one that opens docs/usage.rst lists the address books, and the
    # README's adds a contact and finds it by its email address
    assert list(PROGRAMS) == ["usage.rst:1", "README.md:1"]
    assert capsys.readouterr().out.splitlines() == [
        f"{DEFAULT_BOOK_NAME} (default)",
        "Joe Bloggs joe.bloggs@example.com",
    ]
    (joe,) = server.cards().values()
    assert joe["addressBookIds"] == {server.default_book: True}
    assert joe["phones"] == {"p1": {"number": "tel:+1-555-555-5555"}}
    assert cast("str", joe["uid"]).startswith("urn:uuid:")
    # Each request named this capability, and no other but core
    assert [request["using"] for request in server.api_requests] == [
        sorted([CORE_URN, URN])
    ] * len(server.api_requests)


def test_every_block_compiles() -> None:
    for name, source in FRAGMENTS.items():
        assert _compiled(source, name)


def test_the_blocks_are_found() -> None:
    # Markup this file can't read fails here, instead of leaving code untested
    # The imports, and a section for each of fifteen things to do
    assert len(EXAMPLES) == 16
    assert all(EXAMPLES.values())
    assert len(EXAMPLES["Delete an address book"]) == 2
    assert sum(name.startswith("usage.rst") for name in FRAGMENTS) == 13
    assert sum(name.startswith("index.rst") for name in FRAGMENTS) == 1
    assert sum(name.startswith("README.md") for name in FRAGMENTS) == 1
