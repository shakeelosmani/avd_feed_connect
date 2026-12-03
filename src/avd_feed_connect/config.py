"""Static configuration: the OAuth/feed endpoints, on-disk locations, and the
path to the bundled sdl-freerdp.

These are process-wide constants (mostly derived from the environment once, at
import time). Anything that changes per signed-in session — the user's UPN, the
last refresh error — lives on :class:`~avd_feed_connect.auth.oauth.OAuthClient`
instead, never here.
"""

import json
import os
import shutil
import sys
import urllib.parse

# Multi-tenant by default: "organizations" lets any work/school account sign in
# and the feed returns every workspace that account is entitled to. Override
# with AVD_TENANT to pin a single tenant. The signed-in user's UPN is normally
# learned from the token (OAuthClient.set_upn_from_token); AVD_UPN can pre-fill
# the login hint (see OAuthClient).
TENANT = os.environ.get("AVD_TENANT", "organizations")
CLIENT_ID = "a85cf173-4192-42f8-81fa-777a763e6e2c"  # Microsoft Remote Desktop (public)

HOME = os.path.expanduser("~")

# Data dir: use XDG_DATA_HOME (set to the app's private dir inside Flatpak) so
# the token cache and generated .rdp files land in a sane, writable place both
# packaged and unpackaged.
_DATA = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
OUT = os.path.join(_DATA, "avd-feed-connect", "feed")
CACHE = os.path.join(_DATA, "avd-feed-connect", "token-cache.json")
# The GUI's settings.json lives beside the token cache (see gui/storage.py).
# Read here directly for the saved cloud choice, without importing the storage
# layer — storage imports this module, so the dependency only goes one way.
SETTINGS_FILE = os.path.join(os.path.dirname(CACHE), "settings.json")


def _saved_cloud():
    """The cloud saved from the Default settings dialog (``_cloud`` in
    settings.json, issue #69), or ``None``. Any error (missing or malformed
    file) yields ``None`` so a bad settings file never blocks startup."""
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            value = json.load(f).get("_cloud")
        return value.strip().lower() if isinstance(value, str) else None
    except (OSError, ValueError):
        return None


# Azure "sovereign" clouds each have their own AVD feed host, Entra sign-in
# authority, and AVD resource URI — and their own set of hosts a bearer token /
# the sign-in WebView may talk to. Everything cloud-specific is grouped here and
# selected as one matched set via AVD_CLOUD (default "commercial"), so the feed,
# the token endpoints, and the host allowlists always agree. `trusted` lists the
# dot-suffixes a bearer token may be sent to for that cloud (see is_trusted_url).
CLOUDS = {
    "commercial": dict(
        feed="rdweb.wvd.microsoft.com",
        authority="login.microsoftonline.com",
        resource="https://www.wvd.microsoft.com/.default",
        trusted=(".microsoft.com", ".microsoftonline.com"),
    ),
    # Azure Government (US Gov — GCC High and DoD share these endpoints).
    "usgov": dict(
        feed="rdweb.wvd.azure.us",
        authority="login.microsoftonline.us",
        resource="https://www.wvd.azure.us/.default",
        trusted=(".azure.us", ".microsoftonline.us"),
    ),
    # Azure China (operated by 21Vianet).
    "china": dict(
        feed="rdweb.wvd.azure.cn",
        authority="login.partner.microsoftonline.cn",
        resource="https://www.wvd.azure.cn/.default",
        trusted=(".azure.cn", ".microsoftonline.cn", ".chinacloudapi.cn"),
    ),
}
# Which cloud is active. An explicit AVD_CLOUD override wins (the documented
# env knob, kept for testing and existing flatpak-override setups); otherwise
# the choice saved from Default settings (issue #69); otherwise commercial.
# Validated against CLOUDS so a stale/unknown value falls back to commercial
# rather than crashing. CLOUD_FROM_ENV is true only when a *valid* env override
# is in force, so the UI can show the picker as locked by the environment.
_env_cloud = os.environ.get("AVD_CLOUD", "").strip().lower()
CLOUD = _env_cloud or _saved_cloud() or "commercial"
if CLOUD not in CLOUDS:
    print(f"config: unknown cloud {CLOUD!r}; using 'commercial'", file=sys.stderr)
    CLOUD = "commercial"
CLOUD_FROM_ENV = bool(_env_cloud) and _env_cloud in CLOUDS
_C = CLOUDS[CLOUD]

SCOPE = f"{_C['resource']} offline_access openid profile"
DISCOVERY = f"https://{_C['feed']}/api/arm/feeddiscovery"
LOGIN = f"https://{_C['authority']}/{TENANT}/oauth2/v2.0"
# Registered redirect for the public MS Remote Desktop client; the browser
# lands here (a blank page) with ?code=… after an interactive sign-in. Always
# the *commercial* host, even on a sovereign cloud: the public client's
# nativeclient redirect is registered only on login.microsoftonline.com, so a
# sovereign cloud overrides the sign-in authority (LOGIN) but still has to send
# this .com redirect_uri or Entra rejects the authorize request with
# AADSTS90102 ('redirect_uri' value must be a valid absolute URI). This mirrors
# azure_arg(), which hardcodes the same .com redirect for the connection-time
# token, and matches the single callback the MS RDP app actually registers.
REDIRECT = f"https://{CLOUDS['commercial']['authority']}/common/oauth2/nativeclient"
# The ms-appx-web broker redirect registered for the same public client. Unlike
# the loopback (http://localhost) and nativeclient redirects, this one is
# registered on ALL clouds including sovereign, so it is the one redirect that
# both lets Entra return a code AND can be auto-captured on Gov without the
# copy/paste of the final URL: the app registers an OS x-scheme-handler for
# ms-appx-web and the browser hands the ?code=… URL straight back. Verified on
# commercial (returns a code; Gov pending a tester). NOTE: the OS lowercases the
# host to "microsoft.aad.brokerplugin", so any comparison must be case-insensitive.
BROKER_REDIRECT = f"ms-appx-web://Microsoft.AAD.BrokerPlugin/{CLIENT_ID}"
# The feed service rejects unknown clients ("INCOMPATIBLE_CLIENT_VERSION /
# Client did not send any User Agent approved header"); this is exactly the
# X-MS-User-Agent the web client sends (clientType/clientVersion sdkType/sdk).
MS_USER_AGENT = "com.microsoft.rdc.html/2.0.79.2 rdhtml-sdk/2.0.4"

