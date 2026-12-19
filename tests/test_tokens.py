"""TokenStore: the 0600-file fallback path (keyring is forced unavailable)."""

import json
import os
import stat

from avd_feed_connect.auth.tokens import TokenStore


def _file_only_store(tmp_path):
    """A TokenStore pinned to a temp cache file with libsecret disabled, so we
    exercise the plaintext-file fallback deterministically (no OS keyring)."""
    store = TokenStore(cache_path=str(tmp_path / "token-cache.json"))
    store._secret = lambda: None  # force keyring-unavailable branch
    return store


def test_save_then_load_round_trips(tmp_path):
    store = _file_only_store(tmp_path)
    store.save("refresh-abc")
    rec = store.load()
    assert rec is not None
    assert rec["refresh_token"] == "refresh-abc"
    assert isinstance(rec["obtained"], int)


def test_has_reflects_presence(tmp_path):
    store = _file_only_store(tmp_path)
    assert store.has() is False
    store.save("refresh-xyz")
    assert store.has() is True


def test_clear_removes_the_file(tmp_path):
    store = _file_only_store(tmp_path)
    store.save("refresh-xyz")
    store.clear()
    assert store.has() is False
    assert not os.path.exists(store._cache)


def test_cache_file_is_0600(tmp_path):
    store = _file_only_store(tmp_path)
    store.save("secret")
    mode = stat.S_IMODE(os.stat(store._cache).st_mode)
    assert mode == 0o600


def test_load_ignores_a_corrupt_file(tmp_path):
    store = _file_only_store(tmp_path)
    with open(store._cache, "w") as f:
        f.write("{not valid json")
    assert store.load() is None


def test_load_ignores_a_record_without_a_token(tmp_path):
    store = _file_only_store(tmp_path)
    with open(store._cache, "w") as f:
        json.dump({"obtained": 123}, f)
    assert store.load() is None


def test_file_fallback_is_flagged(tmp_path):
    store = _file_only_store(tmp_path)
    assert store.in_plain_file is False
    store.save("refresh-abc")
    assert store.in_plain_file is True
    fresh = _file_only_store(tmp_path)
    fresh.load()
    assert fresh.in_plain_file is True


class _FakeKeyring:
    """Stands in for libsecret: keeps the stored JSON in memory."""

    def __init__(self, value=None):
        self.value = value

    def attach(self, store):
        store._keyring_store = lambda record_json: setattr(self, "value", record_json) or True
        store._keyring_load = lambda: json.loads(self.value) if self.value else None
        store._keyring_clear = lambda: setattr(self, "value", None)
        return store


def test_keyring_save_leaves_no_file(tmp_path):
    store = _FakeKeyring().attach(TokenStore(cache_path=str(tmp_path / "token-cache.json")))
    store.save("refresh-abc")
    assert store.in_plain_file is False
    assert not os.path.exists(store._cache)


def test_stale_file_removed_when_keyring_has_token(tmp_path):
    path = tmp_path / "token-cache.json"
    path.write_text(json.dumps({"refresh_token": "old", "obtained": 1}))
    keyring = _FakeKeyring(json.dumps({"refresh_token": "new", "obtained": 2}))
    store = keyring.attach(TokenStore(cache_path=str(path)))
    assert store.load()["refresh_token"] == "new"
    assert not path.exists()
    assert store.in_plain_file is False


def test_file_migrates_into_keyring(tmp_path):
    path = tmp_path / "token-cache.json"
    path.write_text(json.dumps({"refresh_token": "abc", "obtained": 1}))
    keyring = _FakeKeyring()
    store = keyring.attach(TokenStore(cache_path=str(path)))
    assert store.load()["refresh_token"] == "abc"
    assert json.loads(keyring.value)["refresh_token"] == "abc"
    assert not path.exists()
    assert store.in_plain_file is False
