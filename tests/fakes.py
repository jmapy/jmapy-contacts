# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

"""
A fake JMAP server for the scenario tests, with the contacts capability.

`FakeContactsServer` keeps the address books and contact cards of two accounts
in memory: the user's own, ACCOUNT, and SHARED, another user's, whose address
books the user sees only as far as they were shared. `serve` runs it on
127.0.0.1, so jmapy's own session, request, upload and download code sends it
the requests this library builds, as it would to a real server. Like a real
server it wants basic auth on every endpoint, refuses a method whose capability
the request doesn't name in `using`, and refuses arguments, properties, filters
and sorts it doesn't know, so a misspelt property name fails a test. It pushes
each change over its event source, which is how a jmapy repository hears of one.

It answers every method of RFC 9610: AddressBook/get, /changes and /set
(section 2), ContactCard/get, /changes, /query, /queryChanges, /set and /copy
(section 3), with /copy as RFC 8620 has it (section 5.4). A card must be a
JSContact Card of version 1.0: OBJECTS has the properties of each object of RFC
9553, and their types, as the RFC writes them.

It is stricter than the RFCs in one thing. A card with a property that is
neither RFC 9553's nor vendor-specific (section 1.8.1) is refused, where RFC
9553 has a server keep it (section 1.7.4): a property this library misnames
would otherwise pass for one.

Where RFC 9610 leaves a choice, it does as Stalwart 1.3 was seen to do:

- every account starts with a default address book, which the user is
  subscribed to;
- a new address book is not subscribed to unless the create says so, though the
  RFC has it default to true (section 2);
- a card created without a uid is given one, which `created` returns;
- a card's uid can't be changed;
- a picture sent as a `data:` URI is kept as a blob, and returned by its blobId
  with its mediaType (the RFC's "SHOULD", section 3), and a map of a card that
  a patch leaves empty is removed;
- the user sees the `shareWith` of an address book only with the right to
  change it, and null otherwise;
- nothing sets a card's `created` and `updated` but the client.

Where Stalwart does less than the RFC, a switch makes the fake do as it does:

- `sorts_by_name`: Stalwart answers the three sorts by a part of the name,
  which a server "SHOULD" have (section 3.3.2), with unsupportedSort;
- `names_duplicates`: Stalwart refuses a /copy of a card the account already
  has with invalidProperties, of uid, not RFC 8620's alreadyExists.

And where Stalwart accepts what the RFCs forbid, the fake refuses: a photo that
is not an image (RFC 9610, section 3.5), `members` on a card that isn't a group
(RFC 9553, section 2.1.6), a version of JSContact other than 1.0, a patch of
one principal's rights in a `shareWith` that is null (RFC 8620, section 5.3),
and a state it never gave, which Stalwart answers as if it were the first
(cannotCalculateChanges here, RFC 8620, section 5.2). A date filter is compared
with the card's own `created` and `updated`, not with when the server stored it
(section 3.3.1), and a vendor-specific property, which Stalwart refuses, is
kept.
"""

import asyncio
import base64
import datetime as dt
import itertools
import json
import re
from collections.abc import (
    AsyncGenerator,
    Callable,
    Collection,
    Coroutine,
    Iterable,
    Iterator,
    Mapping,
)
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Literal, cast
from urllib.parse import unquote_to_bytes

from aiohttp import encode_basic_auth, web
from aiohttp.test_utils import TestServer
from jmapy.auth import BasicLogin
from jmapy.session import JMAPSession, start_session

from jmapy.capability.contacts import ContactsCapability

type JSON = dict[str, Any]
type SortKey = str | int | float | dt.datetime
type Condition = Callable[[JSON, object], bool]
"""Whether an object matches a filter condition, given the condition's value."""
type Conditions = Mapping[str, Condition]
"""
The filter conditions of a type's /query, by the name each has in a
FilterCondition. A filter with any other name is refused.
"""
type Sorts = Mapping[str, Callable[[JSON], SortKey]]
"""The properties a type's /query sorts by, each with the key it sorts an object by."""

ACCOUNT = "a1"
"""The user's own account."""
SHARED = "a2"
"""Another user's account, which the user has some address books of."""
EMAIL = "alice@example.com"
PASSWORD = "hunter2"  # noqa: S105
OTHER_EMAIL = "bob@example.com"
"""Whose account SHARED is."""
CORE_URN = "urn:ietf:params:jmap:core"
URN = ContactsCapability.URN

# The principals the server knows (RFC 9670), by id: an address book is shared
# with a principal.
USER = "p1"
"""The user's own principal, the owner of ACCOUNT."""
OWNER = "p2"
"""The principal SHARED belongs to."""
COLLEAGUE = "p3"
"""A third principal, with no account the user sees."""
PRINCIPALS = {ACCOUNT: USER, SHARED: OWNER}
"""The principal each account belongs to."""

CORE_SETTINGS: JSON = {
    "maxSizeUpload": 50_000_000,
    "maxConcurrentUpload": 4,
    "maxSizeRequest": 10_000_000,
    "maxConcurrentRequests": 4,
    "maxCallsInRequest": 16,
    "maxObjectsInGet": 500,
    "maxObjectsInSet": 500,
    "collationAlgorithms": ["i;ascii-casemap"],
}

SESSION_SETTINGS: JSON = {}
"""The capability's object in the session's capabilities (RFC 9610, 1.4.1)."""

# As Stalwart 1.3 has them for the user's own account. Stalwart 0.16 has null
# for the first, which means no limit.
ACCOUNT_SETTINGS: JSON = {"maxAddressBooksPerCard": 10, "mayCreateAddressBook": True}
"""The capability's object in the accountCapabilities of ACCOUNT."""

SHARED_SETTINGS: JSON = {"maxAddressBooksPerCard": 10, "mayCreateAddressBook": False}
"""The same of SHARED, where the address books are for its owner to create."""

CAPABILITIES: JSON = {CORE_URN: CORE_SETTINGS, URN: SESSION_SETTINGS}
"""Every capability the server has, with its object in the session resource."""

TYPES: tuple[str, ...] = ("AddressBook", "ContactCard")
"""The data types the server keeps objects of, by name."""

# An AddressBook (RFC 9610, section 2).
BOOK_PROPERTIES = (
    "id",
    "name",
    "description",
    "sortOrder",
    "isDefault",
    "isSubscribed",
    "shareWith",
    "myRights",
)
BOOK_SETTABLE = frozenset(
    {"name", "description", "sortOrder", "isSubscribed", "shareWith"}
)
"""What a client may set: the rest are server-set."""
RIGHTS: tuple[str, ...] = ("mayRead", "mayWrite", "mayShare", "mayDelete")
"""The properties of an AddressBookRights."""
DEFAULT_BOOK_NAME = f"Stalwart Address Book ({EMAIL})"

