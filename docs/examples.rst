Examples
========

Each example runs in a session started as in :doc:`usage`, with these imports:

.. code-block:: python

   import uuid

   from jmapy.orm import and_

   from jmapy.capability.contacts import (
       AddressBook,
       AddressBookRights,
       ContactCard,
       ContactsCapability
   )
   from jmapy.capability.contacts.jscontact import (
       Address,
       AddressComponent,
       AddressComponentKind,
       Anniversary,
       AnniversaryKind,
       CardKind,
       Context,
       EmailAddress,
       Media,
       MediaKind,
       Name,
       NameComponent,
       NameComponentKind,
       Note,
       Organization,
       PartialDate,
       Phone,
       PhoneFeature,
       Title,
       TitleKind
   )

Find the address books
----------------------

.. code-block:: python

   account_id = session.primary_account(ContactsCapability)
   assert account_id is not None
   response = await session.execute(
       AddressBook.get()
   )
   books = response.expect_first().list
   default = next(book for book in books if book.is_default)
   for book in books:
       print(book.name, "(default)" if book.is_default else "")

An account has a default address book, for a contact that is filed nowhere in
particular. The other examples put their contacts in ``default``.

Create an address book
----------------------

.. code-block:: python

   response = await session.execute(
       AddressBook.set(
           create={
               "work": AddressBook(
                   name="Work",
                   description="Colleagues and clients",
                   is_subscribed=True
               )
           }
       )
   )
   created = response.expect_first().created
   assert created is not None
   work_id = created["work"].id

Only the name is needed. ``is_subscribed`` says that the user wants to see the
address book, which not every server assumes of a new one.

Add contacts
------------

.. code-block:: python

   diego_uid = f"urn:uuid:{uuid.uuid4()}"
   frida_uid = f"urn:uuid:{uuid.uuid4()}"
   diego = ContactCard(
       address_book_ids={default.id: True},
       uid=diego_uid,
       name=Name(
           components=[
               NameComponent(kind=NameComponentKind.GIVEN, value="Diego"),
               NameComponent(kind=NameComponentKind.SURNAME, value="Rivera"),
               NameComponent(kind=NameComponentKind.SURNAME2, value="Barrientos")
           ],
           is_ordered=True
       ),
       organizations={
           "o1": Organization(name="ABC, Inc.")
       },
       titles={
           "t1": Title(
               name="Muralist",
               kind=TitleKind.ROLE,
               organization_id="o1"
           )
       },
       emails={
           "work": EmailAddress(
               address="diego@example.com",
               contexts={Context.WORK: True}
           )
       },
       phones={
           "mobile": Phone(
               number="tel:+1-555-555-5555",
               features={PhoneFeature.MOBILE: True}
           )
       },
       addresses={
           "home": Address(
               components=[
                   AddressComponent(kind=AddressComponentKind.NUMBER, value="54321"),
                   AddressComponent(kind=AddressComponentKind.SEPARATOR, value=" "),
                   AddressComponent(kind=AddressComponentKind.NAME, value="Oak St"),
                   AddressComponent(kind=AddressComponentKind.LOCALITY, value="Reston"),
                   AddressComponent(kind=AddressComponentKind.REGION, value="VA"),
                   AddressComponent(kind=AddressComponentKind.SEPARATOR, value=" "),
                   AddressComponent(kind=AddressComponentKind.POSTCODE, value="20190"),
                   AddressComponent(kind=AddressComponentKind.COUNTRY, value="USA")
               ],
               country_code="US",
               default_separator=", ",
               is_ordered=True,
               contexts={Context.PRIVATE: True}
           )
       },
       anniversaries={
           "birth": Anniversary(
               kind=AnniversaryKind.BIRTH,
               date=PartialDate(year=1886, month=12, day=8)
           )
       }
   )
   frida = ContactCard(
       address_book_ids={default.id: True, work_id: True},
       uid=frida_uid,
       name=Name(full="Frida Kahlo"),
       emails={
           "home": EmailAddress(address="frida@example.org")
       }
   )
   response = await session.execute(
       ContactCard.set(
           create={"diego": diego, "frida": frida}
       )
   )
   added = response.expect_first()
   assert added.created is not None
   diego_id = added.created["diego"].id
   frida_id = added.created["frida"].id
   state = added.new_state

