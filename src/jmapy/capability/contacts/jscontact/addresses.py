# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from typing import Self, final

from jmapy.orm import (
    NullDictReference,
    NullListReference,
    NullReference,
    Reference,
)

from .common import JSContactObject


@final
class AddressComponentKind:
    """The parts of an address: an `AddressComponent`'s ``kind`` (RFC 9553, 2.5.1.2)."""

    ROOM = "room"
    """A room or suite."""
    APARTMENT = "apartment"
    """An apartment, unit or box number."""
    FLOOR = "floor"
    BUILDING = "building"
    NUMBER = "number"
    """The street number, which need not be a number: "123 1/2", "N6W23001"."""
    NAME = "name"
    """The street's name."""
    BLOCK = "block"
    SUBDISTRICT = "subdistrict"
    """A ward or other part of a district."""
    DISTRICT = "district"
    LOCALITY = "locality"
    """The city, town, village or post town."""
    REGION = "region"
    """The province, state, prefecture, county or canton."""
    POSTCODE = "postcode"
    COUNTRY = "country"
    """The country's name. Its code is the address's `country_code`."""
    DIRECTION = "direction"
    """A cardinal direction or quadrant, such as "north"."""
    LANDMARK = "landmark"
    """A well-known place that stands for the street name and number."""
    POST_OFFICE_BOX = "postOfficeBox"
    SEPARATOR = "separator"
    """What to put between two other components, in an ordered address only."""


class AddressComponent(JSContactObject):
    """A part of an address, such as the locality (RFC 9553, section 2.5.1.2)."""

    value: Reference[Self, str] = Reference(str)
    kind: Reference[Self, str] = Reference(str)
    """Which part of the address it is: see `AddressComponentKind`."""
    phonetic: NullReference[Self, str] = NullReference(str, default=None)
    """How to say it, in the script or system the `Address` says."""


class Address(JSContactObject):
    """
    A postal address or a place (RFC 9553, section 2.5.1.1).

    Of the entity, in a card's `addresses`, or where an `.Anniversary` took
    place. The components should be in the order that reads as the full
    address, and `is_ordered` then must be True.
    """

    components: NullListReference[Self, AddressComponent] = NullListReference(
        AddressComponent, default=None
    )
    is_ordered: NullReference[Self, bool] = NullReference(bool, default=None)
    """
    Whether the components are in the order of the full address. None means
    False. Only an ordered address may have separators.
    """
    country_code: NullReference[Self, str] = NullReference(str, default=None)
    """The country's two-letter code of ISO 3166-1, such as ``US``."""
    coordinates: NullReference[Self, str] = NullReference(str, default=None)
    """Where it is, as a ``geo:`` URI (RFC 5870)."""
    time_zone: NullReference[Self, str] = NullReference(str, default=None)
    """The time zone it is in, by its name in the IANA database."""
    contexts: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Where to use it: see `.Context`, which has two for addresses alone."""
    full: NullReference[Self, str] = NullReference(str, default=None)
    """The whole address as one string."""
    default_separator: NullReference[Self, str] = NullReference(str, default=None)
    """What to put between two components that have no separator of their own."""
    pref: NullReference[Self, int] = NullReference(int, default=None)
    """Its place among the addresses, 1 to 100: the lowest is preferred."""
    phonetic_script: NullReference[Self, str] = NullReference(str, default=None)
    """The script of the components' `phonetic`, a subtag of RFC 5646."""
    phonetic_system: NullReference[Self, str] = NullReference(str, default=None)
    """The system of the components' `phonetic`: see `.PhoneticSystem`."""