# The objects of JSContact 1.0, each with its properties and their types as RFC
# 9553 writes them: "A[]" is a list of A, "A[B]" a map from A to B, and a
# mandatory property ends in "!". Every object may have an "@type" too, which
# must then be its name (section 1.3.4).
RESOURCE: dict[str, str] = {
    # Section 1.4.4
    "kind": "String",
    "uri": "String!",
    "mediaType": "String",
    "contexts": "String[Boolean]",
    "pref": "UnsignedInt",
    "label": "String",
}
OBJECTS: dict[str, dict[str, str]] = {
    "Card": {
        # Section 2.1
        "@type": "String!",
        "version": "String!",
        "created": "UTCDateTime",
        "kind": "String",
        "language": "String",
        "members": "String[Boolean]",
        "prodId": "String",
        "relatedTo": "String[Relation]",
        "uid": "String!",
        "updated": "UTCDateTime",
        # Section 2.2
        "name": "Name",
        "nicknames": "Id[Nickname]",
        "organizations": "Id[Organization]",
        "speakToAs": "SpeakToAs",
        "titles": "Id[Title]",
        # Section 2.3
        "emails": "Id[EmailAddress]",
        "onlineServices": "Id[OnlineService]",
        "phones": "Id[Phone]",
        "preferredLanguages": "Id[LanguagePref]",
        # Section 2.4
        "calendars": "Id[Calendar]",
        "schedulingAddresses": "Id[SchedulingAddress]",
        # Section 2.5
        "addresses": "Id[Address]",
        # Section 2.6
        "cryptoKeys": "Id[CryptoKey]",
        "directories": "Id[Directory]",
        "links": "Id[Link]",
        "media": "Id[Media]",
        # Section 2.7
        "localizations": "String[PatchObject]",
        # Section 2.8
        "anniversaries": "Id[Anniversary]",
        "keywords": "String[Boolean]",
        "notes": "Id[Note]",
        "personalInfo": "Id[PersonalInfo]",
        # What RFC 9610 adds to a Card (section 3). Its id is the server's.
        "addressBookIds": "Id[Boolean]!",
    },
    "Relation": {"relation": "String[Boolean]"},
    "Name": {
        "components": "NameComponent[]",
        "isOrdered": "Boolean",
        "defaultSeparator": "String",
        "full": "String",
        "sortAs": "String[String]",
        "phoneticScript": "String",
        "phoneticSystem": "String",
    },
    "NameComponent": {"value": "String!", "kind": "String!", "phonetic": "String"},
    "Nickname": {
        "name": "String!",
        "contexts": "String[Boolean]",
        "pref": "UnsignedInt",
    },
    "Organization": {
        "name": "String",
        "units": "OrgUnit[]",
        "sortAs": "String",
        "contexts": "String[Boolean]",
    },
    "OrgUnit": {"name": "String!", "sortAs": "String"},
    "SpeakToAs": {"grammaticalGender": "String", "pronouns": "Id[Pronouns]"},
    "Pronouns": {
        "pronouns": "String!",
        "contexts": "String[Boolean]",
        "pref": "UnsignedInt",
    },
    "Title": {"name": "String!", "kind": "String", "organizationId": "Id"},
    "EmailAddress": {
        "address": "String!",
        "contexts": "String[Boolean]",
        "pref": "UnsignedInt",
        "label": "String",
    },
    "OnlineService": {
        "service": "String",
        "uri": "String",
        "user": "String",
        "contexts": "String[Boolean]",
        "pref": "UnsignedInt",
        "label": "String",
    },
    "Phone": {
        "number": "String!",
        "features": "String[Boolean]",
        "contexts": "String[Boolean]",
        "pref": "UnsignedInt",
        "label": "String",
    },
    "LanguagePref": {
        "language": "String!",
        "contexts": "String[Boolean]",
        "pref": "UnsignedInt",
    },
    # "The kind property is mandatory" (section 2.4.1)
    "Calendar": RESOURCE | {"kind": "String!"},
    "SchedulingAddress": {
        "uri": "String!",
        "contexts": "String[Boolean]",
        "pref": "UnsignedInt",
        "label": "String",
    },
    "Address": {
        "components": "AddressComponent[]",
        "isOrdered": "Boolean",
        "countryCode": "String",
        "coordinates": "String",
        "timeZone": "String",
        "contexts": "String[Boolean]",
        "full": "String",
        "defaultSeparator": "String",
        "pref": "UnsignedInt",
        "phoneticScript": "String",
        "phoneticSystem": "String",
    },
    "AddressComponent": {"value": "String!", "kind": "String!", "phonetic": "String"},
    "CryptoKey": RESOURCE,
    "Directory": RESOURCE | {"kind": "String!", "listAs": "UnsignedInt"},
    "Link": RESOURCE,
    # A Media may have a blobId in place of its uri (RFC 9610, section 3):
    # `_is_object` wants one of the two.
    "Media": RESOURCE | {"kind": "String!", "uri": "String", "blobId": "Id"},
    "Anniversary": {
        "kind": "String!",
        "date": "PartialDate|Timestamp!",
        "place": "Address",
    },
    "PartialDate": {
        "year": "UnsignedInt",
        "month": "UnsignedInt",
        "day": "UnsignedInt",
        "calendarScale": "String",
    },
    "Timestamp": {"utc": "UTCDateTime!"},
    "Note": {"note": "String!", "created": "UTCDateTime", "author": "Author"},
    "Author": {"name": "String", "uri": "String"},
    "PersonalInfo": {
        "kind": "String!",
        "value": "String!",
        "level": "String",
        "listAs": "UnsignedInt",
        "label": "String",
    },
}
CARD_PROPERTIES = frozenset({"id", *OBJECTS["Card"]})
"""What a ContactCard/get may ask for."""
VERSION = "1.0"
"""The version of JSContact the server knows (RFC 9553, section 1.9.2)."""

# The arguments of the standard methods (RFC 8620, section 5). A method is given
# no others, unless the specification adds some: see `_only`.
GET_ARGS = frozenset({"ids", "properties"})
CHANGES_ARGS = frozenset({"sinceState", "maxChanges"})
QUERY_ARGS = frozenset(
    {
        "filter",
        "sort",
        "position",
        "anchor",
        "anchorOffset",
        "limit",
        "calculateTotal",
    },
)
QUERY_CHANGES_ARGS = frozenset(
    {"filter", "sort", "sinceQueryState", "maxChanges", "upToId", "calculateTotal"},
)
SET_ARGS = frozenset({"ifInState", "create", "update", "destroy"})
COPY_ARGS = frozenset(
    {
        "fromAccountId",
        "ifFromInState",
        "ifInState",
        "create",
        "onSuccessDestroyOriginal",
        "destroyFromIfInState",
    },
)
COMPARATOR = frozenset({"property", "isAscending", "collation"})
"""The properties of a Comparator (RFC 8620, section 5.5)."""


class MethodError(Exception):
    """A method call's error response (RFC 8620, section 3.6.2)."""

    def __init__(self, kind: str, description: str | None = None) -> None:
        super().__init__(kind)
        self.kind: str = kind
        self.description: str | None = description

    def response(self) -> JSON:
        answer: JSON = {"type": self.kind}
        if self.description is not None:
            answer["description"] = self.description
        return answer


@dataclass
class Call:
    """One method call, as the function that answers it is given it."""

    args: JSON
    """Its arguments, each result reference replaced by the value it names."""
    account: str
    """The account it is about, its accountId: one the server has."""
    created_ids: dict[str, str]
    """The server ids of the objects the request has created, by creation id."""
    also: list[tuple[str, JSON]] = field(default_factory=list[tuple[str, JSON]])
    """Responses the server adds after the call's own, under its call id."""


type Method = Callable[[Call], JSON]
"""A method: the call in, its response out. MethodError to refuse it."""


@dataclass
class Change:
    """One change to an object of a type, logged for /changes."""

    state: int
    kind: Literal["created", "updated", "destroyed"]
    id: str


class Store:
    """The objects of one account, with the state and the changes of each type."""

    def __init__(self) -> None:
        self.objects: dict[str, dict[str, JSON]] = {name: {} for name in TYPES}
        self.states: dict[str, int] = dict.fromkeys(TYPES, 0)
        self.log: dict[str, list[Change]] = {name: [] for name in TYPES}
        self.history: dict[str, dict[int, dict[str, JSON]]] = {
            name: {0: {}} for name in TYPES
        }
        """The objects of each type at each of its states, for /queryChanges."""
        self.blobs: dict[str, tuple[str, bytes]] = {}
        """The blobs uploaded to the account: the media type and bytes of each."""

    def since(self, data_type: str, state: object) -> int:
        """Read a state the client gives back, if `data_type` was ever in it."""
        if (
            not isinstance(state, str)
            or not state.isdecimal()
            or int(state) not in self.history[data_type]
        ):
            raise MethodError(kind="cannotCalculateChanges")
        return int(state)


@dataclass
class _Stream:
    """An open event stream: the types it pushes (all if None), and what to send."""

    types: set[str] | None
    close_after_state: bool
    queue: asyncio.Queue[str | None] = field(default_factory=asyncio.Queue)


