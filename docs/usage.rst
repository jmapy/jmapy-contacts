Using it with jmapy
===================

jmapy-contacts adds only its own data types. The rest is jmapy's: logins,
sessions, method chains and result references, paging and push. If you are new
to jmapy, its `quickstart <https://jmapy.github.io/jmapy/guide/quickstart.html>`_
explains those. This page covers what jmapy-contacts adds.

Starting a session
------------------

Pass `.ContactsCapability` to ``start_session``. A request about an address
book or a contact then names the capability in its ``using`` by itself.

.. code-block:: python

   import asyncio

   from jmapy.auth import BasicLogin
   from jmapy.session import start_session

   from jmapy.capability.contacts import AddressBook, ContactsCapability


   async def main() -> None:
       login = BasicLogin("me@example.com", "secret")
       async with start_session(
           login,
           ContactsCapability
       ) as session:
           response = await session.execute(
               AddressBook.get()
           )
           for book in response.expect_first().list:
               print(book.name, "(default)" if book.is_default else "")


   asyncio.run(main())

What an account allows is in its `.ContactsAccountSettings`: how many address
books one contact may be in, or None for no limit, and whether the user may
create address books in it.

.. code-block:: python

   account_id = session.primary_account(ContactsCapability)
   assert account_id is not None
   limits = session.capability(ContactsCapability).account_settings(account_id)
   print(limits.max_address_books_per_card)
   print(limits.may_create_address_book)

The data types
--------------

Each data type is a class with a class method for each of its JMAP methods:

.. list-table::
   :header-rows: 1

   * - Type
     - Methods
   * - `.AddressBook`
     - ``get``, ``changes``, ``set``
   * - `.ContactCard`
     - ``get``, ``changes``, ``query``, ``query_changes``, ``set``, ``copy``

A method returns a method chain, which ``.then`` adds calls to and
``session.execute`` sends, as for any jmapy type. The properties are class
attributes in snake_case, such as ``AddressBook.sort_order`` and
``ContactCard.address_book_ids``.

A contact is a JSContact Card, the format of RFC 9553, and what it holds are
JSContact's objects: a `.Name`, each `.EmailAddress`, each `.Phone` and so on.
They are in ``jmapy.capability.contacts.jscontact``, and :ref:`what-a-card-holds`
lists them.

Address books
-------------

Every contact is in an address book, and may be in several. An account has a
default one, whose ``is_default`` is true, for a contact that the user files
nowhere in particular. A new `.AddressBook` needs only a name:

.. code-block:: python

   from jmapy.capability.contacts import AddressBook

   response = await session.execute(
       AddressBook.set(
           create={
               "work": AddressBook(
                   name="Work",
                   description="Colleagues and clients",
                   sort_order=1,
                   is_subscribed=True
               )
           }
       )
   )
   created = response.expect_first().created
   assert created is not None
   work_id = created["work"].id

``is_subscribed`` says whether the user wants to see the address book, and is
each user's own, whoever the address book belongs to. Say it when creating one:
RFC 9610 has a user's new address book subscribed by default, and Stalwart
doesn't.

The server sets ``is_default``, so no update can. `.AddressBook.set` takes
``on_success_set_is_default`` instead: the id of the address book to make the
default once the call's other changes succeed, or the creation id of one the
call creates, after a ``#``. The address books whose ``is_default`` changed come
back in ``updated``.

.. code-block:: python

   response = await session.execute(
       AddressBook.set(
           on_success_set_is_default=work_id
       )
   )

A server refuses to destroy an address book that has contacts, with
``addressBookHasContents``, unless the call says ``on_destroy_remove_contents``.
A contact in it is then destroyed with it, if it is in no other address book,
and otherwise only taken out of it.

.. code-block:: python

   response = await session.execute(
       AddressBook.set(
           destroy=[work_id],
           on_destroy_remove_contents=True
       )
   )

Adding a contact
----------------

A new `.ContactCard` must say which address books it is in: each id, with the
value True. RFC 9553 also requires a ``uid``, which names the contact wherever
a copy of it goes, and no two contacts of an account may have the same. A
``urn:uuid:`` is the usual one. A server may make one up for a contact sent
without: Stalwart 1.3 does, and 0.16 keeps the contact without.

