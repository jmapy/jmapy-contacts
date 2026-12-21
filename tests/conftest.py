# Copyright (c) 2026 Nathan Zilora
# SPDX-License-Identifier: MIT

import pytest

from tests.fakes import FakeContactsServer


@pytest.fixture
def server() -> FakeContactsServer:
    """Give each test a fresh fake server, with nothing in it yet."""
    return FakeContactsServer()
