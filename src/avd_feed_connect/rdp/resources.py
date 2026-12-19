"""Download a resource's ready-to-use .rdp file from its feed ResourceFile URL."""

import hashlib
import os
import re
import sys

from .. import config, http
from ..i18n import _ as tr


def download_rdp(token, res, output_dir=None):
    """Fetch resource ``res``'s .rdp text and write it under the feed data dir,
    returning the path. ``res`` is a resource dict from the feed."""
    if not res["rdp_url"]:
        sys.exit(tr("Resource {resource} has no ResourceFile URL").format(resource=repr(res["title"])))
    st, _, rdp = http.get(res["rdp_url"], token)
    if st != 200:
        sys.exit(tr("RDP download failed ({status}): {details}").format(status=st, details=rdp[:300]))
    directory = output_dir or config.OUT
    os.makedirs(directory, mode=0o700, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", res["title"])[:80]
    if output_dir:
        safe += "_" + hashlib.sha256(res["id"].encode()).hexdigest()[:16]
    path = os.path.join(directory, safe + ".rdp")
    with open(path, "w") as f:
        f.write(rdp)
    strip_rdp_usb_redirect(path)
    return path


def rdp_property(path, name):
    """Return a .rdp property's value (the part after ``name:<type>:``), or None.

    .rdp lines are ``<name>:<type>:<value>`` (e.g. ``full address:s:host``);
    this returns the ``<value>`` for the first line whose name matches,
    case-insensitively. Any I/O error yields None."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                head, sep, rest = line.partition(":")
                if sep and head.strip().lower() == name.lower():
                    return rest.partition(":")[2].strip()
    except OSError:
        return None
    return None


def local_resource(path):
    """Build a GUI resource dict from a user-supplied .rdp/.rdpw file.

    Mirrors a feed resource's shape (``id``/``title``/``tenant``/``type``) so a
    locally opened file flows through the same tile and connect path, for tenants
    whose Conditional Access blocks feed sign-in from Linux but still lets a
    web-client-downloaded .rdp connect (issue #17). ``type`` is ``"RemoteApp"``
    when the file publishes a single app (``remoteapplicationmode:i:1``), else
    ``"Desktop"``. The id is stable for a given absolute path, so re-opening the
    same file updates its tile instead of duplicating it."""
    name = os.path.splitext(os.path.basename(path))[0].strip()
    mode = rdp_property(path, "remoteapplicationmode")
    is_app = mode == "1"
    app_name = (rdp_property(path, "remoteapplicationname")
                or rdp_property(path, "remoteapplicationprogram"))
    title = (app_name if is_app and app_name else name) \
        or rdp_property(path, "full address") or tr("Remote desktop")
    rid = "local-" + hashlib.sha256(os.path.abspath(path).encode()).hexdigest()[:16]
    return {"id": rid, "title": title, "tenant": tr("Local file"),
            "type": "RemoteApp" if is_app else "Desktop"}


def set_rdp_dynamic_resolution(path):
    """Remove feed settings that conflict with a dynamically resized window."""
    with open(path) as source:
        lines = source.read().splitlines()
    properties = {"smart sizing": "0", "screen mode id": "1"}
    lines = [line for line in lines
             if line.partition(":")[0].strip().lower() not in properties]
    lines.extend(f"{name}:i:{value}" for name, value in properties.items())
    with open(path, "w") as destination:
        destination.write("\n".join(lines) + "\n")


def rdp_is_remoteapp(path):
    """True when the feed .rdp is a RemoteApp (``remoteapplicationmode:i:1``).

    FreeRDP reads this property straight from the connection file and switches
    into RAIL (RemoteApp) mode, so the launcher needs to know before it adds any
    full-desktop flags (``/f``, ``/multimon``, ``/scale-desktop``) that conflict
    with RAIL. Safe to treat any I/O error as "not a RemoteApp"."""
    try:
        with open(path) as f:
            for line in f:
                head, _, val = line.partition(":i:")
                if head.strip().lower() == "remoteapplicationmode":
                    return val.strip() == "1"
    except OSError:
        pass
    return False


def set_rdp_desktop_mode(path):
    """Rewrite a RemoteApp .rdp so FreeRDP connects to the full desktop instead
    of launching the single published app in RAIL. Used by the
    ``AVD_REMOTEAPP=desktop`` fallback: flips ``remoteapplicationmode`` to 0 and
    drops ``alternate shell`` (and the RemoteApp display name/cmdline) so the
    session runs the normal desktop shell rather than the published app.

    ``remoteapplicationprogram`` and ``loadbalanceinfo`` are KEPT — FreeRDP's AVD
    ARM endpoint resolver requires both to broker the connection, and strips them
    out means ``arm_resolve_endpoint: loadBalanceInfo and RemoteApplicationProgram
    needed`` and no connection at all. With the mode at 0, their presence no
    longer triggers RAIL. Safe to no-op on any I/O error."""
    drop = ("remoteapplicationname", "remoteapplicationcmdline", "alternate shell")
    try:
        with open(path) as f:
            lines = f.read().splitlines()
        out, found = [], False
        for ln in lines:
            head = ln.partition(":")[0].strip().lower()
            if head == "remoteapplicationmode":
                out.append("remoteapplicationmode:i:0")
                found = True
            elif head in drop:
                continue
            else:
                out.append(ln)
        if not found:
            out.append("remoteapplicationmode:i:0")
        with open(path, "w") as f:
            f.write("\n".join(out) + "\n")
    except OSError:
        pass


def set_rdp_multimon(path, enabled):
    """Force the .rdp's ``use multimon`` property to match the chosen setting.

    AVD feed .rdp files ship ``use multimon:i:1`` and that connection-file
    property overrides sdl-freerdp's ``-multimon`` / ``/multimon`` CLI flag, so
    the in-app Single/All-monitors choice is only honored by rewriting the file
    itself (the CLI flag alone is ignored). Rewrites in place; safe to no-op on
    any I/O error.
    """
    val = "1" if enabled else "0"
    try:
        with open(path) as f:
            lines = f.read().splitlines()
        out, found = [], False
        for ln in lines:
            if ln.lower().startswith("use multimon:i:"):
                out.append(f"use multimon:i:{val}")
                found = True
            else:
                out.append(ln)
        if not found:
            out.append(f"use multimon:i:{val}")
        with open(path, "w") as f:
            f.write("\n".join(out) + "\n")
    except OSError:
        pass


def set_rdp_drivestoredirect(path, enabled):
    """Set ``drivestoredirect`` so the feed file does not block client drive shares.

    Many RemoteApp .rdp files ship ``drivestoredirect:s:`` (empty = no drives).
    Desktop feeds often already have ``*``. When the user enables a shared
    folder we force ``*`` so FreeRDP's ``+home-drive`` / ``/drive:`` flags are
    not ignored. Safe to no-op on any I/O error.
    """
    val = "*" if enabled else ""
    try:
        with open(path) as f:
            lines = f.read().splitlines()
        out, found = [], False
        for ln in lines:
            head = ln.partition(":")[0].strip().lower()
            if head == "drivestoredirect":
                out.append(f"drivestoredirect:s:{val}")
                found = True
            else:
                out.append(ln)
        if not found and enabled:
            out.append(f"drivestoredirect:s:{val}")
        with open(path, "w") as f:
            f.write("\n".join(out) + "\n")
    except OSError:
        pass


def strip_rdp_usb_redirect(path):
    """Drop ``usbdevicestoredirect`` so the feed file cannot force raw USB
    redirection on the client.

    Windows 365 Cloud PC feeds ship ``usbdevicestoredirect:s:*``, which FreeRDP
    3 turns into urbdrc ``device:*``: redirect every local USB device
    automatically. Without write access to the device nodes (stock Linux
    doesn't give unprivileged users that) the channel fails and takes the
    session down at post-connect (ERRCONNECT_POST_CONNECT_FAILED); libusb
    itself starts fine. Even with access, grabbing every device (keyboard,
    webcam, fingerprint reader) is not a sane default. No flag turns the
    channel off, so the property goes instead; ``/usb:`` in Advanced flags remains the opt-in for
    users whose USB permissions are set up. Safe to no-op on any I/O error.
    """
    try:
        with open(path) as f:
            lines = f.read().splitlines()
        out = [ln for ln in lines
               if ln.partition(":")[0].strip().lower() != "usbdevicestoredirect"]
        if len(out) == len(lines):
            return                      # nothing to strip: leave the file as-is
        with open(path, "w") as f:
            f.write("\n".join(out) + "\n")
    except OSError:
        pass


def set_rdp_audiocapture(path, enabled):
    """Set ``audiocapturemode`` (1 = redirect the local microphone, 0 = don't).

    AVD feeds usually ship ``audiocapturemode:i:1``, and FreeRDP loads the
    audio-input channel from it even without ``/microphone``, so turning the
    microphone off has to change the file. Safe to no-op on any I/O error.
    """
    val = 1 if enabled else 0
    try:
        with open(path) as f:
            lines = f.read().splitlines()
        out, found = [], False
        for ln in lines:
            if ln.partition(":")[0].strip().lower() == "audiocapturemode":
                out.append(f"audiocapturemode:i:{val}")
                found = True
            else:
                out.append(ln)
        if not found:
            out.append(f"audiocapturemode:i:{val}")
        with open(path, "w") as f:
            f.write("\n".join(out) + "\n")
    except OSError:
        pass