.. code-block:: python

   import uuid

   from jmapy.capability.contacts import ContactCard
   from jmapy.capability.contacts.jscontact import (
       Context,
       EmailAddress,
       Name,
       NameComponent,
       NameComponentKind,
       Phone,
       PhoneFeature
   )

   joe = ContactCard(
       address_book_ids={book_id: True},
       uid=f"urn:uuid:{uuid.uuid4()}",
       name=Name(
           components=[
               NameComponent(kind=NameComponentKind.GIVEN, value="Joe"),
               NameComponent(kind=NameComponentKind.SURNAME, value="Bloggs")
           ],
           is_ordered=True
       ),
       emails={
           "work": EmailAddress(
               address="joe.bloggs@example.com",
               contexts={Context.WORK: True}
           )
       },
       phones={
           "mobile": Phone(
               number="tel:+1-555-555-5555",
               features={PhoneFeature.MOBILE: True, PhoneFeature.VOICE: True}
           )
       }
   )
   response = await session.execute(
       ContactCard.set(
           create={"joe": joe}
       )
   )
   created = response.expect_first().created
   assert created is not None
   joe_id = created["joe"].id

Everything but the address books is optional. Only what the constructor was
given is sent, along with the two things every Card says of itself: that it is
a ``Card``, and of version ``1.0`` of JSContact.

A name is made of components, each of a kind, with ``is_ordered`` true when
their order is the order to write them in. ``Name(full="Joe Bloggs")`` is the
other way to give a name, for when the parts aren't known.

Most properties are maps: ``emails``, ``phones``, ``addresses`` and the like
hold their objects by ids. The client chooses the ids, which need only differ
within the map, and a later change names an entry by its id.

.. _what-a-card-holds:

What a card holds
-----------------

The properties of a `.ContactCard`, after ``id`` and ``address_book_ids``, are
those of RFC 9553, section 2:

.. list-table::
   :header-rows: 1

   * - Property
     - Holds
   * - ``uid``, ``kind``, ``language``, ``prod_id``, ``created``, ``updated``
     - What the card is: see `.CardKind` for the kinds
   * - ``members``
     - The uids of the cards in a group, each with the value True
   * - ``related_to``
     - A `.Relation` for each related card, by its uid
   * - ``name``
     - A `.Name`, made of `.NameComponent` objects
   * - ``nicknames``, ``organizations``, ``titles``
     - `.Nickname`, `.Organization` (with each `.OrgUnit`), `.Title`
   * - ``speak_to_as``
     - A `.SpeakToAs`: the grammatical gender and the `.Pronouns` to use
   * - ``emails``, ``phones``, ``online_services``
     - `.EmailAddress`, `.Phone`, `.OnlineService`
   * - ``preferred_languages``
     - `.LanguagePref`
   * - ``calendars``, ``scheduling_addresses``
     - `.Calendar`, `.SchedulingAddress`
   * - ``addresses``
     - `.Address`, made of `.AddressComponent` objects
   * - ``crypto_keys``, ``directories``, ``links``, ``media``
     - `.CryptoKey`, `.Directory`, `.Link`, `.Media`: each a resource at a URI
   * - ``anniversaries``
     - `.Anniversary`, whose date is a `.PartialDate` or a `.Timestamp`
   * - ``notes``, ``personal_info``
     - `.Note` (with its `.Author`), `.PersonalInfo`
   * - ``keywords``
     - The card's tags, each with the value True
   * - ``localizations``
     - The card in other languages: for each language tag, a patch of what
       differs, as plain JSON

JSContact has no null: a card has a property or it doesn't. So what a card or
an object doesn't have reads as None, and None is never sent. Where RFC 9553
gives a property a default, None means that default: a card with no ``kind`` is
an individual.

The values of ``kind``, ``contexts``, ``features`` and the other enumerations
are strings, since a registry or a vendor may add to them, and the ones RFC
9553 defines are constants: `.CardKind`, `.Context`, `.PhoneFeature`,
`.NameComponentKind`, `.AddressComponentKind` and so on.

