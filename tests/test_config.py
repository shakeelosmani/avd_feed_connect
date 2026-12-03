"""Only the Entra login host may be loaded for FreeRDP's "Browse to:" prompt."""

import importlib
import json
import os
import tempfile
import urllib.parse

import pytest

from avd_feed_connect import config

# Isolated, empty data dir so the saved _cloud setting is controlled by the test
# rather than read from the developer's real ~/.local/share settings.json. config
# derives every path from XDG_DATA_HOME at import, exactly as it does in Flatpak.
_DATADIR = tempfile.mkdtemp(prefix="avd-cfg-test-")


def _config_for(monkeypatch, cloud, saved=None):
    """Re-import config with AVD_CLOUD and the saved _cloud setting controlled
    (endpoints/allowlists derive at import). ``cloud`` is the env override (None
    unsets it); ``saved`` is written to settings.json (None removes the file)."""
    monkeypatch.setenv("XDG_DATA_HOME", _DATADIR)
    settings = os.path.join(_DATADIR, "avd-feed-connect", "settings.json")
    if saved is None:
        try:
            os.remove(settings)
        except OSError:
            pass
    else:
        os.makedirs(os.path.dirname(settings), exist_ok=True)
        with open(settings, "w", encoding="utf-8") as f:
            json.dump({"_cloud": saved}, f)
    if cloud is None:
        monkeypatch.delenv("AVD_CLOUD", raising=False)
    else:
        monkeypatch.setenv("AVD_CLOUD", cloud)
    return importlib.reload(config)


def test_accepts_entra_login():
    assert config.is_aad_login_url(
        "https://login.microsoftonline.com/common/oauth2/authorize?client_id=x")


@pytest.mark.parametrize("url", [
    "http://login.microsoftonline.com/x",
    "https://evil.example/x",
    "https://login.microsoftonline.com.evil.io/x",
    "https://evil.io/login.microsoftonline.com",
    "https://login.microsoftonline.com@evil.io/x",
    "https://microsoftonline.com/x",
    "file:///etc/passwd", "javascript:alert(1)", "",
])
def test_rejects_others(url):
    assert not config.is_aad_login_url(url)


# --- sovereign cloud selection (AVD_CLOUD) --------------------------------

def test_commercial_is_the_default_and_unchanged(monkeypatch):
    for cloud in (None, "", "commercial", "nonsense"):
        c = _config_for(monkeypatch, cloud)
        assert c.CLOUD == "commercial"
        assert c.DISCOVERY == "https://rdweb.wvd.microsoft.com/api/arm/feeddiscovery"
        assert c.LOGIN.startswith("https://login.microsoftonline.com/")
        assert c.REDIRECT == \
            "https://login.microsoftonline.com/common/oauth2/nativeclient"
        assert c.SCOPE == \
            "https://www.wvd.microsoft.com/.default offline_access openid profile"
        assert c.AAD_LOGIN_HOST == "login.microsoftonline.com"
        assert c.TRUSTED_SUFFIXES == (".microsoft.com", ".microsoftonline.com")


def test_usgov_endpoints_and_allowlist(monkeypatch):
    c = _config_for(monkeypatch, "usgov")
    assert c.DISCOVERY == "https://rdweb.wvd.azure.us/api/arm/feeddiscovery"
    assert c.LOGIN.startswith("https://login.microsoftonline.us/")
    assert c.SCOPE.startswith("https://www.wvd.azure.us/.default")
    assert c.AAD_LOGIN_HOST == "login.microsoftonline.us"
    # its own login host passes; commercial is rejected under this cloud
    assert c.is_aad_login_url("https://login.microsoftonline.us/common/authorize")
    assert not c.is_aad_login_url("https://login.microsoftonline.com/common/authorize")
    assert c.is_trusted_url("https://rdweb.wvd.azure.us/api/arm/feeddiscovery")
    assert not c.is_trusted_url("https://rdweb.wvd.microsoft.com/x")


def test_china_endpoints_and_allowlist(monkeypatch):
    c = _config_for(monkeypatch, "china")
    assert c.DISCOVERY == "https://rdweb.wvd.azure.cn/api/arm/feeddiscovery"
    assert c.AAD_LOGIN_HOST == "login.partner.microsoftonline.cn"
    assert c.is_trusted_url("https://rdweb.wvd.azure.cn/x")
    assert not c.is_trusted_url("https://rdweb.wvd.microsoft.com/x")


def test_gateway_arg_is_always_arm(monkeypatch):
    # AAD sub-options live on /azure, not /gateway (FreeRDP only parses
    # g:/u:/d:/p:/type:/access-token:/bearer: on /gateway).
    assert _config_for(monkeypatch, "commercial").gateway_arg() == "type:arm"
    assert _config_for(monkeypatch, "usgov").gateway_arg() == "type:arm"


def test_azure_arg_commercial_empty(monkeypatch):
    # Commercial needs no /azure — FreeRDP defaults already target commercial Entra.
    assert _config_for(monkeypatch, "commercial").azure_arg() == ""


