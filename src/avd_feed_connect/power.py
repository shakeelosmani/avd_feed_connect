"""Whether the machine is running on mains power, from /sys/class/power_supply.

This path is readable inside the Flatpak sandbox, so no system bus (UPower)
permission is needed. Anything that can't be read counts as mains power, which
keeps the old behaviour (the session holds off the idle timer).
"""

import os

POWER_SUPPLY_ROOT = "/sys/class/power_supply"


def _read(path):
    with open(path, encoding="ascii", errors="replace") as f:
        return f.read().strip()


def on_ac_power(root=POWER_SUPPLY_ROOT):
    """Return True on mains power, False only when clearly on battery.

    - No system battery (a desktop PC), or nothing readable: True.
    - Any ``Mains`` or ``USB`` supply with ``online`` = 1: True. USB-C laptops
      can report the charger only as a USB supply.
    - Batteries with ``scope`` = ``Device`` (mice, headsets) are ignored.
    - Supplies found, none online: False. With no supply reporting ``online``
      at all, a system battery that says ``Discharging`` means battery.
    """
    try:
        names = os.listdir(root)
    except OSError:
        return True
    batteries = []
    supplies_seen = False
    for name in names:
        path = os.path.join(root, name)
        try:
            kind = _read(os.path.join(path, "type"))
        except OSError:
            continue
        if kind == "Battery":
            try:
                scope = _read(os.path.join(path, "scope"))
            except OSError:
                scope = ""
            if scope.lower() != "device":
                batteries.append(path)
        elif kind == "Mains" or kind.startswith("USB"):
            try:
                online = _read(os.path.join(path, "online"))
            except OSError:
                continue
            supplies_seen = True
            if online == "1":
                return True
    if not batteries:
        return True
    if supplies_seen:
        return False
    for path in batteries:
        try:
            if _read(os.path.join(path, "status")) == "Discharging":
                return False
        except OSError:
            continue
    return True
