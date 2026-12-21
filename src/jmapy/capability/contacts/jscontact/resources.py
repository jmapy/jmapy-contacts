# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

from typing import Self, final

from jmapy.models import ID
from jmapy.orm import NullReference, Reference

from .common import Resource


@final
class DirectoryKind:
    """What a `Directory` is: its ``kind`` (RFC 9553, section 2.6.2)."""

    DIRECTORY = "directory"
    """A directory service the entity is part of, such as a company's."""
    ENTRY = "entry"
    """The entity's own entry in a directory."""


@final
class LinkKind:
    """What a `Link` is: its ``kind`` (RFC 9553, section 2.6.3)."""

    CONTACT = "contact"
    """A way to reach the entity, such as a web form."""


@final
class MediaKind:
    """What a `Media` is: its ``kind`` (RFC 9553, section 2.6.4)."""

    PHOTO = "photo"
    """A photograph or avatar."""
    SOUND = "sound"
    """Audio, such as how to say the name."""
    LOGO = "logo"
    """A graphic, such as an organization's logo."""


class CryptoKey(Resource):
    """A public key or certificate of the entity's (RFC 9553, section 2.6.1)."""


class Directory(Resource):
    """A directory with information about the entity (RFC 9553, section 2.6.2)."""

    kind: Reference[Self, str] = Reference(str)  # pyright: ignore[reportIncompatibleVariableOverride]
    """What it is: see `DirectoryKind`."""
    list_as: NullReference[Self, int] = NullReference(int, default=None)
    """Its place, from 1, among the card's directories of the same kind."""


class Link(Resource):
    """A link that none of the other resources fits (RFC 9553, section 2.6.3)."""


class Media(Resource):
    """
    A picture or sound of the entity's (RFC 9553, section 2.6.4).

    It is at a `uri`, or it is a blob of the JMAP server, by its `blob_id`
    (RFC 9610, section 3). To set a photo, upload the file with
    ``session.upload``, and give the blob's id and media type. The server
    refuses a photo that isn't of an image type it knows (section 3.5). It
    should return a blob id, and no uri, for a picture sent as a ``data:``
    URI.
    """

    # Keyword-only for a type checker, as every argument is when the code
    # runs: the kind is needed, and the uri before it no longer is.
    kind: Reference[Self, str] = Reference(str, kw_only=True)  # pyright: ignore[reportIncompatibleVariableOverride]
    """What it is: see `MediaKind`."""
    uri: NullReference[Self, str] = NullReference(str, default=None)  # pyright: ignore[reportIncompatibleVariableOverride]
    """Where it is. None when it is a blob."""
    blob_id: NullReference[Self, ID] = NullReference(ID, default=None)
    """The blob it is, for ``session.download``. None when it is at a uri."""
