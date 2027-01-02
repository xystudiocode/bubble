"""Shared pytest fixtures."""

import pytest

from bubble.glasskit import backdrop


@pytest.fixture(autouse=True)
def _reset_global_glass_state():
    """Keep the process-wide backdrop registry isolated between tests.

    Gallery tests load ``mainWindow.uiml`` which calls
    ``backdrop.useConfig("thin")`` and connects the colour manager to
    :func:`bubble.navigate.apply_glass_theme`.  Without resetting, later
    tests inherit another test's default configuration / light-dark mode.
    """
    backdrop.useConfig("normal")
    backdrop.setDark(True)
    try:
        yield
    finally:
        backdrop.useConfig("normal")
        backdrop.setDark(True)
