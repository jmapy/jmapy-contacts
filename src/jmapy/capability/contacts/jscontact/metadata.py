# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from typing import Self, final

from jmapy.orm import NullDictReference

from .common import JSContactObject


@final
class CardKind:
    """What a card stands for: its ``kind`` (RFC 9553, section 2.1.4)."""

    INDIVIDUAL = "individual"
    """One person. What a card without a kind is."""
    GROUP = "group"
    """Several entities, the card's `members`."""
    ORG = "org"
    LOCATION = "location"
    DEVICE = "device"
    """Such as an appliance, a computer or a network element."""
    APPLICATION = "application"
    """A program, such as a server or a bot."""


@final
class RelationType:
    """
    How one card's entity is related to another's (RFC 9553, section 2.1.8).

    The keys of a `Relation`. They are the relation types of XFN and RFC 6350,
    section 6.6.6.
    """

    ACQUAINTANCE = "acquaintance"
    AGENT = "agent"
    CHILD = "child"
    CO_RESIDENT = "co-resident"
    CO_WORKER = "co-worker"
    COLLEAGUE = "colleague"
    CONTACT = "contact"
    CRUSH = "crush"
    DATE = "date"
    EMERGENCY = "emergency"
    FRIEND = "friend"
    KIN = "kin"
    ME = "me"
    MET = "met"
    MUSE = "muse"
    NEIGHBOR = "neighbor"
    PARENT = "parent"
    SIBLING = "sibling"
    SPOUSE = "spouse"
    SWEETHEART = "sweetheart"


class Relation(JSContactObject):
    """
    How a card is related to another (RFC 9553, section 2.1.8).

    A value of a card's `related_to`, whose key is the other card's uid.
    """

    relation: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """
    The kinds of relation, each a key with the value True: see `RelationType`.
    None or empty when the relation has no kind in particular.
    """
