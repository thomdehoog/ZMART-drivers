"""Read the parfocality and parcentricity values the microscope stand keeps per objective.

When you change objectives, the stand shifts the focus a little (parfocality)
and the stage a little (parcentricity), so that the same spot of the sample
stays in view and in focus. It keeps one set of these numbers for each
position of the objective turret. This script reads them. It changes nothing.

It starts from two things that LAS X writes down in plain text:

1. The stand's log, ``lms-DMI8-USB-shared.log``. Every question LAS X asks the
   stand, and every answer, is in it. For each turret position it shows
   parameter 6 (parfocality, in focus steps) and parameters 20 and 21
   (parcentricity X and Y, in nanometres).
2. LAS X's hardware configuration file, ``lasx-ahmconfig.xml``. It says that
   LAS X offers the stand to other programs on this computer, and that such a
   program asks for the unit called ``inplace``.

With those, the script connects to the running LAS X through Leica's hardware
model library (``hwmodel2.dll``, which Leica's ``what's this.txt`` in the same
folder describes), asks the library which units, interfaces and properties it
has, and finds the three values by comparing them with the numbers in the log.

LAS X must be running. The script joins LAS X's own connection to the stand;
it never opens the stand itself, and it stops at once if a stand or USB driver
is loaded into its own process, because that would mean it did not join.

Seen on the STELLARIS (DMi8 stand), 2026-12-03: LAS X 4.9, hardware model
library 2.5.5.15330.

Author: Thom de Hoog, Center for Microscopy and Image Analysis (ZMB),
        University of Zurich (thom.dehoog@zmb.uzh.ch, thomdehoog@gmail.com)
"""

import os
import re

HARDWARE_MODEL_FOLDER = (
    r"C:\Program Files\Leica Microsystems CMS GmbH\LAS X\SHARED\Hardware Model\Bin64"
)
STAND_LOG = r"C:\ProgramData\Leica Microsystems\LAS X\lms-DMI8-USB-shared.log"

#: Drivers that only the program holding the stand's connection may load.
STAND_DRIVERS = ("valentine.dll", "uniusb.dll", "cmusb.dll", "uniserial.dll")

#: The stand's parameters, as its log numbers them.
PARFOCALITY, PARCENTRICITY_X, PARCENTRICITY_Y = 6, 20, 21
LABELS = {
    PARFOCALITY: "parfocality",
    PARCENTRICITY_X: "parcentricity X",
    PARCENTRICITY_Y: "parcentricity Y",
}


def values_in_the_stand_log():
    """The last values the log shows, as ``{turret position: {parameter: value}}``."""
    answer = re.compile(r'RECEIVED: "76033 (\d) (6|20|21) (\d+)"')
    values = {}

    with open(STAND_LOG, encoding="utf-8", errors="replace") as log:
        for line in log:
            found = answer.search(line)
            if found:
                position, parameter, value = (int(text) for text in found.groups())
                values.setdefault(position, {})[parameter] = value

    return {position: read for position, read in values.items() if len(read) == 3}


def connect():
    """Join the running LAS X as a client and hand back the stand's top unit."""
    os.add_dll_directory(HARDWARE_MODEL_FOLDER)
    os.environ["PATH"] = HARDWARE_MODEL_FOLDER + os.pathsep + os.environ["PATH"]

    from pythonnet import load

    load("netfx")
    import clr

    clr.AddReference(os.path.join(HARDWARE_MODEL_FOLDER, "hwmodel2.dll"))
    from LeicaMicrosystems.HardwareModel import HardwareModel

    model = HardwareModel.TheHardwareModelInDirectory(HARDWARE_MODEL_FOLDER)
    model.SetConfigFileName(os.path.join(HARDWARE_MODEL_FOLDER, "lasx-ahmconfig.xml"))
    stop_if_a_stand_driver_was_loaded()

    # "inplace" is the client the configuration file defines; LAS X is the server.
    stand = model.GetUnit("inplace")
    stop_if_a_stand_driver_was_loaded()
    return stand


def stop_if_a_stand_driver_was_loaded():
    """End the script when this process holds a stand driver: it did not join LAS X."""
    from System.Diagnostics import Process

    loaded = [module.ModuleName for module in Process.GetCurrentProcess().Modules]
    wrong = [name for name in loaded if name.lower() in STAND_DRIVERS]
    if wrong:
        print(f"Stopping: {wrong} was loaded into this process. Nothing was touched.")
        os._exit(2)