def test_azure_arg_sovereign_authority_with_commercial_redirect(monkeypatch):
    # Sovereign overrides the authority (ad:) but keeps the public client's
    # registered redirect on the commercial host (avd-access:) — the combination
    # verified working for a US Gov AVD + PIV smartcard from Linux (#17).
    arg = _config_for(monkeypatch, "usgov").azure_arg()
    assert "ad:login.microsoftonline.us" in arg
    assert "tenantid:common" in arg
    # avd-access: is a printf format consumed by FreeRDP's winpr_asprintf, so the
    # percents must be doubled (printf-literal) — a single % would be read as a
    # bogus conversion and corrupt the redirect_uri (AADSTS90102). See azure_arg.
    assert ("avd-access:https%%3A%%2F%%2Flogin.microsoftonline.com"
            "%%2Fcommon%%2Foauth2%%2Fnativeclient") in arg
    # once FreeRDP renders the format, the redirect_uri must decode to the exact
    # commercial native-client URI the public client is registered for.
    assert arg.split("avd-access:", 1)[1].replace("%%", "%") == \
        "https%3A%2F%2Flogin.microsoftonline.com%2Fcommon%2Foauth2%2Fnativeclient"


def test_azure_arg_scheme_uses_broker_redirect(monkeypatch):
    # scheme=True swaps the connection-time redirect to the ms-appx-web broker
    # URL (so FreeRDP's "Browse to:" auto-captures) on EVERY cloud, including
    # commercial — which is empty without it. Still printf-escaped (doubled %%).
    commercial = _config_for(monkeypatch, "commercial")
    assert commercial.azure_arg() == ""                      # default unchanged
    arg = commercial.azure_arg(scheme=True)
    assert arg.startswith("avd-access:")                     # no ad:/tenantid on commercial
    enc = arg.split("avd-access:", 1)[1]
    assert enc.replace("%%", "%") == \
        urllib.parse.quote(commercial.BROKER_REDIRECT, safe="")
    # sovereign keeps its ad:/tenantid and swaps the redirect too
    gov = _config_for(monkeypatch, "usgov")
    garg = gov.azure_arg(scheme=True)
    assert "ad:login.microsoftonline.us" in garg and "tenantid:common" in garg
    assert garg.split("avd-access:", 1)[1].replace("%%", "%") == \
        urllib.parse.quote(gov.BROKER_REDIRECT, safe="")


def test_broker_redirect_is_registered_scheme_for_client(monkeypatch):
    # The ms-appx-web broker redirect is auto-captured by the OS scheme handler
    # on every cloud (commercial verified; Gov pending a tester). It must name
    # the exact public client id, and be cloud-independent (same string on Gov).
    commercial = _config_for(monkeypatch, "commercial").BROKER_REDIRECT
    assert commercial == (
        "ms-appx-web://Microsoft.AAD.BrokerPlugin/" + config.CLIENT_ID)
    assert _config_for(monkeypatch, "usgov").BROKER_REDIRECT == commercial


# --- saved cloud setting (Default settings dialog, issue #69) -------------

def test_saved_cloud_used_when_no_env(monkeypatch):
    # No AVD_CLOUD override: the choice saved in settings.json is honoured, and
    # the picker is not shown as env-locked.
    c = _config_for(monkeypatch, None, saved="usgov")
    assert c.CLOUD == "usgov"
    assert c.CLOUD_FROM_ENV is False
    assert c.DISCOVERY == "https://rdweb.wvd.azure.us/api/arm/feeddiscovery"


def test_env_override_wins_over_saved(monkeypatch):
    # An explicit env override beats the saved setting and locks the picker.
    c = _config_for(monkeypatch, "usgov", saved="china")
    assert c.CLOUD == "usgov"
    assert c.CLOUD_FROM_ENV is True


def test_invalid_saved_cloud_falls_back_to_commercial(monkeypatch):
    c = _config_for(monkeypatch, None, saved="atlantis")
    assert c.CLOUD == "commercial"
    assert c.CLOUD_FROM_ENV is False


def test_malformed_settings_file_does_not_block_startup(monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", _DATADIR)
    settings = os.path.join(_DATADIR, "avd-feed-connect", "settings.json")
    os.makedirs(os.path.dirname(settings), exist_ok=True)
    with open(settings, "w", encoding="utf-8") as f:
        f.write("{not valid json")
    monkeypatch.delenv("AVD_CLOUD", raising=False)
    c = importlib.reload(config)
    assert c.CLOUD == "commercial"
    assert c._saved_cloud() is None


def test_cloud_from_env_flag_tracks_valid_override(monkeypatch):
    assert _config_for(monkeypatch, "usgov").CLOUD_FROM_ENV is True
    assert _config_for(monkeypatch, "commercial").CLOUD_FROM_ENV is True
    assert _config_for(monkeypatch, None).CLOUD_FROM_ENV is False
    # an unknown env value is ignored, so the picker is not locked to it
    assert _config_for(monkeypatch, "atlantis").CLOUD_FROM_ENV is False


def test_reset_config_to_commercial(monkeypatch):
    # leave the module back on its real default so later tests see commercial
    # with the normal data-dir paths (no leftover temp XDG_DATA_HOME).
    monkeypatch.delenv("AVD_CLOUD", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    importlib.reload(config)
    assert config.CLOUD == "commercial"
