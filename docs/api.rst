API reference
=============

The methods every data type gets from jmapy, such as ``get`` and ``changes``,
are in `jmapy's API reference
<https://jmapy.github.io/jmapy/api/requests.html>`_. This page has what
jmapy-contacts adds.

The capability
--------------

.. automodule:: jmapy.capability.contacts
   :members: ContactsCapability, ContactsAccountSettings, ContactsSessionSettings

AddressBook
-----------

.. automodule:: jmapy.capability.contacts.address_book
   :members:

ContactCard
-----------

.. automodule:: jmapy.capability.contacts.contact_card
   :members:

JSContact
---------

The objects of a card, as RFC 9553 defines them, by its sections. Each is
imported from ``jmapy.capability.contacts.jscontact``.

Common to all
~~~~~~~~~~~~~

.. automodule:: jmapy.capability.contacts.jscontact.common
   :members:

Metadata
~~~~~~~~

.. automodule:: jmapy.capability.contacts.jscontact.metadata
   :members:

Name and organization
~~~~~~~~~~~~~~~~~~~~~

.. automodule:: jmapy.capability.contacts.jscontact.names
   :members:

Contact
~~~~~~~

.. automodule:: jmapy.capability.contacts.jscontact.contact
   :members:

Calendaring and scheduling
~~~~~~~~~~~~~~~~~~~~~~~~~~

.. automodule:: jmapy.capability.contacts.jscontact.scheduling
   :members:

Addresses
~~~~~~~~~

.. automodule:: jmapy.capability.contacts.jscontact.addresses
   :members:

Resources
~~~~~~~~~

.. automodule:: jmapy.capability.contacts.jscontact.resources
   :members:

Additional
~~~~~~~~~~

.. automodule:: jmapy.capability.contacts.jscontact.additional
   :members:
