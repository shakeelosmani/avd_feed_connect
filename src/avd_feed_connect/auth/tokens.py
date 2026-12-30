"""Refresh-token storage.

The refresh token is the crown jewel (``offline_access``, long-lived). It is
kept in a keyring via libsecret when reachable (encrypted at rest), and falls
back to a ``0600`` JSON file only when no keyring can be used. In a Flatpak,
libsecret's default is its own keyring file, encrypted with a key from the
desktop's Secret portal (``SECRET_BACKEND`` is ignored there). If that fails,
the desktop's Secret Service is used directly (#94).
The JSON file is not encrypted: ``in_plain_file`` tells the GUI so it can
warn the user, and a warning goes to stderr. A plaintext ``token-cache.json``
(fallback or from older versions) is moved into the keyring as soon as one is
reachable, and removed if the keyring already holds the token.
"""

import json
import os
import sys
import time

from .. import config

# libsecret schema id — kept identical to older releases so tokens they stored
# are still found.
_SCHEMA_ID = "io.github.shakeelosmani.avd_feed_connect"


class TokenStore:
    """Persists a single refresh-token record: keyring first, 0600 file fallback."""

    def __init__(self, cache_path=None, account_id=None):
        self._cache = cache_path or config.CACHE
        self._schema = None  # lazily built libsecret schema
        self.account_id = account_id
        # True while the refresh token lives only in the plaintext 0600 file.
        self.in_plain_file = False
        self._reported = set()  # keyring errors already logged

    # -- keyring (libsecret) ------------------------------------------------

    def _secret(self):
        """(Secret_module, schema, attrs) if libsecret is available, else None."""
        try:
            import gi
            gi.require_version("Secret", "1")
            from gi.repository import Secret
        except Exception:
            return None
        if self._schema is None:
            self._schema = Secret.Schema.new(
                _SCHEMA_ID, Secret.SchemaFlags.NONE,
                {"attr": Secret.SchemaAttributeType.STRING})
        return Secret, self._schema, {"attr": "token-cache" if self.account_id is None else "account-" + self.account_id}

    def _report(self, action, method, error):
        """Log a keyring failure once per distinct message."""
        line = f"avd-feed-connect: keyring {action} via {method} failed: {error}"
        if line not in self._reported:
            self._reported.add(line)
            print(line, file=sys.stderr)

    def _keyring_store(self, record_json):
        s = self._secret()
        if not s:
            return False
        Secret, schema, attrs = s
        label = "AVD Feed + Connect refresh token"
        try:
            if Secret.password_store_sync(schema, attrs, Secret.COLLECTION_DEFAULT,
                                          label, record_json, None):
                return True
            self._report("store", "libsecret default", "not stored")
        except Exception as error:
            self._report("store", "libsecret default", error)
        try:
            service = Secret.Service.get_sync(Secret.ServiceFlags.OPEN_SESSION, None)
            if service.store_sync(schema, attrs, Secret.COLLECTION_DEFAULT, label,
                                  Secret.Value.new(record_json, -1, "text/plain"), None):
                return True
            self._report("store", "Secret Service", "not stored")
        except Exception as error:
            self._report("store", "Secret Service", error)
        return False

    def _keyring_load(self):
        s = self._secret()
        if not s:
            return None
        Secret, schema, attrs = s
        try:
            v = Secret.password_lookup_sync(schema, attrs, None)
            if v:
                return json.loads(v)
        except Exception as error:
            self._report("lookup", "libsecret default", error)
        # Also when the default merely has no entry: an earlier save may have
        # gone to the Secret Service.
        try:
            service = Secret.Service.get_sync(Secret.ServiceFlags.OPEN_SESSION, None)
            value = service.lookup_sync(schema, attrs, None)
            return json.loads(value.get_text()) if value else None
        except Exception as error:
            self._report("lookup", "Secret Service", error)
            return None

    def _keyring_clear(self):
        """Remove the token from both places it may have been stored."""
        s = self._secret()
        if not s:
            return
        Secret, schema, attrs = s
        try:
            Secret.password_clear_sync(schema, attrs, None)
        except Exception as error:
            self._report("clear", "libsecret default", error)
        try:
            service = Secret.Service.get_sync(Secret.ServiceFlags.NONE, None)
            service.clear_sync(schema, attrs, None)
        except Exception as error:
            self._report("clear", "Secret Service", error)

    # -- 0600 file fallback -------------------------------------------------

    def _shred_cache_file(self):
        """Remove the plaintext file. Returns False only if it exists and
        could not be removed (reported on stderr)."""
        try:
            os.remove(self._cache)
        except FileNotFoundError:
            pass
        except OSError as error:
            print(f"avd-feed-connect: could not remove plaintext token file "
                  f"{self._cache}: {error}", file=sys.stderr)
            return False
        return True

    def _file_store(self, record):
        os.makedirs(os.path.dirname(self._cache), mode=0o700, exist_ok=True)  # XDG dir may not exist yet
        tmp = self._cache + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(record, f)
        os.replace(tmp, self._cache)  # atomic

    # -- public API ---------------------------------------------------------

    def save(self, refresh_token):
        """Persist the refresh token (+ obtained timestamp): keyring if
        possible, else a 0600 file. A successful keyring write shreds any
        plaintext file so a copy is never left behind."""
        record = {"refresh_token": refresh_token, "obtained": int(time.time())}
        if self._keyring_store(json.dumps(record)):
            self._shred_cache_file()
            self.in_plain_file = False
            return
        self._file_store(record)
        if not self.in_plain_file:
            print("avd-feed-connect: no usable system keyring; refresh token "
                  f"saved unencrypted in {self._cache} (mode 0600)", file=sys.stderr)
        self.in_plain_file = True

    def load(self):
        """Return ``{'refresh_token':.., 'obtained':..}`` or ``None``. Promotes
        a legacy / fallback plaintext file into the keyring (then shreds it) on
        first read."""
        rec = self._keyring_load()
        if rec and rec.get("refresh_token"):
            if os.path.exists(self._cache):
                self._shred_cache_file()   # stale plaintext copy left behind
            self.in_plain_file = False
            return rec
        try:
            with open(self._cache) as f:
                rec = json.load(f)
        except Exception:
            self.in_plain_file = False
            return None
        if rec and rec.get("refresh_token"):
            if self._keyring_store(json.dumps(rec)) and self._shred_cache_file():
                self.in_plain_file = False
            else:
                self.in_plain_file = True
            return rec
        self.in_plain_file = False
        return None

    def has(self):
        return self.load() is not None

    def clear(self):
        self._keyring_clear()
        self._shred_cache_file()
        self.in_plain_file = False