ACCEPT_DISCOVERY = "application/x-msts-radc-discovery+xml,text/xml"
ACCEPT_FEED = "application/x-msts-radc+xml;radc_schema_version=2.0,text/xml"


def gateway_arg():
    """The value for FreeRDP's ``/gateway:`` — always ``type:arm``. The
    connection-time AAD authority for a sovereign cloud is set separately via
    ``/azure:`` (see :func:`azure_arg`); /gateway only parses g:/u:/d:/p:/type:/
    access-token:/bearer:, so AAD sub-options belong on /azure, not here."""
    return "type:arm"


def _avd_access_redirect(scheme):
    """The ``avd-access:`` redirect, percent-encoded and printf-escaped.

    ``avd-access:`` is not a literal URI: FreeRDP uses it as a printf *format*
    string, ``winpr_asprintf(fmt, authority, tenantid)``, and drops the result
    straight into ``&redirect_uri=`` **unencoded**. So the percent-encoding must
    be written with doubled ``%%`` (printf-literal percents), exactly like
    FreeRDP's own default ``https%%3A%%2F%%2F%s%%2F%s%%2F…``; a single ``%``
    makes printf read ``%3A``/``%2F`` as bogus conversions and corrupts the URI,
    which Entra rejects with AADSTS90102. Neither value below uses ``%s``, so the
    two format args are ignored.

    ``scheme=True`` returns the ms-appx-web broker redirect (:data:`BROKER_REDIRECT`)
    so FreeRDP's connection-time "Browse to:" lands on the OS scheme handler and
    the app can hand the code back without a paste (the same redirect the feed
    sign-in uses). ``scheme=False`` returns the commercial native-client redirect
    that FreeRDP's own paste flow expects."""
    uri = BROKER_REDIRECT if scheme else \
        f"https://{CLOUDS['commercial']['authority']}/common/oauth2/nativeclient"
    return urllib.parse.quote(uri, safe="").replace("%", "%%")


def azure_arg(scheme=False):
    """The value for FreeRDP's ``/azure:`` sub-options, or ``""`` when nothing
    needs overriding (the commercial cloud with the default native-client
    redirect, where FreeRDP's defaults already target commercial Entra).

    A sovereign cloud overrides the Entra authority (``ad:``) to its own while
    keeping the public Remote Desktop client's registered redirect
    (``avd-access:``) — that combination is what actually connects a US Gov AVD
    with a PIV smartcard from Linux (verified by @cyberpil0t, #17).
    ``tenantid:common`` matches that working invocation.

    With ``scheme=True`` the redirect is the ms-appx-web broker redirect, which
    is registered for the public client on *every* cloud, so this is also set on
    commercial (returning a non-empty ``/azure:`` there) to route the
    connection-time prompt through the OS scheme handler for no-paste capture."""
    redirect = _avd_access_redirect(scheme)
    parts = []
    if CLOUD != "commercial":
        parts += [f"ad:{_C['authority']}", "tenantid:common"]
    elif not scheme:
        return ""   # commercial default: FreeRDP's own Entra + native-client
    parts.append(f"avd-access:{redirect}")
    return ",".join(parts)


def find_sdl_freerdp():
    """Locate the SDL3 FreeRDP client. In the Flatpak it is on PATH at
    /app/bin/sdl-freerdp; unpackaged, fall back to the local -cam build."""
    return (os.environ.get("AVD_SDL_FREERDP")
            or shutil.which("sdl-freerdp")
            or os.path.join(HOME, "opt", "freerdp-sdl3-cam", "bin", "sdl-freerdp"))


SDL = find_sdl_freerdp()
# Only needed unpackaged (Flatpak resolves libs via rpath); empty = don't touch.
SDL_LIBS = os.environ.get("AVD_SDL_LIBS", os.path.join(HOME, "opt", "sdl3", "lib"))

AAD_LOGIN_HOST = _C["authority"]


def is_aad_login_url(url):
    """True only for an https URL on the Entra login host. FreeRDP's "Browse to:"
    URL is loaded in a WebView that shares our SSO cookies, so nothing else
    may be loaded there."""
    try:
        p = urllib.parse.urlparse(url)
        return p.scheme == "https" and (p.hostname or "").lower() == AAD_LOGIN_HOST
    except ValueError:
        return False


# Hosts a bearer token may be sent to. Feed XML supplies the feed, .rdp and icon
# URLs, so they are checked before the Authorization header is attached. The set
# is per-cloud (see CLOUDS) so a sovereign cloud accepts only its own hosts.
TRUSTED_SUFFIXES = _C["trusted"]


def is_trusted_url(url):
    """True only for an https URL on a Microsoft host (dot-boundary match, so
    ``evilmicrosoft.com`` and ``microsoft.com.evil.io`` are rejected)."""
    try:
        p = urllib.parse.urlparse(url)
        host = (p.hostname or "").lower()
    except ValueError:
        return False
    return p.scheme == "https" and any(
        host == s[1:] or host.endswith(s) for s in TRUSTED_SUFFIXES)
