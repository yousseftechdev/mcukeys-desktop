"""Tests for the Material You colour engine and persisted settings."""

from __future__ import annotations

import pytest

from mcukeys import settings as settings_module
from mcukeys.settings import Settings, load_settings, normalize_hex, save_settings
from mcukeys.ui import theme


@pytest.fixture(autouse=True)
def restore_theme():
    yield
    theme.apply_settings(Settings())


def test_normalize_hex_accepts_short_and_long_forms() -> None:
    assert normalize_hex("#abc") == "#AABBCC"
    assert normalize_hex("6750a4") == "#6750A4"
    assert normalize_hex("  #6750A4  ") == "#6750A4"


def test_normalize_hex_falls_back_on_invalid_input() -> None:
    assert normalize_hex("not-a-colour") == settings_module.DEFAULT_SEED
    assert normalize_hex(None, fallback="#112233") == "#112233"
    assert normalize_hex("#12345", fallback="#445566") == "#445566"


def test_settings_round_trip(tmp_path) -> None:
    path = tmp_path / "nested" / "settings.json"
    original = Settings(seed="#0061A4", mode="light", contrast="high")
    assert save_settings(original, path) is True
    assert load_settings(path) == original


def test_settings_reject_invalid_values(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(
        '{"seed": "bogus", "mode": "neon", "contrast": "max"}', encoding="utf-8"
    )
    loaded = load_settings(path)
    assert loaded.seed == settings_module.DEFAULT_SEED
    assert loaded.mode == settings_module.DEFAULT_MODE
    assert loaded.contrast == settings_module.DEFAULT_CONTRAST


def test_missing_settings_file_uses_defaults(tmp_path) -> None:
    assert load_settings(tmp_path / "absent.json") == Settings()


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_scheme_meets_contrast_targets(mode: str) -> None:
    scheme = theme.build_scheme(Settings(seed="#6750A4", mode=mode))
    for foreground, background in (
        ("on_surface", "surface"),
        ("on_surface_variant", "surface"),
        ("on_primary", "primary"),
        ("on_primary_container", "primary_container"),
        ("on_secondary_container", "secondary_container"),
        ("on_error", "error"),
        ("on_error_container", "error_container"),
    ):
        ratio = theme.contrast_ratio(scheme[foreground], scheme[background])
        assert ratio >= 4.5, f"{foreground} on {background}: {ratio:.2f}"


def test_seed_colour_changes_primary() -> None:
    purple = theme.build_scheme(Settings(seed="#6750A4", mode="dark"))
    green = theme.build_scheme(Settings(seed="#2E6B30", mode="dark"))
    assert purple["primary"] != green["primary"]


def test_apply_settings_refreshes_module_aliases() -> None:
    applied = theme.apply_settings(Settings(seed="#006A6A", mode="light"))
    assert applied.mode == "light"
    assert theme.MODE == "light"
    assert theme.ACCENT == theme.COLORS["primary"]
    assert theme.BG == theme.COLORS["surface"]
    assert theme.TEXT == theme.COLORS["on_surface"]


def test_contrast_levels_increase_legibility() -> None:
    standard = theme.build_scheme(Settings(mode="light", contrast="standard"))
    high = theme.build_scheme(Settings(mode="light", contrast="high"))
    assert theme.contrast_ratio(
        high["on_surface_variant"], high["surface"]
    ) >= theme.contrast_ratio(standard["on_surface_variant"], standard["surface"])


def test_appearance_presets_are_valid() -> None:
    from mcukeys.ui.pages.appearance import PRESETS

    for color in PRESETS:
        assert normalize_hex(color) == color
