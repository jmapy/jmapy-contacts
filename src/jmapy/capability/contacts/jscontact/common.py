# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from typing import Any, Self, final, override

from jmapy.orm import DataType, NullDictReference, NullReference, Reference


class JSContactObject(DataType):
    """
    An object of JSContact (RFC 9553): a contact card, or a part of one.

    Most of what an object can have is optional. A property the server left out
    reads as None, and one that is None isn't sent: JSContact has no null, a
    property is there or it isn't. So an object read from the server can be
    changed and sent back as it is.

    A property the class doesn't declare is kept on the object and sent back
    with it, as RFC 9553 asks for one an implementation doesn't know (section
    1.7.4): a server's own, such as ``example.com:customprop`` (section 1.8.1),
    or one the IANA registry gained since.
    """

    # An object may say what it is, and must only where that isn't implied by
    # where it is (RFC 9553, section 1.3.4): so it is read, and sent back if
    # it was there, but not sent for an object made here. The two types that
    # must say, the card and `Timestamp`, declare it again.
    data_type: NullReference[Self, str] = NullReference(
        str, attr_name="@type", init=False, default=None
    )
    """Its ``@type``, the name of its JSContact type, if the server sent it."""

    @override
    def to_dict(self) -> dict[str, Any]:
        return {
            name: value
            for name, value in super().to_dict().items()  # pyright: ignore[reportAny]
            if value is not None
        }


class Resource(JSContactObject):
    """
    Something of the entity's that a URI names (RFC 9553, section 1.4.4).

    The base of `.Calendar`, `.CryptoKey`, `.Directory`, `.Link` and `.Media`, which
    say what each `kind` of theirs is.
    """

    uri: Reference[Self, str] = Reference(str)
    """Where it is, or with the ``data:`` scheme what it is."""
    kind: NullReference[Self, str] = NullReference(str, default=None)
    media_type: NullReference[Self, str] = NullReference(str, default=None)
    """The media type of what the URI names, such as ``image/png``."""
    contexts: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Where to use it: see `Context`."""
    pref: NullReference[Self, int] = NullReference(int, default=None)
    """Its place among those of its type, 1 to 100: the lowest is preferred."""
    label: NullReference[Self, str] = NullReference(str, default=None)
    """A label to show with it."""


@final
class Context:
    """
    The contexts to use contact information in (RFC 9553, section 1.5.1).

    The keys of a ``contexts`` map, such as ``{Context.WORK: True}``. An address
    has two more (section 2.5.1.1). A server may know others.
    """

    PRIVATE = "private"
    WORK = "work"
    BILLING = "billing"
    """Of an `.Address`: to bill to."""
    DELIVERY = "delivery"
    """Of an `.Address`: to deliver to."""


@final
class PhoneticSystem:
    """The ways to write how a name or address is said (RFC 9553, section 1.5.4)."""

    IPA = "ipa"
    """The International Phonetic Alphabet."""
    JYUT = "jyut"
    """Jyutping, for Cantonese."""
    PINY = "piny"
    """Hanyu Pinyin, for Standard Mandarin."""
