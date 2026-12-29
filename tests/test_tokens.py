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


class _FakeSecret:
    """Stands in for the Secret module. ``default`` and ``service`` are the two
    stores; ``None`` means calls to that store raise."""

    COLLECTION_DEFAULT = "default"

    class ServiceFlags:
        NONE = 0
        OPEN_SESSION = 2

    class Value:
        def __init__(self, text):
            self.text = text

        @classmethod
        def new(cls, text, _length, _content_type):
            return cls(text)

        def get_text(self):
            return self.text

    def __init__(self, default, service):
        self.default = default
        self.service = service
        self.Service = self

    @staticmethod
    def _use(entries):
        if entries is None:
            raise RuntimeError("user interaction failed")
        return entries

    def password_store_sync(self, _schema, attrs, _collection, _label, text, _cancel):
        self._use(self.default)[attrs["attr"]] = text
        return True

    def password_lookup_sync(self, _schema, attrs, _cancel):
        return self._use(self.default).get(attrs["attr"])

    def password_clear_sync(self, _schema, attrs, _cancel):
        self._use(self.default).pop(attrs["attr"], None)

    def get_sync(self, _flags, _cancel):
        self._use(self.service)
        return self

    def store_sync(self, _schema, attrs, _collection, _label, value, _cancel):
        self.service[attrs["attr"]] = value.get_text()
        return True

    def lookup_sync(self, _schema, attrs, _cancel):
        text = self.service.get(attrs["attr"])
        return self.Value(text) if text else None

    def clear_sync(self, _schema, attrs, _cancel):
        self.service.pop(attrs["attr"], None)


def _secret_store(tmp_path, default, service):
    store = TokenStore(cache_path=str(tmp_path / "token-cache.json"))
    fake = _FakeSecret(default, service)
    store._secret = lambda: (fake, None, {"attr": "token-cache"})
    return store


def test_default_keyring_is_preferred(tmp_path):
    default, service = {}, {}
    store = _secret_store(tmp_path, default, service)
    store.save("refresh-abc")
    assert default and not service
    assert store.load()["refresh_token"] == "refresh-abc"


def test_secret_service_used_when_default_fails(tmp_path, capsys):
    service = {}
    store = _secret_store(tmp_path, None, service)
    store.save("refresh-abc")
    assert service
    assert store.load()["refresh_token"] == "refresh-abc"
    assert store.in_plain_file is False
    assert not os.path.exists(store._cache)
    err = capsys.readouterr().err
    assert "user interaction failed" in err
    assert "refresh-abc" not in err


def test_plain_file_migrates_into_secret_service(tmp_path):
    service = {}
    store = _secret_store(tmp_path, None, service)
    with open(store._cache, "w") as f:
        json.dump({"refresh_token": "abc", "obtained": 1}, f)
    assert store.load()["refresh_token"] == "abc"
    assert service
    assert not os.path.exists(store._cache)


def test_token_in_secret_service_found_when_default_is_empty(tmp_path):
    record = json.dumps({"refresh_token": "abc", "obtained": 1})
    store = _secret_store(tmp_path, {}, {"token-cache": record})
    assert store.load()["refresh_token"] == "abc"


def test_plain_file_only_when_both_fail(tmp_path):
    store = _secret_store(tmp_path, None, None)
    store.save("refresh-abc")
    assert store.in_plain_file is True
    assert store.load()["refresh_token"] == "refresh-abc"


def test_clear_removes_both_copies(tmp_path):
    record = json.dumps({"refresh_token": "abc", "obtained": 1})
    default, service = {"token-cache": record}, {"token-cache": record}
    store = _secret_store(tmp_path, default, service)
    store.clear()
    assert not default and not service
    assert store.load() is None
