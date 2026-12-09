"""Tests for API key placeholder detection."""

from smartroute.lib.secrets import is_real_secret


def test_placeholders_are_not_real():
    assert is_real_secret(None) is False
    assert is_real_secret("") is False
    assert is_real_secret("sk-...") is False
    assert is_real_secret("sk-ant-...") is False
    assert is_real_secret("AIza...") is False
    assert is_real_secret("change-me-secret") is False


def test_real_looking_keys_pass():
    assert is_real_secret("sk-proj-abcdefghijklmnopqrstuvwxyz123456") is True
    assert is_real_secret("sk-ant-api03-abcdefghijklmnopqrstuvwxyz") is True
