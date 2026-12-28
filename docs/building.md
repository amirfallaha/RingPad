# Building and testing

[Back to the start](../README.md)

You do not need any of this to use RingPad.

## The Windows programs

Both are built with the C# compiler that is part of Windows. The results go to the folder `bin` beside each
script.

The tray program:

```powershell
powershell -ExecutionPolicy Bypass -File apps/tray/build.ps1
```

The add-on is compiled against your own copy of the 8BitDo app, which is only read (needs Python):

```powershell
powershell -ExecutionPolicy Bypass -File apps/addon/build.ps1 -App "C:\full\path\8BitDo Ultimate Software V2.exe"
```

## The programs for the controller and the dongle

You need the original programs of your own devices. They are made by the steps in
[the controller](controller.md) and [the dongle](dongle.md):

```
backups/controller-stock.bin
backups/dongle-stock.bin
```

```powershell
python firmware/build_all.py
```

It builds both programs into `build` and compares them with the published ones, which must be the same byte
for byte. No device is opened.

## The tests

The tests run the real programs of the controller and the dongle in a simulator of their chips. No device is
opened. They also need the complete backups of both devices, and the older versions to compare with:

```powershell
python tools/flash_dongle.py --save-full backups/dongle-full.bin
```
```powershell
python firmware/build_all.py --history
```
```powershell
python firmware/tests/run_all.py
```

This takes about a quarter of an hour on a fast PC. A single part: `run_all.py --only speed_ring`.

| Test | What it checks |
| --- | --- |
| `lights`, `battery`, `settings` | The rings, the percentage, the settings and the reminder |
| `pc_keys_cable`, `pc_keys_wireless` | Keys and macros, also with lost radio packets |
| `mouse_cable`, `mouse_wireless`, `speed_ring` | Mouse mode and its speed |
| `interrupted_install`, `dongle_install` | An installation that stops at any moment |

## Changing something

1. Change the source in `firmware/controller` or `firmware/dongle`, then build and test.
2. Every new controller program needs its own `FILLER_VERSION` in `firmware/controller/build.py`.
3. `python tools/make_patch.py --help` shows how to make the patch file out of the finished program.
4. Never publish the files in `backups` and `build`: they hold the pairing data of your devices and the
   program of 8BitDo.
