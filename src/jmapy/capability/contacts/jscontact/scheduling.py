# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from typing import Self, final

from jmapy.orm import NullDictReference, NullReference, Reference

from .common import JSContactObject, Resource


@final
class CalendarKind:
    """What a `Calendar` is: its ``kind`` (RFC 9553, section 2.4.1)."""

    CALENDAR = "calendar"
    """A calendar of entries, such as events or tasks."""
    FREE_BUSY = "freeBusy"
    """Where to look up when the entity is free or busy."""


class Calendar(Resource):
    """A calendar of the entity's (RFC 9553, section 2.4.1)."""

    kind: Reference[Self, str] = Reference(str)  # pyright: ignore[reportIncompatibleVariableOverride]
    """What it is: see `CalendarKind`."""


class SchedulingAddress(JSContactObject):
    """Where to send the entity an invitation to an event (RFC 9553, section 2.4.2)."""

    uri: Reference[Self, str] = Reference(str)
    """The address as a URI, such as ``mailto:janedoe@example.com``."""
    contexts: NullDictReference[Self, str, bool] = NullDictReference(
        str, bool, default=None
    )
    """Where to use it: see `.Context`."""
    pref: NullReference[Self, int] = NullReference(int, default=None)
    """Its place among the addresses, 1 to 100: the lowest is preferred."""
    label: NullReference[Self, str] = NullReference(str, default=None)
    """A label to show with it."""
