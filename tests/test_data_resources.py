"""Tests for the bundled default_vocabulary.yaml as a packaged resource."""

import importlib.resources as importlib_resources

import yaml


def test_default_vocabulary_is_packaged():
    """The YAML file must be installed alongside the code."""
    files = importlib_resources.files("xmmersia_role_core.personal_assistant.data")
    yaml_path = files / "default_vocabulary.yaml"
    assert yaml_path.is_file()


def test_default_vocabulary_parses_as_dict():
    files = importlib_resources.files("xmmersia_role_core.personal_assistant.data")
    text = (files / "default_vocabulary.yaml").read_text(encoding="utf-8")
    parsed = yaml.safe_load(text)
    assert isinstance(parsed, dict)


def test_default_vocabulary_all_strings():
    files = importlib_resources.files("xmmersia_role_core.personal_assistant.data")
    text = (files / "default_vocabulary.yaml").read_text(encoding="utf-8")
    parsed = yaml.safe_load(text) or {}
    for k, v in parsed.items():
        assert isinstance(k, str), f"key {k!r} is not a string"
        assert isinstance(v, str), f"value {v!r} for key {k!r} is not a string"
