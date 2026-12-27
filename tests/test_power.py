"""on_ac_power: mains/battery detection from a fake /sys/class/power_supply."""

import os

from avd_feed_connect.power import on_ac_power


def supply(root, name, **files):
    path = root / name
    path.mkdir()
    for key, value in files.items():
        (path / key).write_text(value + "\n")
    return path


def test_mains_online(tmp_path):
    supply(tmp_path, "AC", type="Mains", online="1")
    supply(tmp_path, "BAT0", type="Battery", status="Charging")
    assert on_ac_power(str(tmp_path)) is True


def test_mains_offline(tmp_path):
    supply(tmp_path, "AC", type="Mains", online="0")
    supply(tmp_path, "BAT0", type="Battery", status="Discharging")
    assert on_ac_power(str(tmp_path)) is False


def test_usb_c_charger_counts_as_mains(tmp_path):
    supply(tmp_path, "AC", type="Mains", online="0")
    supply(tmp_path, "ucsi-source-psy-USBC000:001", type="USB", online="1", scope="Device")
    supply(tmp_path, "BAT0", type="Battery", status="Charging")
    assert on_ac_power(str(tmp_path)) is True


def test_no_battery_is_mains(tmp_path):
    supply(tmp_path, "AC", type="Mains", online="0")
    assert on_ac_power(str(tmp_path)) is True
    assert on_ac_power(str(tmp_path / "missing")) is True


def test_peripheral_battery_only_is_mains(tmp_path):
    supply(tmp_path, "hidpp_battery_0", type="Battery", scope="Device", status="Discharging")
    assert on_ac_power(str(tmp_path)) is True


def test_peripheral_battery_ignored_on_laptop_battery(tmp_path):
    supply(tmp_path, "AC", type="Mains", online="0")
    supply(tmp_path, "BAT0", type="Battery", status="Discharging")
    supply(tmp_path, "hidpp_battery_0", type="Battery", scope="Device", status="Discharging")
    assert on_ac_power(str(tmp_path)) is False


def test_unreadable_files_are_mains(tmp_path):
    ac = supply(tmp_path, "AC", type="Mains")
    os.mkdir(ac / "online")           # read() fails with IsADirectoryError
    bat = supply(tmp_path, "BAT0")
    os.mkdir(bat / "type")
    assert on_ac_power(str(tmp_path)) is True


def test_battery_status_used_without_any_supply(tmp_path):
    supply(tmp_path, "BAT0", type="Battery", status="Discharging")
    assert on_ac_power(str(tmp_path)) is False
    (tmp_path / "BAT0" / "status").write_text("Not charging\n")
    assert on_ac_power(str(tmp_path)) is True
