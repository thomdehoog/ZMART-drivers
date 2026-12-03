"""Show, change and restore the parfocality and parcentricity values the stand keeps.

Please read ``STAND_OBJECTIVE_VALUES.md`` beside this file first. These numbers
belong to the microscope, not to one user: the stand uses them at every
objective change, for everybody, in LAS X as well as in ZMART. A wrong number
makes every objective change land in the wrong place until it is put right.

So this script is careful:

- ``show`` only reads.
- ``set`` first tells you what would change and stops. It writes only when
  you add ``--yes``.
- Before it writes anything it saves all current values to a backup file.
- After writing it reads the value back from the stand and shows it.
- ``restore`` puts back the values of a backup file.

    python set_stand_objective_values.py show
    python set_stand_objective_values.py set 3 parfocality 471183
    python set_stand_objective_values.py set 3 parfocality 471183 --yes
    python set_stand_objective_values.py restore <backup file> --yes

Values are in the stand's own steps. On the STELLARIS one parfocality step was
3.8045 nm of focus and one parcentricity step 4.8828 nm of stage travel
(2026-12-03), so a shift of 1 um is about 263 parfocality steps or 205
parcentricity steps. ``show`` prints both.

Three things to remember after a change:

- The stand uses the new value at the very next objective change.
- LAS X keeps its own copy from when it started, so LAS X shows the old value
  until it is restarted.
- The ZMART objective calibration was measured with the old values and has to
  be measured again.

LAS X must be running. The script joins LAS X's own connection to the stand,
exactly as ``read_stand_objective_values.py`` does.

Author: Thom de Hoog, Center for Microscopy and Image Analysis (ZMB),
        University of Zurich (thom.dehoog@zmb.uzh.ch, thomdehoog@gmail.com)
"""

import argparse
import datetime
import json
import sys
from pathlib import Path

from read_stand_objective_values import (
    all_units,
    connect,
    properties_of,
    stop_if_a_stand_driver_was_loaded,
)

# Where the hardware model library keeps the values, as
# read_stand_objective_values.py found them on the STELLARIS (2026-12-03):
# the turret's list of objectives, one entry per turret position, and in each
# entry the objective's own group of properties.
OBJECTIVE_LIST, OBJECTIVE_GROUP, ARTICLE_NUMBER = 4096, 4098, 4100
VALUES = {"parfocality": 4113, "parcentricity-x": 4121, "parcentricity-y": 4122}

#: Nanometres per step, to show a value in micrometres (STELLARIS, 2026-12-03).
NM_PER_STEP = {"parfocality": 3.8045, "parcentricity-x": 4.8828125, "parcentricity-y": 4.8828125}

#: The library's answer for a property that can only be read.
READ_ONLY = 1

#: A larger change than this is taken for a typing mistake (about 50 um).
LARGEST_CHANGE_STEPS = 13000

BACKUP_FOLDER = Path.home() / "zmart_stand_objective_values"


def objective_turret():
    """Join LAS X and hand back the properties of the objective turret."""
    stand = connect()
    turret = next(
        unit
        for unit in all_units(stand)
        if "nosepiece" in unit.GetName().lower() and "corr" not in unit.GetName().lower()
    )
    return properties_of(turret)


def objective_at(turret, position):
    """The group of properties of the objective in one turret position, or None."""
    objectives = turret.FindProperty(OBJECTIVE_LIST).GetValue()
    if not objectives.MinIndex() <= position <= objectives.MaxIndex():
        return None

    entry = objectives.GetValue(position)
    group = entry.GetProperties().FindProperty(OBJECTIVE_GROUP) if entry else None
    return group.GetValue().GetProperties() if group is not None else None


def read_all(turret):
    """Every position's values: ``{position: {"article": ..., "parfocality": ..., ...}}``."""
    objectives = turret.FindProperty(OBJECTIVE_LIST).GetValue()
    everything = {}

    for position in range(objectives.MinIndex(), objectives.MaxIndex() + 1):
        objective = objective_at(turret, position)
        if objective is None:
            continue
        row = {"article": str(objective.FindProperty(ARTICLE_NUMBER).GetValue().GetValue())}
        for name, number in VALUES.items():
            row[name] = int(objective.FindProperty(number).GetValue().GetValue())
        everything[position] = row

    return everything


