jmapy-contacts
==============

The JMAP Contacts capability (RFC 9610) for `jmapy
<https://jmapy.github.io/jmapy/>`_, the asyncio JMAP client. It adds two data
types: `.AddressBook`, a named collection of contacts, and `.ContactCard`, a
contact, which is a JSContact Card (RFC 9553) with every property and object
of it typed. They come with their methods, filters and models, typed like the
rest of jmapy.

.. warning::

   jmapy-contacts is in beta. It is written from the specifications, RFC 9610
   and RFC 9553. Its tests run it against an in-memory server that follows the
   RFCs, and it was tried against Stalwart as :ref:`on-stalwart` describes. But
   its authors don't use it in production, so it hasn't had the testing that
   real use gives. It is provided as is, with best-effort support, and its API
   may still change. If it misbehaves against your server, please open an
   `issue <https://github.com/jmapy/jmapy-contacts/issues>`_.

.. code-block:: python

   async with start_session(
       login,
       ContactsCapability
   ) as session:
       response = await session.execute(
           ContactCard.query(
               filter=ContactCard.name_contains("bloggs")
           ).then(
               lambda found: ContactCard.get(
                   found.ids,
                   properties=[ContactCard.name, ContactCard.emails]
               )
           )
       )
       _, cards = response.expect_all()
       for card in cards.list:
           print(card.name, card.emails)

That finds the contacts whose name has "bloggs" in it, and fetches the name and
the email addresses of each, in one request.

Install
-------

.. code-block:: console

   $ pip install jmapy-contacts

This installs jmapy too, and ``uv add jmapy-contacts`` works the same. It needs
Python 3.12 or later, and installs as ``jmapy.capability.contacts``.

.. toctree::
   :maxdepth: 2

   usage
   examples
   api

.. toctree::
   :caption: Other jmapy packages

   jmapy <https://jmapy.github.io/jmapy/>
   jmapy-mail <https://jmapy.github.io/jmapy-mail/>
   jmapy-submission <https://jmapy.github.io/jmapy-submission/>
   jmapy-vacationresponse <https://jmapy.github.io/jmapy-vacationresponse/>
   jmapy-mdn <https://jmapy.github.io/jmapy-mdn/>
   jmapy-quota <https://jmapy.github.io/jmapy-quota/>
   jmapy-sieve <https://jmapy.github.io/jmapy-sieve/>
   jmapy-stalwart <https://jmapy.github.io/jmapy-stalwart/>