class FakeContactsServer:
    """An in-memory JMAP server with contacts, for the user EMAIL and two accounts."""

    def __init__(self) -> None:
        self.accounts: dict[str, Store] = {ACCOUNT: Store(), SHARED: Store()}
        self.pushes: bool = True
        """
        Whether the server pushes a type's new state over its event streams when
        an object of the type changes.
        """
        self.sorts_by_name: bool = True
        """
        Whether ContactCard/query sorts by "name/given", "name/surname" and
        "name/surname2", which a server should (RFC 9610, section 3.3.2).
        Stalwart 1.3 doesn't: set it False for that.
        """
        self.names_duplicates: bool = True
        """
        Whether a /copy of a card the account already has, by its uid, is refused
        with alreadyExists and the card's id, as RFC 8620 has it (section 5.4).
        Stalwart 1.3 answers invalidProperties, of uid: set it False for that.
        """
        self.unsubscribable: set[str] = set()
        """
        The address books the server lets nobody subscribe to or unsubscribe
        from, by id, as it may (RFC 9610, section 2.3).
        """
        self.api_requests: list[JSON] = []
        """Every API request body, as the server got it."""
        self._ids: itertools.count[int] = itertools.count(1)
        self._streams: list[_Stream] = []
        # As on Stalwart, where every account has one from the start
        self.default_book: str = self.add_address_book(
            DEFAULT_BOOK_NAME, isDefault=True
        )
        """The default address book of ACCOUNT, by id."""

    # What tests stage, and read: what no request of the user's could do.

    def add_address_book(self, name: str, **properties: object) -> str:
        """Add an address book to ACCOUNT, as another client of the user's would."""
        book = {**_blank_book(name), "isSubscribed": True, **properties}
        return self._add(ACCOUNT, "AddressBook", "B", book)

    def share(
        self,
        name: str,
        *,
        may_write: bool = False,
        may_share: bool = False,
        may_delete: bool = False,
        may_subscribe: bool = True,
    ) -> str:
        """
        Add an address book to SHARED that its owner shares with the user.

        The user may read it, and no more unless given the right. Without
        `may_subscribe`, the server refuses to change their subscription to it.
        """
        rights = {
            "mayRead": True,
            "mayWrite": may_write,
            "mayShare": may_share,
            "mayDelete": may_delete,
        }
        book = {**_blank_book(name), "shareWith": {USER: rights}}
        book_id = self._add(SHARED, "AddressBook", "B", book)
        if not may_subscribe:
            self.unsubscribable.add(book_id)
        return book_id

    def add_card(
        self, book: str, card: JSON | None = None, *, account: str = ACCOUNT
    ) -> str:
        """
        Add a card to the address book `book`, as another client would.

        `card` is the rest of it, as JSON. It gets a uid if it has none.
        """
        uid = self._new_uid()
        full = {
            "@type": "Card",
            "version": VERSION,
            "uid": uid,
            "addressBookIds": {book: True},
            **(card or {}),
        }
        return self._add(account, "ContactCard", "C", full)

    def address_books(self, account: str = ACCOUNT) -> dict[str, JSON]:
        """Return every address book of `account` as the server keeps it, by id."""
        return self.accounts[account].objects["AddressBook"]

    def cards(self, account: str = ACCOUNT) -> dict[str, JSON]:
        """Return every card of `account` as the server keeps it, by id."""
        return self.accounts[account].objects["ContactCard"]

    def calls(self, method: str) -> list[JSON]:
        """Return the arguments of every call of `method` the server got."""
        return [
            args
            for request in self.api_requests
            for name, args, _ in cast(
                "list[tuple[str, JSON, str]]",
                request["methodCalls"],
            )
            if name == method
        ]

    def hang_up(self) -> None:
        """End every open event stream."""
        for stream in self._streams:
            stream.queue.put_nowait(None)

    def _new_id(self, prefix: str) -> str:
        return f"{prefix}{next(self._ids)}"

    def _new_uid(self) -> str:
        return f"urn:uuid:00000000-0000-4000-8000-{next(self._ids):012}"

    def _add(self, account: str, data_type: str, prefix: str, obj: JSON) -> str:
        object_id = self._new_id(prefix)
        self.accounts[account].objects[data_type][object_id] = {"id": object_id, **obj}
        self._changed(account, data_type, "created", object_id)
        return object_id

    def _changed(
        self,
        account: str,
        data_type: str,
        kind: Literal["created", "updated", "destroyed"],
        object_id: str,
    ) -> None:
        """
        Note a change to an object of `data_type`, once the account's store has it.

        The type's state moves on by one, /changes and /queryChanges can tell
        what happened, and the new state is pushed to those listening for it.
        """
        store = self.accounts[account]
        store.states[data_type] += 1
        state = store.states[data_type]
        store.log[data_type].append(Change(state, kind, object_id))
        store.history[data_type][state] = cast(
            "dict[str, JSON]",
            _copy(store.objects[data_type]),
        )
        if not self.pushes:
            return
        change = {"@type": "StateChange", "changed": {account: {data_type: str(state)}}}
        for stream in self._streams:
            if stream.types is None or data_type in stream.types:
                stream.queue.put_nowait(json.dumps(change))

    # What the user sees of an account: all of their own, and of another's the
    # address books shared with them, with the cards in those (RFC 9610, 1.3).

    def _rights(self, account: str, book: JSON) -> JSON | None:
        """Return the user's rights to `book`, or None if they may not read it."""
        if PRINCIPALS[account] == USER:
            return dict.fromkeys(RIGHTS, True)
        shared = cast("dict[str, JSON]", book["shareWith"] or {})
        rights = shared.get(USER)
        return rights if rights is not None and rights["mayRead"] else None

    def _books(self, account: str) -> dict[str, JSON]:
        """Return the address books of `account` the user sees, as a /get gives them."""
        seen: dict[str, JSON] = {}
        for book_id, book in self.address_books(account).items():
            rights = self._rights(account, book)
            if rights is not None:
                seen[book_id] = {
                    **book,
                    # As Stalwart shows it to a user who can't change it
                    "shareWith": book["shareWith"] if rights["mayShare"] else None,
                    "myRights": rights,
                }
        return seen

    def _cards(
        self, account: str, cards: dict[str, JSON] | None = None
    ) -> dict[str, JSON]:
        """Return those of `cards`, the account's unless given, that the user sees."""
        books = self._books(account)
        return {
            card_id: card
            for card_id, card in (
                self.cards(account) if cards is None else cards
            ).items()
            if books.keys() & cast("JSON", card["addressBookIds"]).keys()
        }

    def _may_write(self, account: str, book_ids: Iterable[str]) -> bool:
        """
        Whether the user may write to each of the address books they see of `book_ids`.

        That is the right to put a card in one, to change or destroy a card in
        it, and to take one out (RFC 9610, section 2).
        """
        books = self._books(account)
        return all(
            books[book_id]["myRights"]["mayWrite"]
            for book_id in book_ids
            if book_id in books
        )

    # HTTP.

    def app(self) -> web.Application:
        app = web.Application(middlewares=[self._auth])
        _ = app.router.add_get("/.well-known/jmap", self._session)
        _ = app.router.add_post("/api", self._api)
        _ = app.router.add_post("/upload/{account}/", self._upload)
        _ = app.router.add_get("/download/{account}/{blob}/{name}", self._download)
        _ = app.router.add_get("/events", self._events)
        return app

    @web.middleware
    async def _auth(
        self,
        request: web.Request,
        handler: Callable[[web.Request], Any],
    ) -> web.StreamResponse:
        if request.headers.get("Authorization") != encode_basic_auth(EMAIL, PASSWORD):
            return web.Response(status=401)
        return cast("web.StreamResponse", await handler(request))

    async def _session(self, request: web.Request) -> web.Response:
        base = str(request.url.origin())
        return web.json_response(
            {
                "capabilities": CAPABILITIES,
                "accounts": {
                    ACCOUNT: {
                        "name": EMAIL,
                        "isPersonal": True,
                        "isReadOnly": False,
                        "accountCapabilities": {CORE_URN: {}, URN: ACCOUNT_SETTINGS},
                    },
                    SHARED: {
                        "name": OTHER_EMAIL,
                        "isPersonal": False,
                        "isReadOnly": False,
                        "accountCapabilities": {CORE_URN: {}, URN: SHARED_SETTINGS},
                    },
                },
                "primaryAccounts": dict.fromkeys(CAPABILITIES, ACCOUNT),
                "username": EMAIL,
                "apiUrl": f"{base}/api",
                "downloadUrl": (
                    f"{base}/download/{{accountId}}/{{blobId}}/{{name}}?accept={{type}}"
                ),
                "uploadUrl": f"{base}/upload/{{accountId}}/",
                "eventSourceUrl": (
                    f"{base}/events?types={{types}}&closeafter={{closeafter}}"
                    "&ping={ping}"
                ),
                "state": "s1",
            },
        )

    async def _upload(self, request: web.Request) -> web.Response:
        """Keep a file as a blob of the account (RFC 8620, section 6.1)."""
        account = request.match_info["account"]
        if account not in self.accounts:
            return web.Response(status=404)
        blob_id = self._new_id("G")
        data = await request.read()
        self.accounts[account].blobs[blob_id] = (request.content_type, data)
        return web.json_response(
            {
                "accountId": account,
                "blobId": blob_id,
                "type": request.content_type,
                "size": len(data),
            },
        )

    async def _download(self, request: web.Request) -> web.Response:
        """Send a blob of the account (RFC 8620, section 6.2)."""
        store = self.accounts.get(request.match_info["account"], Store())
        blob = store.blobs.get(request.match_info["blob"])
        if blob is None:
            return web.Response(status=404)
        return web.Response(body=blob[1], content_type=blob[0])

    async def _api(self, request: web.Request) -> web.Response:
        body = cast("JSON", await request.json())
        self.api_requests.append(body)
        using = set(cast("list[str]", body["using"]))
        if unknown := using - set(CAPABILITIES):
            # The whole request is refused (RFC 8620, section 3.6.1)
            return web.json_response(
                {
                    "type": "urn:ietf:params:jmap:error:unknownCapability",
                    "status": 400,
                    "detail": f"Unknown capabilities: {', '.join(sorted(unknown))}",
                },
                status=400,
                content_type="application/problem+json",
            )
        # The server ids of the objects the request's calls create, by creation id
        created_ids = dict(cast("dict[str, str]", body.get("createdIds") or {}))
        responses: list[list[object]] = []
        for name, args, call_id in cast(
            "list[tuple[str, JSON, str]]",
            body["methodCalls"],
        ):
            try:
                answers = self._call(name, args, responses, using, created_ids)
            except MethodError as error:
                answers = [("error", error.response())]
            responses.extend([answer, data, call_id] for answer, data in answers)
        return web.json_response({"methodResponses": responses, "sessionState": "s1"})

    def _call(
        self,
        name: str,
        args: JSON,
        responses: list[list[object]],
        using: set[str],
        created_ids: dict[str, str],
    ) -> list[tuple[str, JSON]]:
        methods: dict[str, Method] = {
            # RFC 9610, section 2
            "AddressBook/get": self._get_books,
            "AddressBook/changes": self._changes("AddressBook"),
            "AddressBook/set": self._set_books,
            # Section 3
            "ContactCard/get": self._get_cards,
            "ContactCard/changes": self._changes("ContactCard"),
            "ContactCard/query": self._query_cards,
            "ContactCard/queryChanges": self._query_card_changes,
            "ContactCard/set": self._set_cards,
            "ContactCard/copy": self._copy_cards,
        }
        method = methods.get(name)
        # Without the capability in `using`, the server acts as if it had no such
        # method (RFC 8620, section 3.3)
        if method is None or URN not in using:
            raise MethodError(kind="unknownMethod")
        resolved = _resolve(args, responses)
        account = cast("object", resolved.get("accountId"))
        if not isinstance(account, str) or account not in self.accounts:
            raise MethodError(kind="accountNotFound")
        call = Call(resolved, account, created_ids)
        return [(name, {"accountId": account, **method(call)}), *call.also]

    # The methods that only read.

    def _get_books(self, call: Call) -> JSON:
        """Answer AddressBook/get, a standard /get (RFC 9610, section 2.1)."""
        return _get_result(
            self._books(call.account),
            call.args,
            state=self.accounts[call.account].states["AddressBook"],
            known=BOOK_PROPERTIES,
        )

    def _get_cards(self, call: Call) -> JSON:
        """Answer ContactCard/get, a standard /get (RFC 9610, section 3.1)."""
        return _get_result(
            self._cards(call.account),
            call.args,
            state=self.accounts[call.account].states["ContactCard"],
            known=CARD_PROPERTIES,
        )

    def _changes(self, data_type: str) -> Method:
        """Answer the /changes of `data_type` from its log (RFC 8620, section 5.2)."""

        def changes(call: Call) -> JSON:
            _only(call.args, CHANGES_ARGS)
            store = self.accounts[call.account]
            since = store.since(data_type, call.args.get("sinceState"))
            return _changes_result(
                [c for c in store.log[data_type] if c.state > since],
                call.args,
                old_state=since,
                new_state=store.states[data_type],
            )

        return changes

    def _sorts(self) -> Sorts:
        """Return what ContactCard/query sorts by (RFC 9610, section 3.3.2)."""
        if self.sorts_by_name:
            return CARD_SORTS
        return {name: key for name, key in CARD_SORTS.items() if "/" not in name}

    def _query_cards(self, call: Call) -> JSON:
        """Answer ContactCard/query, a standard /query (RFC 9610, section 3.3)."""
        cards = self._cards(call.account)
        ids = _results(cards, call.args, CARD_CONDITIONS, self._sorts())
        state = self.accounts[call.account].states["ContactCard"]
        return _query_result(ids, call.args, state=state)

    def _query_card_changes(self, call: Call) -> JSON:
        """Answer ContactCard/queryChanges, a standard one (RFC 9610, section 3.4)."""
        _only(call.args, QUERY_CHANGES_ARGS)
        store = self.accounts[call.account]
        since = store.since("ContactCard", call.args.get("sinceQueryState"))
        return _query_changes_result(
            self._cards(call.account, store.history["ContactCard"][since]),
            self._cards(call.account),
            call.args,
            CARD_CONDITIONS,
            self._sorts(),
            old_state=since,
            new_state=store.states["ContactCard"],
        )

    # AddressBook/set (RFC 9610, section 2.3).

    def _set_books(self, call: Call) -> JSON:
        """
        Answer AddressBook/set: a standard /set, with two arguments more.

        `onDestroyRemoveContents` lets an address book with cards be destroyed,
        and `onSuccessSetIsDefault` names the one to make the default.
        """
        store = self.accounts[call.account]
        old_state = store.states["AddressBook"]
        _begin_set(
            call.args,
            old_state,
            extra={"onDestroyRemoveContents", "onSuccessSetIsDefault"},
        )
        outcome = SetOutcome()
        creates = cast("dict[str, JSON]", call.args.get("create") or {})
        for creation_id, given in creates.items():
            try:
                book = self._new_book(call.account, given)
            except Refused as refused:
                outcome.not_created[creation_id] = refused.response()
                continue
            book_id = self._add(call.account, "AddressBook", "B", book)
            call.created_ids[creation_id] = book_id
            # What the client didn't send, and so the server set (RFC 8620, 5.3)
            outcome.created[creation_id] = {
                name: value
                for name, value in self._books(call.account)[book_id].items()  # pyright: ignore[reportAny]
                if name not in given
            }
        updates = cast("dict[str, JSON]", call.args.get("update") or {})
        for book_id, patch in updates.items():
            try:
                book = self._updated_book(call.account, book_id, patch)
            except Refused as refused:
                outcome.not_updated[book_id] = refused.response()
                continue
            store.objects["AddressBook"][book_id] = book
            self._changed(call.account, "AddressBook", "updated", book_id)
            outcome.updated[book_id] = None
        remove_contents = bool(call.args.get("onDestroyRemoveContents"))
        for book_id in cast("list[str]", call.args.get("destroy") or []):
            try:
                self._destroy_book(call.account, book_id, remove_contents)
            except Refused as refused:
                outcome.not_destroyed[book_id] = refused.response()
                continue
            outcome.destroyed.append(book_id)
        # Only if all of it succeeded
        if not (outcome.not_created or outcome.not_updated or outcome.not_destroyed):
            self._set_default(call, outcome)
        return _set_result(old_state, store.states["AddressBook"], outcome)

    def _new_book(self, account: str, given: JSON) -> JSON:
        """Return the address book a create makes, without its id, or refuse it."""
        settings = ACCOUNT_SETTINGS if account == ACCOUNT else SHARED_SETTINGS
        # "if, and only if, this is true" (RFC 9610, section 1.4.1)
        if not settings["mayCreateAddressBook"]:
            raise Refused(kind="forbidden")
        if unknown := sorted(set(given) - BOOK_SETTABLE):
            raise Refused(kind="invalidProperties", properties=unknown)
        book = {**_blank_book(None), **given}
        _check_book(book)
        rights = dict.fromkeys(RIGHTS, True)
        shared = cast("object", book["shareWith"])
        book["shareWith"] = _sharing(account, shared, None, rights)
        return book

    def _updated_book(self, account: str, book_id: str, patch: JSON) -> JSON:
        """Return the address book `book_id` with `patch` applied, or refuse it."""
        old = self.address_books(account).get(book_id)
        rights = None if old is None else self._rights(account, old)
        if old is None or rights is None:
            raise Refused(kind="notFound")
        book = _patch(old, patch, BOOK_SETTABLE)
        _check_book(book)
        if book["shareWith"] != old["shareWith"]:
            # Only a user with the right may change it (RFC 9610, section 2.3)
            if not rights["mayShare"]:
                raise Refused(kind="forbidden")
            shared = cast("JSON | None", old["shareWith"])
            given = cast("object", book["shareWith"])
            book["shareWith"] = _sharing(account, given, shared, rights)
        # "The server MAY forbid users from subscribing to certain AddressBooks"
        if (
            book["isSubscribed"] != old["isSubscribed"]
            and book_id in self.unsubscribable
        ):
            raise Refused(kind="forbidden")
        return book

    def _destroy_book(self, account: str, book_id: str, remove_contents: bool) -> None:
        """Destroy the address book `book_id`, with its cards if told to, or refuse."""
        books = self.address_books(account)
        book = books.get(book_id)
        rights = None if book is None else self._rights(account, book)
        if rights is None:
            raise Refused(kind="notFound")
        if not rights["mayDelete"]:
            raise Refused(kind="forbidden")
        cards = self.cards(account)
        inside = [card for card in cards.values() if book_id in card["addressBookIds"]]
        if inside and not remove_contents:
            # As Stalwart describes it
            raise Refused(
                kind="addressBookHasContents",
                description="Address book is not empty.",
            )
        for card in inside:
            del card["addressBookIds"][book_id]
            if card["addressBookIds"]:
                self._changed(account, "ContactCard", "updated", card["id"])  # pyright: ignore[reportAny]
            else:
                # In no other address book, so it is destroyed too
                del cards[card["id"]]
                self._changed(account, "ContactCard", "destroyed", card["id"])  # pyright: ignore[reportAny]
        del books[book_id]
        self._changed(account, "AddressBook", "destroyed", book_id)

    def _set_default(self, call: Call, outcome: "SetOutcome") -> None:
        """
        Make the address book that `onSuccessSetIsDefault` names the default.

        An id that isn't found is ignored without an error, and so is a change
        the server doesn't allow: the default of another's account is theirs to
        choose. Each address book that changes is reported in `created` or
        `updated`, with what it now is (RFC 9610, section 2.3).
        """
        books = self.address_books(call.account)
        wanted_id = _created(call.args.get("onSuccessSetIsDefault"), call.created_ids)
        wanted = books.get(wanted_id)
        if wanted is None or wanted["isDefault"] or PRINCIPALS[call.account] != USER:
            return
        for book in [*(b for b in books.values() if b["isDefault"]), wanted]:
            book["isDefault"] = book is wanted
            book_id = cast("str", book["id"])
            self._changed(call.account, "AddressBook", "updated", book_id)
            made = next(
                (
                    echo
                    for echo in cast("dict[str, JSON]", outcome.created).values()
                    if echo["id"] == book_id
                ),
                None,
            )
            if made is None:
                outcome.updated[book_id] = {"isDefault": book["isDefault"]}
            else:
                made["isDefault"] = True

    # ContactCard/set (RFC 9610, section 3.5).

    def _set_cards(self, call: Call) -> JSON:
        """Answer ContactCard/set, a standard /set."""
        store = self.accounts[call.account]
        cards = store.objects["ContactCard"]
        old_state = store.states["ContactCard"]
        _begin_set(call.args, old_state)
        outcome = SetOutcome()
        creates = cast("dict[str, JSON]", call.args.get("create") or {})
        for creation_id, given in creates.items():
            try:
                # The server's to set (RFC 9610, section 3)
                if "id" in given:
                    raise Refused(kind="invalidProperties", properties=["id"])  # noqa: TRY301
                card, echo = self._card(call, given, None)
            except Refused as refused:
                outcome.not_created[creation_id] = refused.response()
                continue
            card_id = self._add(call.account, "ContactCard", "C", card)
            call.created_ids[creation_id] = card_id
            outcome.created[creation_id] = {"id": card_id, **echo}
        updates = cast("dict[str, JSON]", call.args.get("update") or {})
        for card_id, patch in updates.items():
            try:
                card, echo = self._updated_card(call, card_id, patch)
            except Refused as refused:
                outcome.not_updated[card_id] = refused.response()
                continue
            cards[card_id] = {"id": card_id, **card}
            self._changed(call.account, "ContactCard", "updated", card_id)
            # What changed that the patch didn't ask for (RFC 8620, section 5.3)
            outcome.updated[card_id] = echo or None
        for card_id in cast("list[str]", call.args.get("destroy") or []):
            card = self._cards(call.account).get(card_id)
            if card is None:
                outcome.not_destroyed[card_id] = Refused(kind="notFound").response()
            elif not self._may_write(call.account, card["addressBookIds"]):  # pyright: ignore[reportAny]
                outcome.not_destroyed[card_id] = Refused(kind="forbidden").response()
            else:
                del cards[card_id]
                self._changed(call.account, "ContactCard", "destroyed", card_id)
                outcome.destroyed.append(card_id)
        return _set_result(old_state, store.states["ContactCard"], outcome)

    def _updated_card(self, call: Call, card_id: str, patch: JSON) -> tuple[JSON, JSON]:
        """Return the card `card_id` with `patch` applied, as `_card` does."""
        old = self._cards(call.account).get(card_id)
        if old is None:
            raise Refused(kind="notFound")
        # A vendor-specific property may be set too (RFC 9553, section 1.8.1)
        vendor = {path.split("/")[0] for path in patch if ":" in path.split("/")[0]}
        patched = _patch(old, patch, CARD_PROPERTIES | vendor)
        # The server's, and never another (RFC 9610, section 3)
        if patched.pop("id") != card_id:
            raise Refused(kind="invalidProperties", properties=["id"])
        # A null removes a property (RFC 9553, section 1.4.3), and a map left
        # empty goes with its last entry, as on Stalwart
        kept = {
            name: value
            for name, value in patched.items()  # pyright: ignore[reportAny]
            if value is not None and value != {}
        }
        return self._card(call, kept, old)

    def _card(self, call: Call, given: JSON, old: JSON | None) -> tuple[JSON, JSON]:
        """
        Return a card as the server keeps it, and what of it the server set.

        `given` is the whole card without its id, and `old` the card it takes
        the place of, if it is an update. Refused if it isn't a valid card of
        the account, or one the user may write.
        """
        store = self.accounts[call.account]
        card = dict(given)
        echo: JSON = {}
        if old is None and "uid" not in card:
            # As Stalwart 1.3 does: RFC 9553 makes it mandatory (section 2.1.9),
            # and the server says what it chose (RFC 8620, section 5.3)
            card["uid"] = echo["uid"] = self._new_uid()
        if (wrong := _invalid(card)) is not None:
            raise Refused(kind="invalidProperties", properties=[wrong])
        if card["version"] != VERSION:
            raise Refused(kind="invalidProperties", properties=["version"])
        # A group alone has members (RFC 9553, section 2.1.6)
        if "members" in card and card.get("kind") != "group":
            raise Refused(kind="invalidProperties", properties=["members"])
        # No two cards of an account have the same uid (RFC 9610, section 3).
        # Stalwart lets none change either.
        twins = [c for c in store.objects["ContactCard"].values() if c is not old]
        if (old is not None and card["uid"] != old["uid"]) or any(
            twin["uid"] == card["uid"] for twin in twins
        ):
            raise Refused(kind="invalidProperties", properties=["uid"])
        # An address book made earlier in the request goes by "#" and its
        # creation id (RFC 8620, section 5.3)
        book_ids = {
            _created(book_id, call.created_ids): True
            for book_id in cast("dict[str, bool]", card["addressBookIds"])
        }
        card["addressBookIds"] = book_ids
        books = self._books(call.account)
        settings = ACCOUNT_SETTINGS if call.account == ACCOUNT else SHARED_SETTINGS
        # In an address book at least, each one of the account's, and in no more
        # than its limit (RFC 9610, sections 1.4.1 and 3)
        if (
            not book_ids
            or not book_ids.keys() <= books.keys()
            or len(book_ids) > settings["maxAddressBooksPerCard"]
        ):
            raise Refused(kind="invalidProperties", properties=["addressBookIds"])
        was_in = cast("dict[str, bool]", old["addressBookIds"] if old else {})
        if not self._may_write(call.account, book_ids.keys() | was_in.keys()):
            raise Refused(kind="forbidden")
        if self._keep_media(store, card):
            echo["media"] = card["media"]
        return card, echo

    def _keep_media(self, store: Store, card: JSON) -> bool:
        """
        Check the media of `card`, and return whether the server changed any.

        One sent as a `data:` URI is kept as a blob, and returned by its blobId
        with its mediaType (RFC 9610, section 3). A blob must be the account's,
        and a photo an image (section 3.5).
        """
        changed = False
        for media in cast("dict[str, JSON]", card.get("media", {})).values():
            uri = cast("str", media.get("uri", ""))
            if uri.startswith("data:"):
                del media["uri"]
                media["blobId"] = self._new_id("G")
                store.blobs[media["blobId"]] = _read_data_uri(uri)
                changed = True
            if "blobId" not in media:
                continue
            blob = store.blobs.get(cast("str", media["blobId"]))
            if blob is None or (
                media["kind"] == "photo" and not blob[0].startswith("image/")
            ):
                raise Refused(kind="invalidProperties", properties=["media"])
            # "The mediaType property MUST also be set"
            if "mediaType" not in media:
                media["mediaType"] = blob[0]
                changed = True
        return changed

    # ContactCard/copy (RFC 9610, section 3.6).

    def _copy_cards(self, call: Call) -> JSON:
        """
        Answer ContactCard/copy, a standard /copy (RFC 8620, section 5.4).

        Each create names a card of the other account by its id, and gives what
        the copy is to have in place of the original's: its address books, since
        those of the other account are not of this one.
        """
        args = call.args
        _only(args, COPY_ARGS)
        source = cast("object", args.get("fromAccountId"))
        if not isinstance(source, str) or source not in self.accounts:
            raise MethodError(kind="fromAccountNotFound")
        # "This MUST be different to the fromAccountId"
        if source == call.account:
            raise MethodError(kind="invalidArguments", description="fromAccountId")
        store = self.accounts[call.account]
        origin = self.accounts[source]
        old_state = store.states["ContactCard"]
        for name, state in (
            ("ifFromInState", origin.states["ContactCard"]),
            ("ifInState", old_state),
        ):
            if args.get(name) not in (None, str(state)):
                raise MethodError(kind="stateMismatch")
        outcome = SetOutcome()
        copied: list[str] = []
        for creation_id, given in cast("dict[str, JSON]", args["create"]).items():
            try:
                card_id = self._copy_card(call, source, given)
            except Refused as refused:
                outcome.not_created[creation_id] = refused.response()
                continue
            call.created_ids[creation_id] = card_id
            outcome.created[creation_id] = {"id": card_id}
            copied.append(cast("str", given["id"]))
        if args.get("onSuccessDestroyOriginal") and copied:
            # A ContactCard/set of the server's own, on the other account, which
            # it answers after the copy and under the same call id
            destroy = Call(
                {"ifInState": args.get("destroyFromIfInState"), "destroy": copied},
                source,
                call.created_ids,
            )
            try:
                answer = {"accountId": source, **self._set_cards(destroy)}
                call.also.append(("ContactCard/set", answer))
            except MethodError as error:
                call.also.append(("error", error.response()))
        return {
            "fromAccountId": source,
            "oldState": str(old_state),
            "newState": str(store.states["ContactCard"]),
            "created": outcome.created or None,
            "notCreated": outcome.not_created or None,
        }

    def _copy_card(self, call: Call, source: str, given: JSON) -> str:
        """Copy the card `given` names from `source`, and return the copy's id."""
        store = self.accounts[call.account]
        origin = self.accounts[source]
        original = self._cards(source).get(cast("str", given.get("id")))
        # As Stalwart answers for a card it can't find or the user can't see
        if original is None:
            raise Refused(kind="notFound")
        # What the create gives is "used instead of the current value for that
        # property on the original"
        card = cast("JSON", _copy({**original, **given}))
        del card["id"]
        twin = next(
            (
                c
                for c in store.objects["ContactCard"].values()
                if c["uid"] == card["uid"]
            ),
            None,
        )
        if twin is not None and self.names_duplicates:
            raise Refused(kind="alreadyExists", existing_id=cast("str", twin["id"]))
        # A blob the card refers to is copied with it
        for media in cast("dict[str, JSON]", card.get("media", {})).values():
            blob_id = cast("str", media.get("blobId", ""))
            if blob_id in origin.blobs:
                store.blobs[blob_id] = origin.blobs[blob_id]
        card, _ = self._card(call, card, None)
        return self._add(call.account, "ContactCard", "C", card)

    # The event source, which pushes each change (RFC 8620, section 7.3).

    async def _events(self, request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        _ = await response.prepare(request)
        types = request.query["types"]
        stream = _Stream(
            None if types == "*" else set(types.split(",")),
            close_after_state=request.query["closeafter"] == "state",
        )
        self._streams.append(stream)
        try:
            await _send_events(response, stream, float(request.query["ping"]))
        except ConnectionResetError:
            pass
        finally:
            self._streams.remove(stream)
        return response


async def _send_events(
    response: web.StreamResponse,
    stream: _Stream,
    interval: float,
) -> None:
    """Send `stream`'s changes, and a ping after `interval` s of none, until ended."""
    while True:
        try:
            async with asyncio.timeout(interval or None):
                change = await stream.queue.get()
        except TimeoutError:
            ping = json.dumps({"interval": interval})
            await response.write(f"event: ping\ndata: {ping}\n\n".encode())
            continue
        if change is None:
            return
        await response.write(f"event: state\ndata: {change}\n\n".encode())
        if stream.close_after_state:
            return


@asynccontextmanager
async def serve(server: FakeContactsServer) -> AsyncGenerator[str]:
    """Run `server` on 127.0.0.1 and give the URL of its session resource."""
    async with TestServer(server.app(), host="127.0.0.1") as http:
        try:
            yield str(http.make_url("/.well-known/jmap"))
        finally:
            server.hang_up()


@asynccontextmanager
async def connected(server: FakeContactsServer) -> AsyncGenerator[JMAPSession]:
    """Start a session on `server`, as an application would."""
    async with (
        serve(server) as endpoint,
        start_session(
            BasicLogin(EMAIL, PASSWORD),
            ContactsCapability,
            jmap_session_endpoint=endpoint,
        ) as session,
    ):
        yield session


def run(
    server: FakeContactsServer,
    scenario: Callable[[JMAPSession], Coroutine[Any, Any, None]],
) -> None:
    """Run `scenario` in a session on `server`, served for the while."""

    async def main() -> None:
        async with connected(server) as session:
            await scenario(session)

    asyncio.run(main())


async def eventually(condition: Callable[[], bool]) -> None:
    """Wait up to 5 seconds for `condition`, which jmapy's tasks make true."""
    async with asyncio.timeout(5):
        while not condition():  # noqa: ASYNC110  # jmapy's state has no event to wait on
            await asyncio.sleep(0.01)


async def pushing(session: JMAPSession) -> None:
    """
    Wait until the server can push changes to `session`.

    A repository connects to the event source when the session gets it. Await
    this before staging a change the repository should hear of by a push.
    """
    await eventually(lambda: session.core.push_connected)


# What RFC 9610 and RFC 9553 ask of an address book and of a card.


def _blank_book(name: str | None) -> JSON:
    """Return an address book as the server makes one, before what a create gives."""
    return {
        "name": name,
        "description": None,
        "sortOrder": 0,
        "isDefault": False,
        # Stalwart's default. RFC 9610 has true for the user's own (section 2).
        "isSubscribed": False,
        "shareWith": None,
    }


def _check_book(book: JSON) -> None:
    """Refuse an address book with a property of a value RFC 9610 doesn't allow."""
    name = cast("object", book["name"])
    # Not empty, and at most 255 octets of UTF-8 (section 2)
    if not isinstance(name, str) or not 0 < len(name.encode()) <= 255:
        raise Refused(kind="invalidProperties", properties=["name"])
    order = cast("object", book["sortOrder"])
    if isinstance(order, bool) or not isinstance(order, int) or not 0 <= order < 2**31:
        raise Refused(kind="invalidProperties", properties=["sortOrder"])
    for key, kind in (("description", (str, type(None))), ("isSubscribed", bool)):
        if not isinstance(book[key], kind):
            raise Refused(kind="invalidProperties", properties=[key])


def _sharing(account: str, new: object, old: JSON | None, mine: JSON) -> JSON | None:
    """
    Return a `shareWith` as the server keeps it, or refuse it (RFC 9610, section 2).

    `old` is what it takes the place of, and `mine` the rights of the user who
    sets it. It is null when shared with nobody.
    """
    if new is None or new == {}:
        return None
    for principal, given in cast("dict[str, object]", new).items():
        rights = cast("dict[str, object]", given if isinstance(given, dict) else {})
        # Each a principal the server knows and not the one the address book
        # belongs to, with every right said
        if (
            principal not in {USER, OWNER, COLLEAGUE}
            or principal == PRINCIPALS[account]
            or set(rights) != set(RIGHTS)
            or not all(isinstance(right, bool) for right in rights.values())
        ):
            raise Refused(kind="invalidProperties", properties=["shareWith"])
        had = cast("dict[str, bool]", (old or {}).get(principal, {}))
        # Nobody gives a right that neither they nor the principal had
        # (section 2.3)
        if any(rights[r] and not had.get(r) and not mine[r] for r in RIGHTS):
            raise Refused(kind="forbidden")
    return cast("JSON", new)


def _read_data_uri(uri: str) -> tuple[str, bytes]:
    """Read a `data:` URI as the media type and the bytes it holds (RFC 2397)."""
    head, _, data = uri.removeprefix("data:").partition(",")
    kind = head.split(";")[0] or "text/plain"
    if head.endswith(";base64"):
        return kind, base64.b64decode(data)
    return kind, unquote_to_bytes(data)


UTC_DATE_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d*[1-9])?Z")
"""A UTCDateTime: in UTC, with no fraction of a second that ends in zero (1.4.5)."""