A server may send what these classes don't declare: a property registered
since, or a vendor's, such as ``example.com:customprop``. A card read from the
server keeps it, and ``to_dict()`` gives it back. A patch can set one by its
name, as a string.

Changing a contact
------------------

An update is a patch, as for any jmapy type: each property to change, with its
new value. Because a card's properties are maps of objects, a patch can go
inside one. ``ContactCard.emails["work"]`` names one entry of the map, and
``ContactCard.emails["work"]["address"]`` one property of that entry. None
removes what a path names.

.. code-block:: python

   response = await session.execute(
       ContactCard.set(
           update={
               joe_id: {
                   ContactCard.emails["work"]["address"]: "joe@example.net",
                   ContactCard.emails["home"]: EmailAddress(
                       address="joe.bloggs@example.org",
                       contexts={Context.PRIVATE: True}
                   ),
                   ContactCard.phones["mobile"]: None
               }
           }
       )
   )

A path must exist but for its last part (RFC 8620, section 5.3). So an entry
can be put into a map the card has, and not into one it doesn't have yet: the
server answers ``invalidPatch``. For a first entry, set the whole map,
``ContactCard.notes: {"n1": Note(note="Likes chess")}``. To move a contact to
another address book, patch ``ContactCard.address_book_ids``, in which the id
of each address book is a key.

Groups
------

A card whose ``kind`` is ``CardKind.GROUP`` is a group, and its ``members`` are
the uids of the cards in it. A member needn't be in the same address book, or
in the account at all.

.. code-block:: python

   from jmapy.capability.contacts.jscontact import CardKind

   family = ContactCard(
       address_book_ids={book_id: True},
       uid=f"urn:uuid:{uuid.uuid4()}",
       kind=CardKind.GROUP,
       name=Name(full="The Bloggs family"),
       members={joe_uid: True, jane_uid: True}
   )

``ContactCard.has_member(uid)`` finds the groups a card is in, and
``ContactCard.kind == CardKind.GROUP`` every group.

Pictures
--------

A `.Media` is a photo, a logo or a sound, at a ``uri``. RFC 9610 lets a client
give a ``blob_id`` in its place: upload the file, as jmapy's `blobs
<https://jmapy.github.io/jmapy/guide/blobs.html>`_ guide describes, and name
the blob. The server must refuse a photo that isn't an image.

.. code-block:: python

   from jmapy.capability.contacts.jscontact import Media, MediaKind

   uploaded = await session.upload(
       picture,
       content_type="image/png"
   )
   response = await session.execute(
       ContactCard.set(
           update={
               joe_id: {
                   ContactCard.media: {
                       "photo": Media(
                           kind=MediaKind.PHOTO,
                           blob_id=uploaded.blob_id
                       )
                   }
               }
           }
       )
   )

A card read back has the picture's ``blob_id``, which ``session.download``
fetches. It may not be the one that was sent, so read it from the card.

Sharing an address book
-----------------------

``share_with`` gives other users rights to an address book: a map from the id
of each principal (RFC 9670) to its `.AddressBookRights`. jmapy's `sharing
<https://jmapy.github.io/jmapy/guide/sharing.html>`_ guide shows how to find a
principal's id.

.. code-block:: python

   from jmapy.capability.contacts import AddressBookRights

   response = await session.execute(
       AddressBook.set(
           update={
               work_id: {
                   AddressBook.share_with: {
                       colleague_id: AddressBookRights(
                           may_read=True,
                           may_write=True,
                           may_share=False,
                           may_delete=False
                       )
                   }
               }
           }
       )
   )

That sets everyone the address book is shared with, as is needed for one that
was shared with nobody. For one that is shared already, a patch of
``AddressBook.share_with[colleague_id]`` adds or changes one principal's
rights and leaves the others, and with None in place of the rights it stops
sharing with that principal.

An address book shared with you is in its owner's account, which
``session.accounts`` lists, and every method takes an ``account_id``.
``my_rights`` says what you may do there: read the contacts, write them, share
the address book further, or delete it.

