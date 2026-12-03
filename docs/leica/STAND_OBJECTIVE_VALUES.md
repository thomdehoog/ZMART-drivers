# The stand's parfocality and parcentricity values

STELLARIS with a DMi8 stand, 3 December 2026. LAS X 4.9.

## In plain words

When you change from one objective to another, the same spot of the sample
should stay in the middle of the picture and stay in focus. No two objectives
are built exactly alike, so the microscope shifts the stage a little
(*parcentricity*) and the focus a little (*parfocality*) at every change. It
keeps one set of these numbers for each position of the objective turret.

This matters for ZMART because the driver's own objective calibration is
measured on top of what the microscope already does. If the microscope's
numbers change, for example because someone runs Leica's
Parfocality/Parcentricity wizard, that calibration no longer fits and has to
be measured again.

## What the microscope does at an objective change

The stand moves z-wide and the stage by the difference between the two
objectives' numbers. Measured on the STELLARIS, with the stage and both z
drives read before and after each change:

| 10x (slot 1) to 20x (slot 2) | measured | from the stand's numbers |
|---|---|---|
| X | -7.021 um | -7.026 um |
| Y | +21.074 um | +21.079 um |
| Z (z-wide) | -6.114 um | -6.114 um |

Going back gives the same moves with the opposite sign. From the 40x (slot 0)
to the 10x, z-wide moved +7.43 um.

The z-galvo does not move at an objective change. This was the same with the
z-galvo at 0 and at +10 um, and with a hardware configuration that has no
z-galvo at all.

## The numbers on 3 December 2026

Turret positions count from 1, so a position is the driver's slot plus one.

| Position | Objective | Parfocality | Parcentricity X | Parcentricity Y |
|---|---|---|---|---|
| 1 | 40x/1.10 water | 1791.299 um | 53635.156 um | 39030.805 um |
| 2 | 10x/0.40 dry | 1798.730 um | 53656.127 um | 38998.291 um |
| 3 | 20x/0.75 dry | 1792.616 um | 53649.101 um | 39019.370 um |
| 4 | 20x/0.75 IMM | 1792.616 um | 53649.101 um | 39019.370 um |
| 5 | 63x/1.40 oil | 1792.616 um | 53649.101 um | 39019.370 um |

Positions 4 and 5 carry the numbers of the 20x dry, so they were probably
never set for those two objectives.

## Three places where the numbers can be read

1. **LAS X's state tree**, the place the driver's direct reader already reads
   the z drives from. Each objective has an entry
   `Microscope/ObjectiveList/ObjectiveInfo` with `Parfocality`,
   `ParcentricityX` and `ParcentricityY`, in metres. LAS X fills these in when
   it starts, so they are a copy, and the state tree does not let them be
   changed.
2. **The stand's log**,
   `C:\ProgramData\Leica Microsystems\LAS X\lms-DMI8-USB-shared.log`. LAS X
   writes every question to the stand and every answer into it. When LAS X
   starts it asks for each turret position's values: `76033 <position> 6` is
   the parfocality in focus steps of 3.8045 nm, and `76033 <position> 20` and
   `21` are the parcentricity X and Y in nanometres.
3. **Leica's hardware model library**, from a program of your own, while LAS X
   runs. LAS X's configuration file `lasx-ahmconfig.xml` says how: LAS X
   offers the stand to other programs on the same computer, and such a program
   asks for the unit called `inplace`. The library then lists its units, their
   interfaces and their properties. The script in the next section does this.

## Reading them yourself

`read_stand_objective_values.py`, beside this note, reads the numbers in the
third way and compares them with the stand's log. It only reads. It needs LAS X
running and the `pythonnet` package:

```
python read_stand_objective_values.py
```

It prints the values from the log, the name of the objective turret, and where
the library keeps each value:

```
parfocality:     property 4096 / [turret position] / property 4098 / property 4113
parcentricity X: property 4096 / [turret position] / property 4098 / property 4121
parcentricity Y: property 4096 / [turret position] / property 4098 / property 4122
```

Parfocality is the same number in the library and in the log. Parcentricity is
in stage steps in the library, 4.8828 nm each.

The script joins the connection LAS X already has to the stand. It never opens
the stand itself, and it stops if it notices that it did.

## Changing them

Changing these numbers is what Leica's Parfocality/Parcentricity wizard is
for (the gear button beside the objective selector in LAS X). The script here
does not change anything. Remember that after any change the ZMART objective
calibration has to be measured again.