def _is_unsigned(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_date_time(value: object) -> bool:
    return isinstance(value, str) and bool(UTC_DATE_TIME.fullmatch(value))


VALUES: dict[str, Callable[[object], bool]] = {
    "String": lambda value: isinstance(value, str),
    "Id": lambda value: isinstance(value, str),
    "Boolean": lambda value: isinstance(value, bool),
    "UnsignedInt": _is_unsigned,
    "UTCDateTime": _is_date_time,
    "PatchObject": lambda value: isinstance(value, dict),
}
"""The types of JSContact that are no object of its own (RFC 9553, section 1.4)."""


def _conforms(value: object, signature: str) -> bool:
    """Whether `value` is of the type RFC 9553 writes as `signature` (1.3.2)."""
    if signature.endswith("[]"):
        return isinstance(value, list) and all(
            _conforms(item, signature[:-2]) for item in cast("list[object]", value)
        )
    if signature.endswith("]"):
        inner = signature[signature.index("[") + 1 : -1]
        # A map to Boolean is a set, where each value must be true
        return isinstance(value, dict) and all(
            item is True if inner == "Boolean" else _conforms(item, inner)
            for item in cast("dict[str, object]", value).values()
        )
    if signature in VALUES:
        return VALUES[signature](value)
    if signature != "PartialDate|Timestamp":
        return _invalid(value, signature) is None
    # A Timestamp must say that it is one: a PartialDate is the default (section
    # 2.8.1)
    says = cast("dict[str, object]", value if isinstance(value, dict) else {})
    name = "Timestamp" if says.get("@type") == "Timestamp" else "PartialDate"
    return _invalid(cast("object", value), name) is None


def _invalid(value: object, name: str = "Card") -> str | None:
    """
    Return the first property that keeps `value` from being a valid `name`.

    That is an object of JSContact, as RFC 9553 has it valid (section 1.7): None
    if it is, and "" if it is no object at all.
    """
    if not isinstance(value, dict):
        return ""
    properties = OBJECTS[name]
    for key, item in cast("dict[str, object]", value).items():
        if key == "@type":
            if item != name:
                return key
        elif key in properties:
            if not _conforms(item, properties[key].removesuffix("!")):
                return key
        elif ":" not in key:
            # Neither a property of JSContact 1.0 nor vendor-specific (1.8.1)
            return key
    missing = [
        key
        for key, signature in properties.items()
        if signature.endswith("!") and key not in value
    ]
    if name == "Media" and not {"uri", "blobId"} & value.keys():
        missing.append("uri")
    return missing[0] if missing else None


# What ContactCard/query filters and sorts by (RFC 9610, section 3.3).


def _at(value: object, path: list[str]) -> Iterator[str]:
    """Yield the strings at `path` in a JSON value, where "*" is every item."""
    if not path:
        if isinstance(value, str):
            yield value
        return
    head, *rest = path
    if head == "*":
        items = (
            cast("dict[str, object]", value).values()
            if isinstance(value, dict)
            else cast("list[object]", value)
        )
        for item in items:
            yield from _at(item, rest)
    elif isinstance(value, dict) and head in value:
        yield from _at(cast("dict[str, object]", value)[head], rest)


def _strings(value: object) -> Iterator[str]:
    """Yield every string in a JSON value, however deep."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in cast("dict[str, object]", value).values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in cast("list[object]", value):
            yield from _strings(item)


def _has_text(text: object, values: Iterable[str]) -> bool:
    """
    Whether `text` matches in `values`, as RFC 9610 would have it (section 3.3.1).

    Without regard to case. Each word of it must be in one of them, and so
    must each phrase: what is in matching quotes, single or double, where a
    backslash before a quote or a backslash makes it the character itself.
    """
    if not isinstance(text, str):
        raise MethodError(kind="invalidArguments", description="Not a String")
    pieces = [
        re.sub(r"\\(.)", r"\1", double or single or word).casefold()
        for double, single, word in cast(
            "list[tuple[str, str, str]]",
            re.findall(r"""\"((?:[^"\\]|\\.)*)\"|'((?:[^'\\]|\\.)*)'|(\S+)""", text),
        )
    ]
    folded = [value.casefold() for value in values]
    return all(any(piece in value for value in folded) for piece in pieces)


