"""Fixtures for the Auto Dew Point integration tests."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from homeassistant import loader

if TYPE_CHECKING:
    from collections.abc import Generator

    from homeassistant.core import HomeAssistant

REPOSITORY_ROOT = Path(__file__).parents[3]
sys.path.insert(0, str(REPOSITORY_ROOT))


@pytest.fixture(autouse=True)
def set_custom_components_path(hass: HomeAssistant) -> Generator[None]:
    """Point Home Assistant at the repository custom_components directory."""
    original_config_dir = hass.config.config_dir
    hass.config.config_dir = str(REPOSITORY_ROOT)
    hass.data.pop(loader.DATA_CUSTOM_COMPONENTS, None)
    yield
    hass.config.config_dir = original_config_dir
