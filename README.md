# jmapy-contacts

> **Beta.** jmapy-contacts is written from the specifications, RFC 9610 and RFC
> 9553. Its tests run it against an in-memory server that follows the RFCs, and
> it was tried against Stalwart as the
> [documentation](https://jmapy.github.io/jmapy-contacts/usage.html#on-stalwart)
> describes. But its authors don't use it in production, so it hasn't had the
> testing that real use gives. It is provided as is, with best-effort support,
> and its API may still change. If it misbehaves against your server, please
> open an [issue](https://github.com/jmapy/jmapy-contacts/issues).

The JMAP Contacts capability (RFC 9610) for
[jmapy](https://github.com/jmapy/jmapy), the asyncio JMAP client. Pass
`ContactsCapability` to `start_session`, and a session's requests can use an
account's address books and the contacts in them, with the `AddressBook` and
`ContactCard` data types:

 - Every method of RFC 9610: `AddressBook/get`, `/changes` and `/set`, with
   what the RFC adds to it for choosing the default address book and for
   destroying one that still has contacts; and `ContactCard/get`, `/changes`,
   `/query`, `/queryChanges`, `/set` and `/copy`.
 - The whole of JSContact (RFC 9553), typed. A contact is a JSContact Card, and
   each of its properties and objects is a class: `Name`, `EmailAddress`,
   `Phone`, `Address`, `Anniversary` and the rest, with the registered values
   of each enumeration as constants. What a server sends that the classes
   don't know, such as a vendor's property, is kept and sent back.
 - Every filter condition as a class method, such as
   `ContactCard.name_contains("joe")` and `ContactCard.in_address_book(id)`,
   and the sorts by a part of the name.

It installs under the `jmapy.capability` namespace, as
`jmapy.capability.contacts`.

## Quick Example

```py
import asyncio
import uuid

from jmapy.auth import BasicLogin
from jmapy.session import start_session

from jmapy.capability.contacts import AddressBook, ContactCard, ContactsCapability
from jmapy.capability.contacts.jscontact import (
    EmailAddress,
    Name,
    NameComponent,
    NameComponentKind,
    Phone
)


async def main() -> None:
    login = BasicLogin("me@example.com", "secret")
    async with start_session(
        login,
        ContactsCapability
    ) as session:
        response = await session.execute(
            AddressBook.get()
        )
        books = response.expect_first().list
        book = next(book for book in books if book.is_default)

        joe = ContactCard(
            address_book_ids={book.id: True},
            uid=f"urn:uuid:{uuid.uuid4()}",
            name=Name(
                components=[
                    NameComponent(kind=NameComponentKind.GIVEN, value="Joe"),
                    NameComponent(kind=NameComponentKind.SURNAME, value="Bloggs")
                ],
                is_ordered=True
            ),
            emails={
                "e1": EmailAddress(address="joe.bloggs@example.com")
            },
            phones={
                "p1": Phone(number="tel:+1-555-555-5555")
            }
        )
        response = await session.execute(
            ContactCard.set(
                create={"joe": joe}
            ).then(
                ContactCard.query(
                    filter=ContactCard.email_contains("example.com")
                )
            ).then(
                lambda found: ContactCard.get(
                    found.ids,
                    properties=[ContactCard.name, ContactCard.emails]
                )
            )
        )
        _, _, cards = response.expect_all()
        for card in cards.list:
            parts = card.name.components if card.name else None
            emails = card.emails or {}
            print(
                " ".join(part.value for part in parts or []),
                *(email.address for email in emails.values())
            )


asyncio.run(main())
```

`AddressBook.get()` fetches the account's address books, and one of them is the
default, where a new contact goes unless the user chooses another. A
`ContactCard` is in one address book or more, which `address_book_ids` names,
and has a `uid` that stays the same wherever the contact is copied. Everything
else is optional. A name is made of components, each of a kind, so that a
program can sort by surname or greet by given name; and the emails, phones and
most other properties are maps, by ids the client chooses, so that a later
change can name one entry. The one request then creates the contact, asks which
contacts have an email address at `example.com`, and fetches the name and the
emails of those, each call using the result of the one before.

jmapy's [documentation](https://jmapy.github.io/jmapy/) explains sessions,
logins and requests.

## Installation

```sh
pip install jmapy-contacts
```

This installs jmapy too. jmapy-contacts needs Python 3.12 or later. It is pure
Python, so the same wheel installs on every platform.

## Documentation

The documentation is at <https://jmapy.github.io/jmapy-contacts/>: how to use it with
jmapy, examples of common operations, and the API reference.

## License

jmapy-contacts is released under the
[MIT License](https://github.com/jmapy/jmapy-contacts/blob/main/LICENSE).
Copyright (c) 2026 Nathan Zilora.

## Contributing

Bug reports and pull requests are welcome: open an
[issue](https://github.com/jmapy/jmapy-contacts/issues) or a
[pull request](https://github.com/jmapy/jmapy-contacts/pulls) on GitHub. A pull
request needs CI to pass, which includes every test at 100% line and branch
coverage, so a change comes with tests for what it adds.

### Setting up

The easiest way is the Nix flake, which takes Python from nixpkgs at the
version in `.python-version` and builds every dependency from `uv.lock`. With
direnv, run `direnv allow` once; without it, use `nix develop`. The dev shell
provides Python, uv and nixfmt, runs `uv sync` if there is no `.venv` yet, and
points git at `.githooks`. Its pre-commit hook runs `nix fmt`, the ruff,
basedpyright and docs checks and the tests, and stages the fixes.

```sh
nix flake check   # sandboxed: every test with 100% coverage, ruff, basedpyright, the docs
nix fmt           # ruff's safe fixes and formatting, nixfmt
nix build         # Python with the library installed, in ./result
nix build .#dist  # the wheel and sdist, in ./result
nix flake update  # upgrade the flake inputs; `uv sync --upgrade` for Python packages
```

Nix only sees files tracked by git, so `git add` new files before running these.

Without Nix, uv is enough: `uv sync` installs the dependencies from `uv.lock`.

```sh
uv run pytest --cov     # the tests, in parallel, with the coverage report
uv run ruff check .     # lint, and `uv run ruff format .` to format
uv run basedpyright     # type-check
uv run --group docs sphinx-build -W docs docs/_build   # the docs
```

The tests never reach a real server. `tests/fakes.py` has an in-memory JMAP
server that keeps the address books and contacts of two accounts, the user's
own and one shared with them, and answers every method of RFC 9610, checking
each card against the properties and types of RFC 9553. Where the RFCs leave a
choice, it does as Stalwart 1.3 was seen to do. The scenario tests in
`tests/test_address_book_scenarios.py` and
`tests/test_contact_card_scenarios.py` run it on 127.0.0.1 and drive it through
a real jmapy session, so the requests go over HTTP and their answers come back
through this library's models. `tests/test_specification.py` has every example
the two RFCs print. The other test files check the arguments each method sends
and the models that read the answers. `uv run pytest -n0` runs them in one
process, for a debugger.

### CI and releases

GitHub Actions runs `.github/workflows/ci.yml` for every pull request and every
push. It runs Build (`build.yml`), which makes the sdist and the wheel, then
Test (`test.yml`), which runs ruff, basedpyright and every test at 100%
coverage, builds the docs, and installs the wheel on its own under each
supported Python to run the suite against it. jmapy-contacts is pure Python, so the
one wheel is for every platform. A push to `main` also deploys the docs to
GitHub Pages.

To release, bump `version` in `pyproject.toml`, merge it to `main`, and push a
tag of the same version, such as `1.0.1`, on that commit. CI then builds and
tests it again, checks that the tag is the version and is on `main`, and
publishes the sdist and the wheel to PyPI through trusted publishing.