def all_units(unit):
    """This unit and every unit below it."""
    yield unit
    below = unit.GetUnits()
    for number in range(below.NumUnits() if below is not None else 0):
        yield from all_units(below.GetUnit(number))


def properties_of(unit):
    """The unit's properties: the one of its interfaces that says it holds them."""
    interfaces = unit.GetInterfaces()
    for number in range(interfaces.NumInterfaces()):
        held = interfaces.GetInterface(number).GetObject()
        if held is not None and held.GetType().Name == "Properties":
            return held
    return None


def whole_numbers_below(properties, path=()):
    """Every whole-number value below these properties, each with the path to it.

    A path is a tuple of steps: ``("property", id)`` for a property, and
    ``("position", index)`` for one entry of a list.
    """
    if properties is None or len(path) > 8:
        return

    for number in range(properties.NumProperties()):
        one = properties.GetProperty(number)
        if one is not None:
            step = ("property", one.GetId())
            yield from whole_numbers_in(one.GetValue(), path + (step,))


def whole_numbers_in(value, path):
    """The whole numbers in one value, which may be a number, a list or a group."""
    kind = value.GetType().Name if value is not None else None

    if kind == "PropertyValueInt":
        yield path, int(value.GetValue())

    elif kind == "PropertyValueProperties":
        yield from whole_numbers_below(value.GetProperties(), path)

    elif kind == "PropertyValueArray":
        for index in range(value.MinIndex(), value.MaxIndex() + 1):
            entry = value.GetValue(index)
            if entry is not None:
                yield from whole_numbers_in(entry, path + (("position", index),))


def places_of_the_values(numbers, in_log):
    """Where the library keeps each of the stand's three values.

    Returns ``{parameter: (place, nanometres per unit)}``. A place is a path
    with the turret position left open. Parfocality is the same number in the
    log and in the library. Parcentricity is in nanometres in the log and in
    stage steps in the library, so there the two must differ by one constant
    factor for every turret position.
    """
    per_place = {}
    for path, value in numbers:
        positions = [index for kind, index in path if kind == "position"]
        if len(positions) == 1:
            place = tuple(
                (kind, None if kind == "position" else number) for kind, number in path
            )
            per_place.setdefault(place, {})[positions[0]] = value

    found = {}
    for place, value_at in per_place.items():
        if not all(value_at.get(position) for position in in_log):
            continue

        for parameter in LABELS:
            factors = [in_log[p][parameter] / value_at[p] for p in in_log]
            same_factor = max(factors) - min(factors) < 1e-4 * factors[0]
            exact = all(factor == 1.0 for factor in factors)

            if parameter == PARFOCALITY and exact:
                found[parameter] = (place, None)
            elif parameter != PARFOCALITY and same_factor and 1.5 < factors[0] < 50:
                found[parameter] = (place, sum(factors) / len(factors))

    return found


def describe(place):
    return " / ".join(
        "[turret position]" if kind == "position" else f"property {number}"
        for kind, number in place
    )


def main():
    in_log = values_in_the_stand_log()
    print("The stand's log (turret position: parfocality, parcentricity X, Y):")
    for position, read in sorted(in_log.items()):
        print(
            f"   {position}: {read[PARFOCALITY]} steps, "
            f"{read[PARCENTRICITY_X]} nm, {read[PARCENTRICITY_Y]} nm"
        )

    stand = connect()
    turret = next(
        unit
        for unit in all_units(stand)
        if "nosepiece" in unit.GetName().lower() and "corr" not in unit.GetName().lower()
    )
    print(f"\nThe objective turret: {turret.GetName()}")

    numbers = list(whole_numbers_below(properties_of(turret)))
    stop_if_a_stand_driver_was_loaded()
    places = places_of_the_values(numbers, in_log)

    print("\nWhere the hardware model library keeps them:")
    for parameter, label in LABELS.items():
        if parameter not in places:
            print(f"   {label}: not found")
            continue
        place, nm_per_unit = places[parameter]
        unit = "the log's number" if nm_per_unit is None else f"{nm_per_unit:.4f} nm each"
        print(f"   {label}: {describe(place)}   ({unit})")


if __name__ == "__main__":
    main()
