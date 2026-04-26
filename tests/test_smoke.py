"""Smoke test — verifies the package installs and imports cleanly."""

def test_package_imports():
    import xmmersia_role_core
    assert xmmersia_role_core.__version__ == "0.1.0"


def test_personal_assistant_subpackage_imports():
    from xmmersia_role_core import personal_assistant
    assert personal_assistant is not None


def test_storage_subpackage_imports():
    from xmmersia_role_core.personal_assistant import storage
    assert storage is not None


def test_skills_subpackage_imports():
    from xmmersia_role_core.personal_assistant import skills
    assert skills is not None
