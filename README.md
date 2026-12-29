<p align="center">
  <img src="assets/logo.png" width="120" alt="AVD Feed + Connect logo">
</p>

<h1 align="center">AVD Feed + Connect (Linux)</h1>

<p align="center">
A native Linux client for <b>Azure Virtual Desktop</b> and <b>Windows 365</b> —
sign in, see the desktops and remote apps you're entitled to (just like
Microsoft's Windows App), and connect over RDP.
</p>

> Unofficial. Not affiliated with or endorsed by Microsoft.

## Screenshots

<p align="center">
  <img src="screenshots/workspaces.png" width="49%" alt="Workspace grid — light">
  <img src="screenshots/workspaces-dark.png" width="49%" alt="Workspace grid — dark">
  <br>
  <em>Your Azure Virtual Desktop workspaces after sign-in — light and dark
  (switchable in-app, or follow the system). Example data shown.</em>
</p>

## Why

Linux has FreeRDP, but no client that does **feed discovery** — the step where
you sign in and the client lists your AVD workspaces instead of you
hand-authoring an `.rdp`/`.rdpw` file per host pool. This app adds that, and
drives a bundled, hardened FreeRDP for the actual connection.

## How it works

1. **Interactive Entra ID sign-in** (auth-code + PKCE, in an embedded WebKit
   view). This is the same flow the official clients use, so Conditional Access
   policies that block the device-code flow are honored.
2. **Feed discovery** against `rdweb.wvd.microsoft.com/api/arm/feeddiscovery`
   (sending the approved `X-MS-User-Agent` the service requires).
3. **Workspace grid** with the real per-resource icons; double-click to connect.
4. **Connect** by downloading the resource's `.rdp` from the feed and launching
   the bundled `sdl-freerdp` with `/gateway:type:arm /sec:aad`. The
   connection's Entra token is obtained **silently** in the background (see
   below) — no second sign-in window unless your org requires MFA at connect.