.. code-block:: python

   for account_id, account in session.accounts.items():
       if ContactsCapability.URN in account.account_capabilities:
           response = await session.execute(
               AddressBook.get(
                   account_id=account_id
               )
           )
           for book in response.expect_first().list:
               print(account.name, book.name, book.my_rights.may_write)

``ContactCard.copy`` copies contacts from one account to another, as RFC 8620's
``/copy`` does. Each card to create names the card to copy by its ``id``, and
says only what the copy has in place of the original's: its address books,
which are the other account's.

.. code-block:: python

   response = await session.execute(
       ContactCard.copy(
           from_account_id=their_account_id,
           account_id=account_id,
           create={
               "copy": ContactCard(
                   id=their_card_id,
                   address_book_ids={book_id: True}
               )
           }
       )
   )

With ``on_success_destroy_original=True`` it moves them: the server destroys
each original once it is copied, and
``response.implicit(SetResponse[ContactCard])`` reads the answer of the
``ContactCard/set`` that did.

Filters and sorting
-------------------

RFC 9610's filter conditions are class methods of `.ContactCard`. Each of these
matches the cards in which some text is found:

.. list-table::
   :header-rows: 1

   * - Condition
     - Looks in
   * - ``text_contains``
     - Any of the text of the card
   * - ``name_contains``
     - The name: its components, or its ``full``
   * - ``given_name_contains``, ``surname_contains``, ``surname2_contains``
     - The name's components of that kind
   * - ``nickname_contains``
     - The nicknames
   * - ``organization_contains``
     - The names of the organizations
   * - ``email_contains``, ``phone_contains``
     - The email addresses, the phone numbers, and the ``label`` of each
   * - ``online_service_contains``
     - The ``service``, ``uri``, ``user`` or ``label`` of the online services
   * - ``address_contains``
     - The addresses: their components, or their ``full``
   * - ``note_contains``
     - The notes

The others are ``in_address_book(id)``; ``has_member(uid)``, for groups;
``created_before``, ``created_after``, ``updated_before`` and
``updated_after``, which take a timezone-aware datetime; and
``ContactCard.uid == uid`` and ``ContactCard.kind == kind``, which match the
whole value. ``and_``, ``or_`` and ``not_`` from ``jmapy.orm`` combine them.

How text matches is the server's to decide. RFC 9610 asks that it ignore case,
that each word of the text be found somewhere, and that words in quotes be
found together.

.. code-block:: python

   from jmapy.orm import and_

   response = await session.execute(
       ContactCard.query(
           filter=and_(
               ContactCard.in_address_book(work_id),
               ContactCard.organization_contains("acme")
           ),
           sort=[ContactCard.by_surname(), ContactCard.by_given_name()],
           limit=50
       )
   )

A query sorts by ``ContactCard.created`` or ``ContactCard.updated``, which
every server has. The three sorts by a part of the name aren't properties, so
they are class methods: ``by_given_name()``, ``by_surname()`` and
``by_surname2()``, each taking ``is_ascending`` and ``collation``. A server
that lacks one answers ``unsupportedSort``.

When the server refuses
-----------------------

When the server refuses a ``set`` or a ``copy`` for one object,
``not_created``, ``not_updated`` or ``not_destroyed`` gives the reason, by id,
as a SetError. Its ``type`` is one of RFC 8620's, or the one RFC 9610 adds:

.. list-table::
   :header-rows: 1

   * - Type
     - When
   * - ``addressBookHasContents``
     - The address book to destroy has contacts, and the call didn't say
       ``on_destroy_remove_contents``.
   * - ``invalidProperties``
     - Its ``properties`` name what is wrong: an address book's ``name`` that
       is empty or longer than 255 octets; a card's ``addressBookIds`` that is
       empty, names an address book the account doesn't have or more of them
       than it allows; a ``uid`` another card of the account has; a property
       that isn't JSContact's, or a value of the wrong type.
   * - ``invalidPatch``
     - A path of an update goes through something the card doesn't have.
   * - ``forbidden``
     - The user hasn't the right: to write in an address book shared with
       them, to change its ``share_with`` without ``may_share``, or to give a
       right they don't have themselves.
   * - ``alreadyExists``
     - The account already has the card a ``copy`` would create. Its
       ``existing_id`` is that card's id.

