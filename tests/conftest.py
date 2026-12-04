"""Fixtures for the Auto Dew Point integration tests."""

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.auto_dew_point.const import DOMAIN

pytest_plugins = "pytest_homeassistant"


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a mock config entry."""
    return MockConfigEntry(domain=DOMAIN, title="Auto Dew Point", data={})