Token refresh is the standard OAuth2 `refresh_token` grant (offline_access);
the app renews the access token silently before it expires. The refresh token
is stored encrypted at rest through libsecret. In the Flatpak that is a keyring
file in the app's own data directory, encrypted with a key from your desktop's
Secret portal; if that fails, the app uses your desktop's Secret Service
(GNOME Keyring, KWallet, KeePassXC) directly. If neither works (some minimal or
tiling desktops don't run one), the app
falls back to a file only your user can read (`token-cache.json`, mode `0600`),
which is **not encrypted**, and says so in a notice. Once a keyring is available
the token moves into it and the file is deleted. The embedded sign-in keeps
your Microsoft SSO session between launches, so re-authenticating (for example when a Conditional Access policy
expires your token) is usually a single click rather than a full password+MFA.

## Multiple work accounts

Open the avatar/email menu and choose **Add account** to sign in to another
company. The same menu lists saved accounts; choosing one displays its
workspaces. Each entry shows a custom account name, or the email domain, above the account email.
Use the pencil button to set a local display name; leaving it empty restores
the email domain. Existing remote desktop connections stay open when you switch.
The tray groups workspaces by account and supports connecting, focusing, and
disconnecting sessions independently of the account shown in the window.

Each account has separate credentials, Microsoft sign-in cookies, workspace
and icon caches, connection files, and resource preferences. **Sign out**
removes only the selected account. Established RDP sessions remain open until
you disconnect them. Saved sessions from earlier versions are migrated on
first launch; global preferences are retained.

The separate **Settings** (gear) menu contains **Appearance**, **System tray**,
and **Default settings…**. These apply across accounts; right-clicking a
workspace changes that account's resource preferences. The CLI uses the
selected saved account; `logout` clears that account's credentials and profile.
A combined view of all accounts is deferred to a later release.

## Silent connection sign-in

FreeRDP's `/sec:aad` needs an Entra token at connect time. Rather than let
FreeRDP open its **own** second browser window for that, this app builds
FreeRDP without a webview and drives it over a pseudo-terminal: it intercepts
FreeRDP's `Browse to:` prompt, resolves the URL in a hidden WebKit view that
**shares the sign-in SSO session**, and hands the result back. So the
connection token is acquired with no visible prompt; a window only appears if
MFA/consent is genuinely required (after a short delay). This also removes a
whole class of blank/second-window bugs the bundled FreeRDP webview could hit.

## Tray icon

The app puts an icon in the system tray. Right-click it for every resource,
grouped by workspace (`●` = connected), each with a submenu:
**Connect**, **Connect (windowed)** (a resizable window instead of full
screen), or — for a running session — **Focus window** and **Disconnect**.
Left-click shows the main window. **Quit** from the tray menu exits.

When you connect from the tray with the app hidden, there's a short quiet gap:
after the Microsoft sign-in window (if one is needed) closes, the connection
token is fetched in the background and the session starts with nothing on
screen yet — the app stays in the tray and no window is shown until the remote
desktop itself appears. That pause is normal; it isn't stuck.

Two options in the **Settings** (gear) menu, under **System tray** (both off by default,
so closing the window still quits the app):

- **Keep running in the tray when closed** — the window's close button hides it
  to the tray; sessions and the sign-in refresh keep running.
- **Start in the tray** — with a saved session, the app starts with only the
  tray icon (handy for autostart). A first run still shows sign-in.

The tray works wherever the desktop hosts StatusNotifierItem icons: KDE
Plasma, Xfce, Cinnamon, MATE, LXQt, Budgie, and wlroots/Hyprland bars with a
tray module (e.g. Waybar's `tray`). Stock GNOME needs the *AppIndicator and
KStatusNotifierItem Support* extension (Ubuntu ships it). Without a tray host
the options are greyed out, closing the window quits, and the app always starts
with its window. **Focus window** is a request to the window
manager; on Hyprland it needs `misc:focus_on_activate = true`. Set
`AVD_TRAY=0` to turn the tray off.

## The bundled FreeRDP

The Flatpak builds FreeRDP from upstream `master` with **camera redirection**
(`CHANNEL_RDPECAM_CLIENT`) enabled, plus microphone and multi-monitor.
Automatic reconnect and a gateway keepalive are on by default so brief network
blips and idle timeouts don't drop the session.

While a session is open, the app keeps your desktop from going idle only on
mains power. On battery, your desktop's own idle dim, lock and suspend settings
apply. Plugging in or unplugging the charger takes effect within about 15
seconds, without reconnecting. Closing the app window while a session is open
hides it instead of quitting, and the app quits when the last session ends. On
battery, a video or call in the session with no local mouse or keyboard input
counts as idle. To keep FreeRDP's own idle block for the whole session instead,
add `-sdl-allow-screensaver` to Advanced flags.

It also includes the **PulseAudio hot-unplug + rdpsnd busy-loop fixes**
([FreeRDP#13334](https://github.com/FreeRDP/FreeRDP/pull/13334), now merged
upstream) — without them, changing the audio device mid-call (e.g. plugging
headphones during a Teams call) **freezes the whole session**.

## Install

[![Latest release](https://img.shields.io/github/v/release/shakeelosmani/avd_feed_connect)](https://github.com/shakeelosmani/avd_feed_connect/releases/latest)

**Easiest — one click / one command** (from the signed repo on GitHub Pages):

👉 **[Install (avd_feed_connect.flatpakref)](https://shakeelosmani.github.io/avd_feed_connect/avd_feed_connect.flatpakref)**

Opening that file installs the app through GNOME Software / your Flatpak handler.
Or from a terminal:

```bash
flatpak install --user https://shakeelosmani.github.io/avd_feed_connect/avd_feed_connect.flatpakref
flatpak run io.github.shakeelosmani.avd_feed_connect
```

This adds a small signed remote so the app also **updates** with
`flatpak update`. The GNOME 51 runtime is pulled from Flathub automatically.

**Alternative — single-file bundle** from the
[latest release](https://github.com/shakeelosmani/avd_feed_connect/releases/latest):

```bash
flatpak install --user avd_feed_connect.flatpak
```

*(A Flathub listing is planned; until then, use either method above.)*

### Build it yourself

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user flathub org.flatpak.Builder
flatpak run org.flatpak.Builder --user --install-deps-from=flathub --install --force-clean build-dir \
  io.github.shakeelosmani.avd_feed_connect.yml
flatpak run io.github.shakeelosmani.avd_feed_connect
```

Flatpak Builder installs the GNOME 51 runtime, SDK and Rust and LLVM extensions
from Flathub using the branches selected by the manifest. When updating
the Teams plugin, check its locked `webrtc-sys-build` release tag and verify
both Linux ZIPs against the manifest's SHA-256 hashes. Keep `cbindgen` at an
exact version with `--locked` so it uses its published dependency lockfile.

> **Building your own code changes?** The manifest above pins the app module to a
> published commit (a `type: git` source), so it builds the *released* code, not
> your working tree — and the release workflow and the planned Flathub listing
> both rely on it staying a pinned git source. To build local changes, copy the
> manifest and point that one copy at the working tree instead of editing the
> tracked file:
>
> ```bash
> cp io.github.shakeelosmani.avd_feed_connect.yml local.yml
> ```
>
> In `local.yml`, change only the last module's (`avd-feed-connect`) source from
> the `type: git` / `url` / `commit` block to:
>
> ```yaml
>     sources:
>       - type: dir
>         path: .
> ```
>
> then run the same build commands above with `local.yml` as the manifest.
> Keep the copy at the repo root (so the `patches/…` paths still resolve) and
> don't commit it. For quick GUI/CLI iteration without a Flatpak rebuild, run it
> unpackaged (below).

## Run unpackaged (development)

The same code runs without Flatpak if you have PyGObject (Gtk 4.0, WebKit 6.0)
and an SDL3 `sdl-freerdp` on `PATH` (or at `~/opt/freerdp-sdl3-cam/bin/`):

```bash
python3 src/avd_feed_gui.py           # GUI
python3 src/avdfeed.py list           # CLI: list workspaces
python3 src/avdfeed.py connect 0      # CLI: connect to resource 0
```

Override the tenant/account with `AVD_TENANT` / `AVD_UPN`, and the client binary
with `AVD_SDL_FREERDP`.

> **Use SDL 3.2.x, not a newer system SDL3.** The bundled FreeRDP is built
> against SDL 3.2.30. Running a locally built `sdl-freerdp` against a newer
> distro SDL3 (e.g. Arch's 3.4.x) can make every fullscreen (`/f`) launch fail
> with `Monitor configuration virtual desktop width must be 200 <= 0 <= 32766`
> — SDL reports a 0×0 display. Build SDL 3.2.30 and install it where the app
> looks (`~/opt/sdl3`, or point `AVD_SDL_LIBS` at its `lib` dir):
>
> ```bash
> git clone --depth 1 --branch release-3.2.30 https://github.com/libsdl-org/SDL.git
> cmake -S SDL -B SDL/build -G Ninja -DCMAKE_BUILD_TYPE=Release \
>   -DSDL_STATIC=OFF -DSDL_TESTS=OFF -DSDL_EXAMPLES=OFF \
>   -DCMAKE_INSTALL_PREFIX=$HOME/opt/sdl3
> cmake --build SDL/build && cmake --install SDL/build
> ```
>
> The app adds `AVD_SDL_LIBS` (default `~/opt/sdl3/lib`) to `LD_LIBRARY_PATH` for
> the client when that directory exists, so it is picked up automatically.

### Connection tuning

The session **auto-adapts to your machine** — it reads your display layout from
the compositor and sets the remote accordingly:

- **Scale** follows your display's HiDPI factor — HiDPI (2×) → `200%`,
  standard/ultrawide (1×) → `100%` — so text isn't tiny or huge.
- **Multi-monitor** follows your actual monitor count — one monitor → single
  fullscreen; two or more → the remote spans them (`/multimon`).

**Most people never need to touch this** — it auto-adapts. If you do want to
override it, the easiest way is right inside the app.

#### In-app settings (no terminal, remembered per workspace)

- **Per workspace:** right-click a workspace tile → set its **Display scale**,
  **Monitors** (single / all / automatic), **Server certificate**, **Session
  authentication**, **Microphone**, **Shared folder**, **Client shortcuts**, and any **Advanced
  flags** — plus, on a **RemoteApp** tile only, **Open RemoteApp as**. These are
  remembered per resource, so a RemoteApp and a full Desktop can differ.
- **Defaults for everything:** the **Settings (gear) menu → Default settings…** sets the
  fallback used by any workspace left on "Automatic", plus the account-wide
  **Sign-in browser** identity.

Precedence is: a workspace's own setting → your Default settings → automatic
detection. (Environment variables, below, override even these — for scripting.)

**Server certificate (verify / don't verify).** By default the app **verifies
the session host's certificate**, pinning it on first connect (FreeRDP's
trust-on-first-use) and refusing the session if that certificate later changes —
protection against a man-in-the-middle. **If you can't connect** — a
"certificate changed" / verification error, common on **pooled** host pools
whose session hosts present different certificates each time, or after a host is
rebuilt — set **Server certificate → Don't verify** for that workspace (or in
Default settings). That restores the old behaviour of accepting any certificate.
Leave it on **Verify** whenever you can; only turn it off if it's actually
blocking you. (Scripting override: `AVD_CERT=ignore` or `AVD_CERT=verify`.)

**Open RemoteApp as (app window / full desktop).** A **RemoteApp** tile is a
single published app (e.g. a line-of-business tool) rather than a full desktop.
The bundled SDL client's RemoteApp/RAIL window integration is limited and the app
window may never appear — the session connects, shows "Loading", and then looks
stuck or drops. If that happens, right-click that tile → **Settings** → set
**Open RemoteApp as → Full desktop**. The app then connects to the host's
**whole desktop** so you can launch the published app from inside it, the way a
desktop tile works.

*Why this route.* True single-window RemoteApp (RAIL) rendering needs a client
that can draw remote app windows on their own; the bundled SDL FreeRDP marks its
RAIL support experimental and, in practice, draws no window for these tiles, so
the session just hangs. Rather than ship a heavier RAIL-capable client to
everyone for one edge case, this option sidesteps RAIL entirely: it rewrites only
that session's downloaded `.rdp` to request a full desktop instead of a published
app, while keeping the RemoteApp's routing info (`RemoteApplicationProgram` and
`loadbalanceinfo`, which Azure Virtual Desktop's endpoint resolver still requires)
intact so AVD can broker the host. It applies to that one RemoteApp tile only, is
**off by default**, and is never shown on Desktop tiles.

> **Backend requirement.** This only works if the RemoteApp's host pool /
> application group will actually hand out a **full desktop** session to your
> account. Many AVD deployments publish an app group as RemoteApp-only and do not
> grant desktop access on the same hosts — there the full-desktop request is
> refused and you will not connect. If you can't log in after switching, the host
> isn't offering a desktop and this toggle can't help; you'd need the admin to
> grant desktop access (or a RAIL-capable client).

(Scripting override: `AVD_REMOTEAPP=desktop`.)

**Keyboard layout (System / a Windows layout).** Announces a remote keyboard to
the session host for every Desktop and App (`/kbd:layout:…`). **System** (the
default) lets FreeRDP match your local layout. Change it under **Default
settings… → Keyboard layout**; it applies on the next *new* session (reconnects
to an already-open Windows session keep the previous layout). Override with
`AVD_KBD`.

**Shared folder (off / home / custom).** Redirects a local directory into the
remote session so it appears under **This PC** as a `\\tsclient\…` drive —
works for both **Desktop** and **RemoteApp** tiles. **Home folder** shares your
Linux home (`+home-drive`); **Custom folder…** picks any path (`/drive:share,…`).
Off by default. Your host pool / Intune policy can still block drive
redirection even when the client offers it.

(Scripting override: `AVD_SHARE=home` or `AVD_SHARE=/path/to/folder`.)

**Client shortcuts (Right Shift + key).** The bundled SDL client reserves
Right Shift + key for its own shortcuts (D disconnects, Enter toggles
fullscreen, R resizable, G keyboard grab, M minimize), so those keys never reach
the remote desktop — and if Right Shift is seen as held (e.g. a stuck modifier
under XWayland), an ordinary Ctrl+D can end the session. Set **Client
shortcuts → Disabled** to pass every key through. The choice is written to
FreeRDP's own `~/.config/freerdp/sdl-freerdp.json` (`SDL_KeyModMask`) on each
connect; **Automatic** leaves that file untouched.

**Sign-in browser (if your organization blocks Linux at sign-in).** Some
tenants have a Conditional Access policy that only lets you sign in from a
**Windows device** or **Microsoft Edge**, and it decides that from the browser
identity (User-Agent) the sign-in sends. The built-in sign-in window is Linux
WebKit, so such a tenant blocks it — the same wall you hit in a web browser
until you install a "User-Agent switcher" extension. This setting is that
switch, built in: in **⋯ menu → Default settings…** set **Sign-in browser** to
**Microsoft Edge on Windows** (or **Google Chrome on Windows**) and every
sign-in window presents that identity instead, which is enough to satisfy those
policies. **Custom…** lets you paste any User-Agent string verbatim.

Leave it on **Automatic** unless a sign-in is actually being blocked —
**Automatic** is the normal Linux identity and is what everyone who isn't behind
such a policy should keep.

It is a single, **account-wide** choice (so it lives in Default settings, not on
individual workspaces): the first account sign-in and every connection share one
signed-in session, so they must all present the **same** identity — if they
differed, Microsoft would see an inconsistent device for that session and refuse
to connect. The setting changes only the sign-in window's identity — not the
remote session — and takes effect on your next sign-in.

**Open a downloaded .rdp (if your tenant blocks the feed on Linux entirely).**
Some hardened tenants — many US Government / DoD ones — have a Conditional
Access policy that refuses an unmanaged Linux device a token for the **workspace
feed** at all, so the app can't discover your desktops no matter how you sign in.
If you can still download a `.rdp`/`.rdpw` from the AVD web client
(`https://client.wvd.azure.us/arm/webclient/` on Gov, or the commercial
equivalent), the app can connect that file directly: **⋯ menu → Open a
downloaded .rdp…** (also offered on the sign-in screen). It appears as a tile
under a **Local .rdp files** account and connects with the normal flow — the
connection's own sign-in opens in your **system browser** so a smart card / CAC
or certificate can be presented (the built-in window can't). For a downloaded
`.rdp` you finish in the browser and **paste the final address back** into the
app; the app waits for that paste, so there's no race. (The automatic, no-paste
hand-back described under *smart card / CAC* below is for **feed** sign-in and
feed-discovered connections — a local `.rdp` keeps the paste step, because it
carries its own connection details rather than a feed token.) New tiles default
to `/smartcard` in **Advanced flags**; edit them per tile.

This works because only the *feed* token is blocked for these tenants — the
per-connection sign-in is allowed, which is exactly what the manual
`xfreerdp3 … /azure:… /smartcard` workaround relies on. Set `AVD_CLOUD=usgov`
(see below) so the connection targets the Gov Entra endpoints. If your tenant
*doesn't* block the feed, just sign in normally; you don't need this.

**Sovereign clouds (US Gov, China).** By default the app targets the
**commercial** Azure cloud. On a Microsoft **sovereign** cloud, pick the cloud
in **Default settings → Azure cloud** so the workspace feed, the sign-in
authority, and the connection-time token all target that cloud's endpoints as
one matched set. The choice applies when you restart the app (and you sign in
again on the new cloud). The three clouds with a live AVD feed are:

- **US Government** — Azure Government (GCC High and DoD share these endpoints:
  feed `rdweb.wvd.azure.us`, Entra `login.microsoftonline.us`)
- **China (21Vianet)** — Azure China (feed `rdweb.wvd.azure.cn`, Entra
  `login.partner.microsoftonline.cn`)
- **Commercial (global)** — the default

Prefer the setting. The `AVD_CLOUD` environment variable still works and
**overrides** the setting when present (`usgov`, `china`, or `commercial`) — set
it with `flatpak override --user --env=AVD_CLOUD=usgov
io.github.shakeelosmani.avd_feed_connect`, or export it before launching. When
the override is set the in-app picker shows the active cloud and is locked. It
is one choice for the whole app. (The public Remote Desktop client's sign-in
redirect stays on its registered commercial host even on a sovereign cloud —
that is expected, and is the combination that actually connects a Gov AVD from
Linux.)

**Signing in with a smart card / CAC / PIV (certificate-based auth).** The
built-in sign-in window is Linux WebKit, which has no PKCS#11 bridge and so
**cannot present a client certificate** — a tenant that enforces
certificate-based auth (CBA) fails before the card is ever read. Sign in through
your **real browser** instead, which already talks to the reader: on the sign-in
screen click **Sign in with a browser instead** (under the main button). The app
opens your system browser, you authenticate with the card there, and it captures
the result on a local redirect; this also covers the connection-time sign-in, so
a CAC/PIV sign-in works end to end.

The choice is **sticky and account-wide** — once on, every sign-in and re-auth
uses the browser, because a tenant that needs a card needs it every time. To turn
it back off (say, on a commercial account that doesn't need it), **⋯ menu →
Default settings…** and uncheck **Use the system browser to sign in**; sign-in
then returns to the built-in window. `AVD_BROWSER_SIGNIN=1`/`0` forces it on or
off for scripting.

How the browser hands the result back depends on the cloud. On **commercial**
it uses a loopback redirect (`http://localhost:…`) and the browser lands on a
"you can close this tab" page. On a **sovereign cloud** that loopback isn't
registered for the sign-in client (every US Gov CAC sign-in otherwise fails with
`AADSTS50011`), so the app instead registers an OS handler for the broker
redirect and the browser hands the result straight back — your browser will ask
once to **"Open avd_feed_connect?"**; allow it and the app captures the sign-in
with no copy/paste. One cosmetic quirk on that path: the browser tab is left
**spinning with no completion page** (the final redirect is an app handoff, not
a web page). That's expected — the app shows a "you can close the browser tab"
notice once you're signed in. If the handoff doesn't fire (no handler
registered), use **Paste the address instead** in the sign-in window as a
fallback.

On a sovereign cloud the **connection-time** sign-in (when you open a desktop)
now uses that same no-paste handoff automatically: the app hands FreeRDP the
token it already holds for the connection gateway, so that prompt is skipped
entirely, and routes the remaining session-host sign-in through the broker
redirect, so the browser hands the code back instead of you copying a link. You
sign in once, for the desktop itself, with the same **"Open avd_feed_connect?"**
prompt and spinning-tab-then-"you can close it" behaviour as the feed; the paste
field stays as a fallback. (Confirmed end to end on a US Gov tenant with a CAC.)
`AVD_SCHEME_SIGNIN=1` forces both the feed and the connection broker-redirect
capture on **commercial** too (useful if a firewall blocks the loopback port, or
to test the chain) — on sovereign clouds it's already the default.

If browser sign-in on **commercial** ends with `AADSTS50011` ("the redirect URI
'http://localhost:…' does not match"), turn on **Default settings… → Return the
browser sign-in through an app link** (under **Use the system browser to sign
in**). The feed sign-in then uses the same broker redirect and "Open
avd_feed_connect?" handoff as the sovereign clouds.

**Resizable window (dynamic resolution):** by default the session opens
fullscreen. If you'd rather have a resizable window whose remote resolution
follows the window as you resize it, add `/dynamic-resolution` to that
workspace's **Advanced flags**. The session then starts windowed (toggle
fullscreen any time with Ctrl+Shift+Enter). Fullscreen and `/dynamic-resolution`
can't be combined, so the app only forces fullscreen when this flag isn't set;
it also clears the feed's smart-sizing property, which would otherwise conflict.
Dynamic resolution runs on a **single monitor** — when it's set, the app ignores
multi-monitor selection for that session (leave it off to span monitors).

**Advanced flags reference.** The **Advanced flags** field takes raw
`sdl-freerdp` options, appended verbatim to the connection. Anything FreeRDP
accepts works; these are the ones people reach for most:

| Flag | What it does |
|---|---|
| `/dynamic-resolution` | Open a resizable window; the remote resolution follows the window instead of a fixed fullscreen size (see above). |
| `/d:AzureAD` | Override the NLA logon domain (the app sends an empty domain by default; a few host pools want `AzureAD` or an on-prem domain instead). |
| `/multimon` / `-multimon` | Force multi-monitor on / off, overriding the automatic monitor-count choice. Same as the **Monitors** setting. |
| `/gfx` | Force the GFX (RemoteFX/H.264) graphics pipeline — smoother video on capable host pools. |
| `/network:auto` | Let FreeRDP auto-detect the link and tune codecs/latency for it. |
| `-themes` / `-wallpaper` | Drop remote desktop themes / wallpaper to save bandwidth on slow links. |
| `/usb:id,dev:<vid>:<pid>` | Redirect one USB device by vendor:product ID (from `lsusb`); needs local read-write access to that device node. See FreeRDP's [Command-Line Interface](https://github.com/FreeRDP/FreeRDP/wiki/CommandLineInterface) wiki for the full syntax. |

Flags set here take precedence over the app's automatic choices, and
`AVD_EXTRA_ARGS` (below) is appended after them for scripting.

**How to enter them.** Type the flags into the **Advanced flags** field exactly
as you would on a command line — **separated by spaces**, and you can combine as
many as you like. Flags that take a value use a colon, with no space around it.
Examples (each line is what you'd put in the field):

```
/dynamic-resolution
```
Resizable window, remote follows the window size.

```
/dynamic-resolution /gfx
```
Resizable window **and** the H.264 graphics pipeline — two flags, space-separated.

```
/d:AzureAD
```
Force the NLA logon domain to `AzureAD` (for a host pool that rejects the empty
default).

```
/dynamic-resolution /gfx -wallpaper -themes
```
A slow-link profile: resizable window, GFX codec, and strip the remote wallpaper
and themes to save bandwidth — four flags at once.

If a value ever contains a space, quote it like on a shell (e.g.
`/drive:home,"/my folder"`); the field is parsed with the same rules.

#### Advanced: environment-variable overrides

These are for power users / scripting and win over the in-app settings. Set them
graphically (no terminal) with [**Flatseal**](https://flathub.org/apps/com.github.tchx84.Flatseal):
install it from your software center (search "Flatseal"), pick **AVD Feed +
Connect Linux**, open the **Environment** section, and add a line like
`AVD_SCALE=150`. Or from a terminal:

```bash
flatpak override --user --env=AVD_SCALE=150 io.github.shakeelosmani.avd_feed_connect
```

Both methods write the same setting.

#### The variables

| Variable | Effect |
|---|---|
| `AVD_SCALE` | Force the remote scale percentage (`100`, `125`, `150`, `200`, …). Overrides the auto HiDPI detection. |
| `AVD_MULTIMON` | Force multi-monitor on (`1`/`on`) or off (`0`/`off`). Overrides the auto monitor-count detection. |
| `AVD_REMOTEAPP` | `desktop` opens **every** RemoteApp tile as the host's full desktop instead of the app window (the per-tile **Open RemoteApp as** setting does the same for one tile). |
| `AVD_MIC` | `0`/`off` stops redirecting your microphone into the session, `1`/`on` forces it. Overrides the **Microphone** setting (on by default). |
| `AVD_SHARE` | `home` redirects your home folder into the remote session; `off` disables sharing; any other value is treated as a folder path. Overrides the **Shared folder** setting. |
| `AVD_KBD` | Remote keyboard layout FreeRDP announces to the session host (`0x00000407`, `German`, …). Overrides Default settings → **Keyboard layout**. Empty / `system` leaves FreeRDP matching the local layout. |
| `AVD_EXTRA_ARGS` | Extra `sdl-freerdp` flags appended verbatim, e.g. `"/gfx"`, `"/network:auto"`, or your own `/multimon` / `-multimon` (which then wins over the auto choice). |
| `AVD_SDL_FREERDP` | Path to the `sdl-freerdp` binary (defaults to the bundled one). |
| `AVD_TRAY` | `0`/`off` disables the tray icon (closing the window then always quits). |
| `AVD_CLOUD` | Target a Microsoft sovereign cloud: `usgov` (Azure Government), `china` (21Vianet), or `commercial` (default). Switches the feed, sign-in, and token endpoints for the whole app as one set. |
| `AVD_BROWSER_SIGNIN` | Force system-browser sign-in on (`1`/`on`) or off (`0`/`off`), overriding the **Use the system browser to sign in** toggle. Needed for smart card / certificate (CBA) tenants. |
| `AVD_SCHEME_SIGNIN` | On **sovereign clouds** both the *feed* and the *connection-time* sign-in already capture via the broker-redirect OS handler with no copy/paste; this flag is not needed there. `1`/`on` forces that same no-paste capture on **commercial** (both legs) — useful if a firewall blocks the loopback port, or to test the chain. For the connection leg the app hands FreeRDP the token it already holds (skipping the gateway prompt) and auto-catches the session-host redirect. |

Connections are launched over X11/XWayland (`GDK_BACKEND=x11`) because FreeRDP's
SDL client is unstable on native Wayland; this is automatic.

## Signing in — and why you might be asked again

The app keeps you signed in the way the Windows App does: your workspaces (and
their icons) are saved and shown instantly on launch, and the access token is
renewed silently in the background with the refresh token. Normally you only
see the sign-in page on first run or after **⋯ → Sign out**.

If you are instead asked to sign in **every time** you open the app or connect,
that is your organization's **Conditional Access sign-in frequency** policy,
not the app. The tell-tales are the status bar ("your organization requires
signing in again (Conditional Access sign-in frequency)") and, in a terminal,
`token refresh failed … AADSTS70043 … maximum allowed lifetime for this request
is 300` — Entra refuses to renew the Azure Virtual Desktop token unless you
signed in within the last *N* minutes (300 s is the "Every time" setting). No
client can renew silently under that rule; the official clients usually avoid
the prompt only because the policy excludes managed/compliant devices, which a
Linux machine typically isn't. Your admin can see which policy fired under
Entra → Sign-in logs.

The app makes that as painless as it can: the saved workspaces stay on screen,
and because your Microsoft SSO session is remembered between launches, the
re-auth is usually a **single click** on your account (no password re-entry)
rather than a full password+MFA — unless the policy is strict enough to demand
fresh credentials. The workspace you double-clicked then connects on its own
once you're back in.

## Host pools that use NLA (username + password)

Some AVD host pools aren't set up for **Microsoft Entra ID RDP authentication**
(their feed `.rdp` has no `enablerdsaadauth`). The app detects this and connects
with **NLA** instead of the token flow: it passes your account as the username
and an **empty domain**, and FreeRDP prompts you for your password each time you
connect (it isn't stored). Your Entra sign-in is still used for the feed and the
gateway — the password is only for the session-host logon.

- **Hybrid (Active Directory) joined** hosts work this way with your normal
  domain password.
- A **pure Entra-ID-joined** host that requires NLA **can't be reached from
  Linux** — that path (PKU2U) needs Windows-only components. The fix is to have
  your admin enable *Microsoft Entra ID authentication* on the host pool, after
  which sign-in is token-based with no password prompt.
- If your host pool needs a specific domain instead of the empty default, set it
  in a workspace's **Advanced flags** (e.g. `/d:AzureAD`).

## Microsoft Teams calls

Teams **chat and file sharing work**, and **call audio (plus, experimentally,
video) can be media-optimized** by a bundled add-in — see *Teams call
optimization* below. Microsoft's Teams optimization, the *WebRTC Redirector*
that hands call media to the client over a dedicated virtual channel, is
officially only in the Windows App and Microsoft Remote Desktop clients, and
upstream FreeRDP has no such channel.

With optimization **off** (the default), Teams runs call media **on the session
host itself** (no "AVD Media Optimized" banner). That only works if the host can
reach Teams' media relays directly — outbound **UDP 3478–3481** to the
Teams/Microsoft 365 media IP ranges. On host pools where that egress is locked
down, calls started inside the session fail to connect (Teams logs a
`MediaWhitelistingIssue` / `no relays` ICE error) even though the same account
places calls fine from the Windows App, where media is redirected to the local
device instead.

### Teams call optimization (beta)

The app bundles [**freerdp-teams-redir**](https://github.com/vchegwidden/freerdp-teams-redir),
an unofficial FreeRDP 3 add-in that implements the client side of that
redirector, so call media runs on **your local microphone, speakers and camera**
via libwebrtc instead of the session host's route to the Teams relays. Turn it
on in **Settings → Optimize Teams calls** (off by default). After connecting,
**restart Teams in the session once**; Teams then shows **"AVD media
optimized"** on a call.

- **Audio is the solid part**, and is what the setting enables on its own.
- **Camera and video are experimental** and off by default (a second, nested
  checkbox). While optimization is on, Teams takes its camera from this add-in,
  so with video **off** a call has **no camera** — other apps in the session
  still use the normal redirected camera as usual. With video **on** you get
  your webcam in calls, but it is early: your video opens in a separate window,
  sharing your own screen is not supported, and because the add-in runs inside
  the FreeRDP process a crash in it can end the session.

With optimization off, the options for calls are the host-side path above: ask
your admins to permit the session host's outbound UDP to the Teams relays, or
place the call from a Teams client outside the VM.

## Status

Working: feed discovery, keyring-backed sign-in with click-through re-auth,
the workspace grid, silent connect, camera/mic/multi-monitor, and self-updating
Flatpak install. Contributions welcome.

## License

MIT for this app's code. Bundled components keep their own licenses (FreeRDP:
Apache-2.0, SDL: Zlib).

### Optional GNOME connection workspaces

On GNOME, in **Default settings**, enable **Start connection in a new virtual desktop** to
place desktop connections in separate GNOME workspaces. A resource's settings
can inherit the default, enable it, or disable it. Remote apps are unaffected.
The app switches to the session's workspace after successful logon. The default
is disabled; without the companion extension, connections open normally. The
option is hidden on other desktops, and saved enabled preferences do not invoke
GNOME integration there. Backend selection is separate from the preference and
launch lifecycle so future desktop integrations can supply their own capabilities;
this release implements only GNOME. No generic Wayland support is assumed.

GNOME Wayland requires the small companion Shell extension in
`gnome-extension/avd-workspaces@avd-feed-connect` (GNOME Shell 50). To install it
manually from a source checkout, copy that directory into
`~/.local/share/gnome-shell/extensions/`, log out and back in, then enable
**AVD connection workspaces** in GNOME Extensions. Installation and enablement
are explicit user actions; the app never performs either automatically.
The Flatpak manifest includes permission for the extension's dedicated D-Bus
name. Existing installations need a build containing that permission.

Placement uses an exact random FreeRDP window title rather than resource names
or sandbox PIDs. It waits briefly for the desktop window after logon, reuses an
empty trailing workspace when available, and otherwise appends one. Reconnects
and focus actions reuse the session; failed launches create no workspace.
No global workspace settings are changed and no workspace is deleted: GNOME
reclaims empty dynamic workspaces normally; with fixed workspaces, an existing
empty workspace is reserved, or placement falls back to the current workspace
if none is available. The configured number of workspaces is preserved. On secondary monitors GNOME's existing
“Workspaces on primary display only” preference still applies. Display hotplug
windows created later by FreeRDP are outside the initial placement attempt.

### UI translations

Select **Settings → Language** to use the system language or choose English,
Latin American Spanish, Spain Spanish, or Argentina Spanish. Changes are saved
and applied immediately, including open settings and tray menus. System selection
uses `LANGUAGE` (first preference), then `LC_ALL`, `LC_MESSAGES`, and `LANG`;
`C`/`POSIX` message locales always use English. Latin American Spanish locales
map to `es-419`; unsupported languages and regions use English.

English strings stay in Python source. UTF-8 JSON catalogs in
`src/avd_feed_connect/locales/` use the English string as their key. `es.json`
is deliberately shared by all three Spanish variants; regional files contain
only wording overrides. A missing or empty translation falls back to the
English source. Keep named `{placeholders}`, newlines and technical identifiers
intact. The supported languages use singular for one and plural otherwise.
To add or update translations, edit those catalogs and validate with:

```sh
python -m pytest tests/test_i18n.py
python -m pip wheel --no-deps .
```

The catalog tests check source coverage and placeholder consistency. Setuptools
includes catalogs as package data; the Flatpak manifest copies the entire
Python package, including these catalogs, without a separate compilation step.
