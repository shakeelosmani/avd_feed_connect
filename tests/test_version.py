"""The version shown in the app footer must match the latest release in the
appstream metainfo, so a build never mislabels itself (as 0.14.0 did, shipping
with the footer still reading 0.13.0). Parsed from source rather than imported,
so the check needs no GTK/GI runtime."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path


def _app_version():
    text = Path("src/avd_feed_gui.py").read_text()
    match = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', text, re.MULTILINE)
    assert match, "APP_VERSION not found in src/avd_feed_gui.py"
    return match.group(1)


def _latest_metainfo_version():
    root = ET.parse("io.github.shakeelosmani.avd_feed_connect.metainfo.xml").getroot()
    versions = [r.get("version") for r in root.iter("release")]
    assert versions, "no <release> entries in metainfo"
    return versions[0]   # newest first, as the file is maintained


def test_footer_version_matches_latest_release():
    assert _app_version() == _latest_metainfo_version()