def _text(*paths: str) -> Condition:
    """Make a condition that matches a card with the text in what `paths` name."""

    def matches(card: JSON, text: object) -> bool:
        found = [value for path in paths for value in _at(card, path.split("/"))]
        return _has_text(text, found)

    return matches


def _any_text(card: JSON, text: object) -> bool:
    """Whether "the text matches with text in the card": any but what says which."""
    said = {
        key: cast("object", value)
        for key, value in card.items()  # pyright: ignore[reportAny]
        if key not in {"id", "@type", "version", "uid", "addressBookIds"}
    }
    return _has_text(text, _strings(said))


def _components(card: JSON, kind: str) -> list[str]:
    """Return the values of the components of that kind in the card's name."""
    name = cast("JSON", card.get("name", {}))
    components = cast("list[dict[str, str]]", name.get("components", []))
    return [part["value"] for part in components if part["kind"] == kind]


def _named(kind: str) -> Condition:
    """Make a condition that matches a card with the text in that part of its name."""

    def matches(card: JSON, text: object) -> bool:
        return _has_text(text, _components(card, kind))

    return matches


def _exactly(name: str) -> Condition:
    """Make a condition that matches a card whose property `name` is the value."""

    def matches(card: JSON, value: object) -> bool:
        return name in card and cast("object", card[name]) == value

    return matches