A whole call fails with a method error, which ``expect_first`` raises as
``JMAPYMethodError``: ``unsupportedFilter`` and ``unsupportedSort`` from a
query, ``cannotCalculateChanges`` from ``changes`` or ``query_changes``, and
``stateMismatch`` when ``if_in_state`` isn't the state any more.

Keeping up with changes
-----------------------

``session.state_changes(ContactCard)`` tells you when contacts change, on any
device; then ``ContactCard.changes(state)`` says which were created, updated
and destroyed since the state you last saw, and ``AddressBook.changes`` does
the same for address books. ``ContactCard.query_changes`` says how the result
of a query changed. A repository does this for you:
``await session.add_repo(ContactCard)`` keeps a copy of every contact, up to
date. jmapy's guides to `push <https://jmapy.github.io/jmapy/guide/push.html>`_
and `repositories <https://jmapy.github.io/jmapy/guide/repositories.html>`_
have the details.

.. _on-stalwart:

On Stalwart
-----------

jmapy-contacts was run against Stalwart 1.3.0 and 0.16.27. Every method works
on 1.3. Both differ from the RFCs in these ways:

- **A new address book is not subscribed to** unless the create says
  ``is_subscribed=True``. An address book shared with nobody has a
  ``share_with`` of None on 1.3 and of ``{}`` on 0.16.
- **Stalwart keeps a card as a vCard**, and gives it back in its own words. It
  adds ``name.full`` to a name given as components, drops ``list_as`` from a
  `.Directory`, and rewrites ``localizations``: language tags come back in
  lower case, a localized object as patches of its parts, and some are lost.
  It sets neither ``created`` nor ``updated``.
- **It refuses what it can't keep.** A vendor's property, such as
  ``example.com:customprop``, is answered with ``invalidProperties``, though
  RFC 9553 has a server keep one. So is a change to a card's ``uid``.
- **It accepts what the RFCs forbid**: ``members`` on a card that isn't a
  group, a ``version`` other than ``1.0``, and a photo that isn't an image.
- **A patch into a map the card lacks** is ``invalidPatch`` on 1.3, and
  ``invalidProperties`` on 0.16.
- **The filters differ from RFC 9610 in places.** The date conditions compare
  when Stalwart stored the card, not the card's own ``created`` and
  ``updated``. ``text_contains`` matches whole words, and not in every
  property: it finds none in a title. ``email_contains`` looks at the address
  and not the label, and ``online_service_contains`` at the ``user`` and the
  ``uri``, not the ``service``. On 0.16, ``name_contains`` doesn't look at
  ``name.full``, and ``ContactCard.kind == kind`` matches nothing.
- **A query sorts by** ``created`` **and** ``updated`` **only.** The sorts by a
  part of the name are answered with ``unsupportedSort``.
- **A state it never gave** is taken for the first: ``ContactCard.changes``
  then lists every card as created, where RFC 8620 has
  ``cannotCalculateChanges``.
- **A copy of a card the account already has** is refused with
  ``invalidProperties``, of ``uid``, not with ``alreadyExists``.

And 0.16 lacks some of what 1.3 has:

- It makes up no ``uid`` for a card created without one, and keeps the card
  without.
- It has no pictures by blob: a `.Media` with a ``blob_id`` is refused in an
  update, and dropped from a create.
- ``ContactCard.copy`` answers ``notFound`` for every card.
- ``on_success_set_is_default`` changes the default, and the answer doesn't
  report it; and with a creation id it leaves the account with no default.
- A ``#`` and a creation id in ``address_book_ids`` isn't understood, so
  create the address book in an earlier request.
- It has no limit on the address books a card may be in:
  ``max_address_books_per_card`` is None, and 10 on 1.3.

Both advertise ``urn:ietf:params:jmap:contacts:parse``, for a
``ContactCard/parse`` that an Internet-Draft describes. jmapy-contacts doesn't
have it.
