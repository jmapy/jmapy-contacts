# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from typing import Self, final

from jmapy.orm import NullDictReference, NullReference, Reference

from .common import JSContactObject


@final
class PhoneFeature:
    """What a phone number is for: a `Phone`'s ``features`` (RFC 9553, 2.3.3)."""

    MOBILE = "mobile"
    VOICE = "voice"
    TEXT = "text"
    """Text messages (SMS)."""
    VIDEO = "video"
    MAIN_NUMBER = "main-number"
    """A main line, such as a switchboard's."""
    TEXTPHONE = "textphone"
    """A device for people with hearing or speech difficulties."""
    FAX = "fax"
    PAGER = "pager"


class EmailAddress(JSContactObject):
    """An email address to reach the entity at (RFC 9553, section 2.3.1)."""

    address: Reference[Self, str] = Reference(str)
    """The address alone, an addr-spec of RFC 5322: ``jqpublic@xyz.example.com``."""
    contexts: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Where to use it: see `.Context`."""
    pref: NullReference[Self, int] = NullReference(int, default=None)
    """Its place among the addresses, 1 to 100: the lowest is preferred."""
    label: NullReference[Self, str] = NullReference(str, default=None)
    """A label to show with it."""


class OnlineService(JSContactObject):
    """
    An account of the entity with an online service (RFC 9553, section 2.3.2).

    Such as a messaging or social media account. It has a `uri`, a `user` or
    both.
    """

    service: NullReference[Self, str] = NullReference(str, default=None)
    """The service or protocol, as it names itself: "Mastodon", "GitHub"."""
    uri: NullReference[Self, str] = NullReference(str, default=None)
    """What names the entity there, as a URI."""
    user: NullReference[Self, str] = NullReference(str, default=None)
    """The name the entity has there."""
    contexts: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Where to use it: see `.Context`."""
    pref: NullReference[Self, int] = NullReference(int, default=None)
    """Its place among the services, 1 to 100: the lowest is preferred."""
    label: NullReference[Self, str] = NullReference(str, default=None)
    """A label to show with it."""


class Phone(JSContactObject):
    """A phone number to reach the entity at (RFC 9553, section 2.3.3)."""

    number: Reference[Self, str] = Reference(str)
    """As a URI, such as ``tel:+1-555-555-5555;ext=5555``, or as free text."""
    features: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """What it can be used for: see `PhoneFeature`. None says nothing of it."""
    contexts: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Where to use it: see `.Context`."""
    pref: NullReference[Self, int] = NullReference(int, default=None)
    """Its place among the numbers, 1 to 100: the lowest is preferred."""
    label: NullReference[Self, str] = NullReference(str, default=None)
    """A label to show with it."""


class LanguagePref(JSContactObject):
    """A language to reach the entity in (RFC 9553, section 2.3.4)."""

    language: Reference[Self, str] = Reference(str)
    """A language tag of RFC 5646, such as ``en`` or ``fr-CA``."""
    contexts: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Where to use it: see `.Context`."""
    pref: NullReference[Self, int] = NullReference(int, default=None)
    """Its place among the languages, 1 to 100: the lowest is preferred."""
