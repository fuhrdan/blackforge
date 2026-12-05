import pytest

from blackforge.core.permissions import Capability, Decision, PermissionEngine


@pytest.fixture
def eng(store, settings):
    return PermissionEngine(store, [settings.workspace])


def test_read_inside_allowed(eng, settings):
    assert eng.evaluate(Capability.FS_READ, str(settings.workspace / "a")) is Decision.ALLOW


def test_read_outside_denied(eng):
    assert eng.evaluate(Capability.FS_READ, "/etc/passwd") is Decision.DENY


def test_network_asks(eng):
    assert eng.evaluate(Capability.NET_EGRESS, "") is Decision.ASK


def test_traversal_denied(eng, settings):
    assert eng.evaluate(Capability.FS_READ, str(settings.workspace / ".." / "..")) is Decision.DENY