def show(everything):
    for position, row in sorted(everything.items()):
        parts = [
            f"{name} {row[name]} steps ({row[name] * NM_PER_STEP[name] / 1000:.3f} um)"
            for name in VALUES
        ]
        print(f"position {position}, article {row['article']}: " + "; ".join(parts))


def save_backup(everything):
    """Write all values to a new file in the backup folder and hand back its path."""
    BACKUP_FOLDER.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    path = BACKUP_FOLDER / f"stand_objective_values_{stamp}.json"

    path.write_text(json.dumps(everything, indent=1), encoding="utf-8")
    return path


def write_one(turret, position, name, steps):
    """Write one value into the stand and hand back what the stand then answers."""
    value = objective_at(turret, position).FindProperty(VALUES[name])
    if value.GetInfo().GetAccessRights() == READ_ONLY:
        sys.exit(f"The stand does not let {name} of position {position} be changed.")

    value.GetValue().SetValue(int(steps))
    return int(objective_at(turret, position).FindProperty(VALUES[name]).GetValue().GetValue())


def change(turret, wanted, go_ahead, allow_large):
    """Make the stand's values equal *wanted*, a list of ``(position, name, steps)``."""
    now = read_all(turret)

    changes = []
    for position, name, steps in wanted:
        if position not in now:
            sys.exit(f"There is no objective in turret position {position}.")
        if steps != now[position][name]:
            changes.append((position, name, now[position][name], steps))

    if not changes:
        print("The stand already holds these values. Nothing to do.")
        return

    for position, name, old, new in changes:
        shift_um = (new - old) * NM_PER_STEP[name] / 1000
        print(f"position {position} {name}: {old} -> {new} steps ({shift_um:+.3f} um)")
        if abs(new - old) > LARGEST_CHANGE_STEPS and not allow_large:
            sys.exit(
                "That is a change of more than about 50 um, which looks like a "
                "typing mistake. Add --allow-large-change if you mean it."
            )

    if not go_ahead:
        print("\nNothing was written. Add --yes to write these values into the stand.")
        return

    print(f"\nThe values as they were are saved in {save_backup(now)}")
    for position, name, _old, new in changes:
        answered = write_one(turret, position, name, new)
        outcome = "written" if answered == new else f"NOT taken, the stand says {answered}"
        print(f"position {position} {name}: {outcome}")

    print(
        "\nThe stand uses the new values from the next objective change on. LAS X "
        "shows the old ones until it is restarted, and the ZMART objective "
        "calibration has to be measured again."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("show", help="read every turret position's values")

    one = commands.add_parser("set", help="change one value of one turret position")
    one.add_argument("position", type=int, help="turret position, counted from 1")
    one.add_argument("name", choices=sorted(VALUES))
    one.add_argument("steps", type=int, help="the new value, in the stand's steps")

    back = commands.add_parser("restore", help="put back the values of a backup file")
    back.add_argument("file", type=Path)

    for command in (one, back):
        command.add_argument("--yes", action="store_true", help="really write")
        command.add_argument("--allow-large-change", action="store_true")

    asked = parser.parse_args()
    turret = objective_turret()

    if asked.command == "show":
        show(read_all(turret))

    elif asked.command == "set":
        wanted = [(asked.position, asked.name, asked.steps)]
        change(turret, wanted, asked.yes, asked.allow_large_change)

    elif asked.command == "restore":
        saved = json.loads(asked.file.read_text(encoding="utf-8"))
        wanted = [
            (int(position), name, row[name]) for position, row in saved.items() for name in VALUES
        ]
        change(turret, wanted, asked.yes, asked.allow_large_change)

    stop_if_a_stand_driver_was_loaded()


if __name__ == "__main__":
    main()