def _in_set(name: str) -> Condition:
    """Make a condition that matches a card with the value in its set `name`."""

    def matches(card: JSON, value: object) -> bool:
        return value in cast("dict[str, bool]", card.get(name, {}))

    return matches


def _dated(name: str, *, before: bool) -> Condition:
    """
    Make a condition on the card's own `created` or `updated`.

    Before the date given, or else at it or after. A card without the property
    matches neither.
    """

    def matches(card: JSON, date: object) -> bool:
        if not isinstance(date, str):
            raise MethodError(kind="invalidArguments", description="Not a UTCDate")
        limit = _parse_utc_date(date)
        if name not in card:
            return False
        moment = _parse_utc_date(cast("str", card[name]))
        return moment < limit if before else moment >= limit

    return matches


CARD_CONDITIONS: Conditions = {
    "inAddressBook": _in_set("addressBookIds"),
    # These two match the whole of the property, exactly
    "uid": _exactly("uid"),
    "kind": _exactly("kind"),
    "hasMember": _in_set("members"),
    "createdBefore": _dated("created", before=True),
    "createdAfter": _dated("created", before=False),
    "updatedBefore": _dated("updated", before=True),
    "updatedAfter": _dated("updated", before=False),
    "text": _any_text,
    "name": _text("name/components/*/value", "name/full"),
    "name/given": _named("given"),
    "name/surname": _named("surname"),
    "name/surname2": _named("surname2"),
    "nickname": _text("nicknames/*/name"),
    "organization": _text("organizations/*/name"),
    "email": _text("emails/*/address", "emails/*/label"),
    "phone": _text("phones/*/number", "phones/*/label"),
    "onlineService": _text(
        "onlineServices/*/service",
        "onlineServices/*/uri",
        "onlineServices/*/user",
        "onlineServices/*/label",
    ),
    "address": _text("addresses/*/components/*/value", "addresses/*/full"),
    "note": _text("notes/*/note"),
}