The first card says a good deal and the second very little, and both are whole
cards: all a card needs is its address books, here with a ``uid`` to know it by
elsewhere. The address is "54321 Oak St, Reston, VA 20190, USA": its
components in the order to write them, joined by ``default_separator`` where
no separator component comes between two. A title names the organization it is
held in by that organization's id in the card. A card may be in several address
books, as the second is.

Find contacts
-------------

.. code-block:: python

   response = await session.execute(
       ContactCard.query(
           filter=and_(
               ContactCard.in_address_book(default.id),
               ContactCard.email_contains("example.com")
           )
       ).then(
           lambda found: ContactCard.get(
               found.ids,
               properties=[ContactCard.name, ContactCard.emails]
           )
       )
   )
   _, found = response.expect_all()
   for card in found.list:
       emails = card.emails or {}
       print(card.id, [email.address for email in emails.values()])

The query gives ids, and the ``get`` takes them from its result, so one request
fetches the matches. What a card doesn't have reads as None, as the emails of a
card without any would.

Change a contact
----------------

.. code-block:: python

   response = await session.execute(
       ContactCard.set(
           update={
               diego_id: {
                   ContactCard.emails["work"]["address"]: "diego.rivera@example.com",
                   ContactCard.emails["home"]: EmailAddress(
                       address="diego@example.net",
                       contexts={Context.PRIVATE: True}
                   ),
                   ContactCard.phones["mobile"]: None,
                   ContactCard.notes: {
                       "n1": Note(note="Met at the conference")
                   }
               }
           }
       )
   )
   assert response.expect_first().updated is not None

Each line of the patch changes one thing: a property of one email address,
another email address added, a phone removed, and the card's notes set. The
card had no notes, so the whole map is given: a patch can only go into a map
the card already has.

Read a contact, change it and send it back
------------------------------------------

.. code-block:: python

   response = await session.execute(
       ContactCard.get(
           [diego_id],
           properties=[ContactCard.addresses]
       )
   )
   addresses = response.expect_first().list[0].addresses
   assert addresses is not None
   addresses["home"].time_zone = "America/New_York"
   addresses["home"].coordinates = "geo:38.9586,-77.3570"
   response = await session.execute(
       ContactCard.set(
           update={
               diego_id: {
                   ContactCard.addresses: addresses
               }
           }
       )
   )
   assert response.expect_first().updated is not None

What was read can be changed and sent back as the property's new value. It goes
back as it came but for the change, with anything the server sent that the
classes don't declare.

Put contacts in a group
-----------------------

.. code-block:: python

   artists = ContactCard(
       address_book_ids={default.id: True},
       uid=f"urn:uuid:{uuid.uuid4()}",
       kind=CardKind.GROUP,
       name=Name(full="Artists"),
       members={diego_uid: True, frida_uid: True}
   )
   response = await session.execute(
       ContactCard.set(
           create={"artists": artists}
       ).then(
           ContactCard.query(
               filter=ContactCard.has_member(frida_uid)
           )
       )
   )
   made, groups = response.expect_all()
   assert made.created is not None
   artists_id = made.created["artists"].id

A group is a card of that kind, and its members are the uids of other cards,
not their ids, so a member may be in another account. ``has_member`` finds the
groups a card is in.

Give a contact a photo
----------------------

.. code-block:: python

   uploaded = await session.upload(
       picture,
       content_type="image/png"
   )
   response = await session.execute(
       ContactCard.set(
           update={
               frida_id: {
                   ContactCard.media: {
                       "photo": Media(
                           kind=MediaKind.PHOTO,
                           blob_id=uploaded.blob_id
                       )
                   }
               }
           }
       ).then(
           ContactCard.get(
               [frida_id],
               properties=[ContactCard.media]
           )
       )
   )
   _, got = response.expect_all()
   media = got.list[0].media
   assert media is not None
   photo = media["photo"]
   assert photo.blob_id is not None
   data = b"".join([block async for block in session.download(photo.blob_id)])

``picture`` is the bytes of an image. The upload gives a blob, and the card's
photo names it. The card read back has the blob to download the picture from,
which may not have the id that was sent, and its ``media_type``.

Share an address book
---------------------

.. code-block:: python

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
   assert response.expect_first().updated is not None

``colleague_id`` is the id of a principal, which jmapy's `sharing guide
<https://jmapy.github.io/jmapy/guide/sharing.html>`_ shows how to find. The
colleague may now read the address book's contacts and change them, and may not
share it further or delete it. The address book was shared with nobody, so this
sets all of ``share_with``. For one that is shared already,
``AddressBook.share_with[colleague_id]`` adds a principal to the others, or
with None takes one away.

Read what is shared with you
----------------------------

.. code-block:: python

   their_account_id = next(
       other_id
       for other_id, account in session.accounts.items()
       if not account.is_personal
       and ContactsCapability.URN in account.account_capabilities
   )
   response = await session.execute(
       AddressBook.get(
           account_id=their_account_id
       ).then(
           ContactCard.get(
               account_id=their_account_id
           )
       )
   )
   their_books, their_cards = response.expect_all()
   for book in their_books.list:
       print(book.name, "read and write" if book.my_rights.may_write else "read only")

An address book that someone shares with you is in their account, and you see
only the address books of it that they shared. ``my_rights`` says what you may
do with each.

Copy a contact from another account
-----------------------------------

.. code-block:: python

   response = await session.execute(
       ContactCard.copy(
           from_account_id=their_account_id,
           account_id=account_id,
           create={
               "copy": ContactCard(
                   id=their_cards.list[0].id,
                   address_book_ids={default.id: True}
               )
           }
       )
   )
   copied = response.expect_first().created
   assert copied is not None
   copy_id = copied["copy"].id

The card to create names the one to copy by its ``id``, and has the one thing
the copy can't share with the original: its address books, which are this
account's. The copy keeps the original's ``uid``, so a second copy is refused.

Move a contact to another address book
--------------------------------------

.. code-block:: python

   response = await session.execute(
       ContactCard.set(
           update={
               diego_id: {
                   ContactCard.address_book_ids[default.id]: None,
                   ContactCard.address_book_ids[work_id]: True
               }
           }
       )
   )
   assert response.expect_first().updated is not None

The address books of a card are a map by id, so a patch takes the card out of
one and puts it in another. Setting the whole of ``address_book_ids`` does the
same.

See what changed
----------------

.. code-block:: python

   response = await session.execute(
       ContactCard.changes(
           state
       ).then(
           lambda changed: ContactCard.get(
               changed.created,
               properties=[ContactCard.name, ContactCard.kind]
           )
       )
   )
   changes, new = response.expect_all()
   print(changes.created, changes.updated, changes.destroyed)
   state = changes.new_state

``state`` was the state of the account's contacts after the first two were
added. The server lists what was created, updated and destroyed since, and the
``get`` fetches the new ones. Keep ``new_state`` for the next time.

Make another address book the default
-------------------------------------

.. code-block:: python

   response = await session.execute(
       AddressBook.set(
           on_success_set_is_default=work_id
       )
   )
   changed = response.expect_first().updated
   assert changed is not None
   for book_id, book in changed.items():
       assert book is not None
       print(book_id, book.is_default)

The server sets ``is_default``, so this argument is how to ask. Both address
books changed, the new default and the old, and the answer has what each now
is.

Delete an address book
----------------------

.. code-block:: python

   response = await session.execute(
       AddressBook.set(
           destroy=[default.id]
       )
   )
   refused = response.expect_first().not_destroyed
   assert refused is not None
   print(refused[default.id].type)

The server refuses to destroy an address book that has contacts, with
``addressBookHasContents``, unless told what to do with them:

.. code-block:: python

   response = await session.execute(
       AddressBook.set(
           destroy=[default.id],
           on_destroy_remove_contents=True
       )
   )
   assert response.expect_first().destroyed == [default.id]

A contact that was only in that address book is destroyed with it. One that is
in another too, as the second contact is, stays there.