def _by_date(name: str) -> Callable[[JSON], SortKey]:
    """Make the key to sort cards by a date of their own: one without comes first."""

    def key(card: JSON) -> str:
        return cast("str", card.get(name, ""))

    return key


def _by_name(kind: str) -> Callable[[JSON], SortKey]:
    """Make the key to sort cards by the first component of that kind in the name."""

    def key(card: JSON) -> str:
        return next(iter(_components(card, kind)), "").casefold()

    return key


CARD_SORTS: Sorts = {
    # A server must sort by these two (section 3.3.2)
    "created": _by_date("created"),
    "updated": _by_date("updated"),
    # And should by these, each "the value of the first NameComponent in the
    # name property whose kind is" that
    "name/given": _by_name("given"),
    "name/surname": _by_name("surname"),
    "name/surname2": _by_name("surname2"),
}


# What any JMAP server does (RFC 8620), for the methods above to answer with.


def _only(args: JSON, known: Collection[str]) -> None:
    """Refuse an argument the method doesn't have (RFC 8620, section 3.6.2)."""
    if unknown := set(args) - set(known) - {"accountId"}:
        raise MethodError(
            kind="invalidArguments",
            description=f"Unknown arguments: {sorted(unknown)}",
        )


def _copy(value: object) -> object:
    """Copy the dicts and lists of a JSON value, so a later change leaves it be."""
    if isinstance(value, dict):
        items = cast("dict[str, object]", value).items()
        return {key: _copy(inner) for key, inner in items}
    if isinstance(value, list):
        return [_copy(inner) for inner in cast("list[object]", value)]
    return value


def _resolve(args: JSON, responses: list[list[object]]) -> JSON:
    """Replace result references ("#ids": {"resultOf": ...}) with their values."""
    resolved: JSON = {}
    for key, value in args.items():  # pyright: ignore[reportAny]
        if not key.startswith("#"):
            resolved[key] = value
            continue
        reference = cast("dict[str, str]", value)
        result = next(
            (
                response
                for name, response, call_id in responses
                if call_id == reference["resultOf"] and name == reference["name"]
            ),
            None,
        )
        if result is None:
            raise MethodError(kind="invalidResultReference")
        resolved[key[1:]] = _pointer(result, reference["path"].split("/")[1:])
    return resolved


def _pointer(value: object, parts: list[str]) -> object:
    """Evaluate a JSON pointer, where * maps over a list (RFC 8620, 3.7)."""
    if not parts:
        return value
    head, *rest = parts
    head = head.replace("~1", "/").replace("~0", "~")
    if head == "*":
        items = [_pointer(item, rest) for item in cast("list[object]", value)]
        # A list from each item is flattened into one
        return [
            leaf
            for item in items
            for leaf in (
                cast("list[object]", item) if isinstance(item, list) else [item]
            )
        ]
    if isinstance(value, list):
        return _pointer(cast("list[object]", value)[int(head)], rest)
    return _pointer(cast("dict[str, object]", value)[head], rest)


# /get


def _get_result(
    found: dict[str, JSON],
    args: JSON,
    *,
    state: int,
    known: Collection[str],
    extra: Collection[str] = (),
) -> JSON:
    """
    Answer a /get of `found`, by `ids` (all without) and `properties`.

    `known` are the type's properties: asking for another is invalidArguments.
    `extra` are the arguments the specification adds to the method.
    """
    _only(args, GET_ARGS | set(extra))
    ids = cast("list[str] | None", args.get("ids"))
    properties = cast("list[str] | None", args.get("properties"))
    if properties is not None and (unknown := set(properties) - set(known)):
        raise MethodError(
            kind="invalidArguments",
            description=f"Unknown properties: {sorted(unknown)}",
        )
    picked = [found[i] for i in (found if ids is None else ids) if i in found]
    return {
        "state": str(state),
        "list": [
            obj
            if properties is None
            else {k: v for k, v in obj.items() if k in {*properties, "id"}}  # pyright: ignore[reportAny]
            for obj in picked
        ],
        "notFound": [i for i in ids or [] if i not in found],
    }


# /changes


def _max_changes(args: JSON) -> int | None:
    """Read `maxChanges`, a positive integer if given (RFC 8620, section 5.2)."""
    limit = cast("object", args.get("maxChanges"))
    if limit is None:
        return None
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise MethodError(kind="invalidArguments", description="maxChanges")
    return limit


def _changes_result(
    entries: list[Change],
    args: JSON,
    *,
    old_state: int,
    new_state: int,
) -> JSON:
    """
    Answer a /changes with `entries`, those logged since `old_state`, in order.

    Of no more ids than `maxChanges`: the rest are for the next call, which goes
    on from the state of the last change given (RFC 8620, section 5.2).
    """
    limit = _max_changes(args)
    kept: list[Change] = []
    for change in entries:
        ids = {c.id for c in kept}
        if change.id not in ids and len(ids) == limit:
            break
        kept.append(change)
    more = len(kept) < len(entries)
    created = {c.id for c in kept if c.kind == "created"}
    destroyed = {c.id for c in kept if c.kind == "destroyed"}
    # Made and gone again since: nothing the client needs to hear of
    gone = created & destroyed
    updated = {c.id for c in kept if c.kind == "updated"} - created - destroyed
    return {
        "oldState": str(old_state),
        "newState": str(kept[-1].state if more else new_state),
        "hasMoreChanges": more,
        "created": sorted(created - gone),
        "updated": sorted(updated),
        "destroyed": sorted(destroyed - gone),
    }


# /query and /queryChanges


def _check_filter(query: JSON, conditions: Conditions) -> None:
    """Refuse a filter with a condition the type doesn't have (RFC 8620, 5.5)."""
    if "operator" in query:
        if query["operator"] not in {"AND", "OR", "NOT"}:
            raise MethodError(kind="invalidArguments", description="operator")
        for condition in cast("list[JSON]", query["conditions"]):
            _check_filter(condition, conditions)
    elif unknown := set(query) - set(conditions):
        raise MethodError(kind="unsupportedFilter", description=str(sorted(unknown)))


def _matches(obj: JSON, query: JSON, conditions: Conditions) -> bool:
    """Whether a filter, a FilterCondition or a FilterOperator, matches `obj`."""
    if "operator" not in query:
        # Every condition given must match
        return all(conditions[name](obj, value) for name, value in query.items())  # pyright: ignore[reportAny]
    results = [
        _matches(obj, condition, conditions)
        for condition in cast("list[JSON]", query["conditions"])
    ]
    match cast("str", query["operator"]):
        case "AND":
            return all(results)
        case "OR":
            return any(results)
        case _:
            return not any(results)


def _results(
    found: dict[str, JSON],
    args: JSON,
    conditions: Conditions,
    sorts: Sorts,
) -> list[str]:
    """
    Return the ids of `found` that a query's `filter` matches, in its `sort` order.

    unsupportedFilter for a condition not in `conditions` and unsupportedSort for
    a property not in `sorts`, before any object is looked at, so that a wrong
    name is refused on an empty server too. A condition's function refuses a
    value the specification doesn't allow, by raising MethodError.
    """
    query = cast("JSON | None", args.get("filter"))
    comparators = cast("list[JSON]", args.get("sort") or [])
    if query is not None:
        _check_filter(query, conditions)
    for comparator in comparators:
        if unknown := set(comparator) - COMPARATOR:
            raise MethodError(
                kind="invalidArguments",
                description=f"Unknown in a Comparator: {sorted(unknown)}",
            )
        if comparator["property"] not in sorts:
            raise MethodError(
                kind="unsupportedSort",
                description=cast("str", comparator["property"]),
            )
    # By id where the comparators don't decide, so that the order is the same
    # each time (RFC 8620, section 5.5)
    items = sorted(
        (
            obj
            for obj in found.values()
            if query is None or _matches(obj, query, conditions)
        ),
        key=lambda obj: cast("str", obj["id"]),
    )
    # By each comparator in turn, the first deciding
    for comparator in reversed(comparators):
        items.sort(
            key=sorts[cast("str", comparator["property"])],
            reverse=not comparator.get("isAscending", True),
        )
    return [cast("str", obj["id"]) for obj in items]


def _query_result(
    ids: list[str],
    args: JSON,
    *,
    state: int,
    can_calculate_changes: bool = True,
    extra: Collection[str] = (),
) -> JSON:
    """
    Answer a /query with the window of `ids` it asks for (RFC 8620, section 5.5).

    `ids` are all the results, in order: see `_results`. `extra` are the arguments
    the specification adds to the method.
    """
    _only(args, QUERY_ARGS | set(extra))
    position = cast("int", args.get("position", 0))
    limit = cast("int | None", args.get("limit"))
    if limit is not None and limit < 0:
        raise MethodError(kind="invalidArguments", description="limit")
    if (anchor := cast("str | None", args.get("anchor"))) is not None:
        if anchor not in ids:
            raise MethodError(kind="anchorNotFound")
        position = ids.index(anchor) + cast("int", args.get("anchorOffset", 0))
    elif position < 0:
        # From the end of the results
        position += len(ids)
    position = max(position, 0)
    answer: JSON = {
        "queryState": str(state),
        "canCalculateChanges": can_calculate_changes,
        "position": position,
        "ids": ids[position:] if limit is None else ids[position:][:limit],
    }
    if args.get("calculateTotal"):
        answer["total"] = len(ids)
    return answer


def _query_changes_result(
    old: dict[str, JSON],
    new: dict[str, JSON],
    args: JSON,
    conditions: Conditions,
    sorts: Sorts,
    *,
    old_state: int,
    new_state: int,
) -> JSON:
    """
    Answer a /queryChanges: how the results over `new` differ from those over `old`.

    An object that changed at all is taken out of the old results and put in the
    new ones where it now belongs, since any property may be one the query
    filters or sorts by (RFC 8620, section 5.6). `upToId` lets nothing be left
    out, for the same reason.
    """
    old_ids = _results(old, args, conditions, sorts)
    new_ids = _results(new, args, conditions, sorts)
    changed = {i for i in old.keys() | new.keys() if old.get(i) != new.get(i)}
    removed = [i for i in old_ids if i in changed]
    added = [
        {"id": object_id, "index": index}
        for index, object_id in enumerate(new_ids)
        if object_id in changed
    ]
    limit = _max_changes(args)
    if limit is not None and len(removed) + len(added) > limit:
        raise MethodError(kind="tooManyChanges")
    answer: JSON = {
        "oldQueryState": str(old_state),
        "newQueryState": str(new_state),
        "removed": removed,
        "added": added,
    }
    if args.get("calculateTotal"):
        answer["total"] = len(new_ids)
    return answer


# /set


class Refused(Exception):  # noqa: N818
    """Why a /set refused to create, update or destroy one object (RFC 8620, 5.3)."""

    def __init__(
        self,
        kind: str,
        properties: list[str] | None = None,
        description: str | None = None,
        existing_id: str | None = None,
    ) -> None:
        super().__init__(kind)
        self.kind: str = kind
        self.properties: list[str] | None = properties
        self.description: str | None = description
        self.existing_id: str | None = existing_id
        """The object a /copy would have made a second of, for alreadyExists."""

    def response(self) -> JSON:
        answer: JSON = {"type": self.kind}
        if self.properties is not None:
            answer["properties"] = self.properties
        if self.description is not None:
            answer["description"] = self.description
        if self.existing_id is not None:
            answer["existingId"] = self.existing_id
        return answer


@dataclass
class SetOutcome:
    """What a /set did, by object, to answer with."""

    created: JSON = field(default_factory=dict[str, Any])
    not_created: JSON = field(default_factory=dict[str, Any])
    updated: JSON = field(default_factory=dict[str, Any])
    not_updated: JSON = field(default_factory=dict[str, Any])
    destroyed: list[str] = field(default_factory=list[str])
    not_destroyed: JSON = field(default_factory=dict[str, Any])


def _begin_set(args: JSON, state: int, extra: Collection[str] = ()) -> None:
    """
    Refuse a /set with an unknown argument, or not in the state it expects.

    `extra` are the arguments the specification adds to the method. With
    `ifInState`, nothing is done unless the type is in that state (RFC 8620, 5.3).
    """
    _only(args, SET_ARGS | set(extra))
    expected = cast("object", args.get("ifInState"))
    if expected is not None and expected != str(state):
        raise MethodError(kind="stateMismatch")


def _created(value: object, created_ids: dict[str, str]) -> str:
    """Read an id, which "#" and a creation id stand for (RFC 8620, section 5.3)."""
    if not isinstance(value, str):
        return ""
    return created_ids.get(value[1:], "") if value.startswith("#") else value


def _patch(obj: JSON, patch: JSON, settable: Collection[str]) -> JSON:
    """
    Return `obj` with `patch`, a PatchObject (RFC 8620, section 5.3), applied.

    Each key is a path, from a property `settable` names; null removes what a
    path inside a property names.
    """
    patched = cast("JSON", _copy(obj))
    for path, value in patch.items():  # pyright: ignore[reportAny]
        parts = [p.replace("~1", "/").replace("~0", "~") for p in path.split("/")]
        if parts[0] not in settable:
            raise Refused(kind="invalidProperties", properties=[parts[0]])
        target = patched
        for part in parts[:-1]:
            inner = target.get(part)
            if not isinstance(inner, dict):
                # Naming the path, as Stalwart does
                raise Refused(kind="invalidPatch", properties=[path])
            target = cast("JSON", inner)
        if value is None and len(parts) > 1:
            if parts[-1] in target:
                del target[parts[-1]]
        else:
            target[parts[-1]] = value
    return patched


def _set_result(old_state: int, new_state: int, outcome: SetOutcome) -> JSON:
    """Answer a /set; each map or list null when empty (RFC 8620, section 5.3)."""
    return {
        "oldState": str(old_state),
        "newState": str(new_state),
        "created": outcome.created or None,
        "updated": outcome.updated or None,
        "destroyed": outcome.destroyed or None,
        "notCreated": outcome.not_created or None,
        "notUpdated": outcome.not_updated or None,
        "notDestroyed": outcome.not_destroyed or None,
    }


# Dates


def _parse_utc_date(text: str) -> dt.datetime:
    """Read a UTCDate, which must be in UTC, written Z (RFC 8620, 1.4)."""
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z", text):
        raise MethodError(kind="invalidArguments", description=f"Not a UTCDate: {text}")
    return dt.datetime.fromisoformat(text)
