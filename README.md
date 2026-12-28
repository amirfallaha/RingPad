# RingPad

Battery level on the light rings, PC keys, macros and a mouse mode for the **8BitDo Ultimate 2 Wireless**.

**English** · [العربية](README.ar.md)

![The charge on the two rings at 18, 45, 73 and 100 percent](docs/images/rings.svg)

| | |
| --- | --- |
| **Charge on the rings** | Hold Square + Star and both rings show it: red, yellow or green |
| **PC keys and macros** | Any button can press keyboard keys, mouse buttons or media keys, or play a macro that you record |
| **Mouse mode** | The left stick moves the cursor, the right stick scrolls, the buttons click |
| **Reminder** | Three vibrations and a green light when the charge you chose is reached |
| **Number in the tray** | A small Windows program shows the charge beside the clock |

> [!WARNING]
> - Only for the **8BitDo Ultimate 2 Wireless** (USB id `2DC8:310B`) with **firmware v1.10**, and its 2.4G dongle with v1.06. Not for the 2C, the Bluetooth model or any other controller.
> - Changing firmware is **at your own risk** and may end your warranty. It was tried on **one** controller and **one** dongle.
> - Afterwards do **not** accept a firmware update in the 8BitDo app: it replaces RingPad.
> - Some online games forbid macros and may ban you for using them.
> - RingPad is not made or supported by 8BitDo.

## Start here

| What you want | What you need | Guide |
| --- | --- | --- |
| Charge on the rings, settings, mouse mode by cable | RingPad on the controller | [1. The controller](docs/controller.md) |
| Mouse mode and PC keys without the cable | also RingPad on the dongle | [2. The dongle](docs/dongle.md) |
| Choosing keys and recording macros | also the add-on for the 8BitDo app | [3. The add-on](docs/addon.md) |
| Only the number beside the clock | the tray program, nothing else | [4. The tray program](docs/tray.md) |

All buttons and settings are explained in [How to use it](docs/usage.md).

## Download

Two programs are ready for Windows on the [Releases page](../../releases/latest):

| File | What it is |
| --- | --- |
| `RingPad-Tray.zip` | The charge as a number beside the clock |
| `RingPad-Addon.zip` | PC keys and macros inside the 8BitDo app. Needs RingPad on the controller |

The program for the controller itself is not there as a finished file, because most of it belongs to 8BitDo.
The files in [`patches`](patches) hold only the changed bytes, and the guide shows how to make the finished
program out of the original in your own controller.

## What is in the folders

| Folder | |
| --- | --- |
| [`apps`](apps) | The two Windows programs: tray and add-on |
| [`docs`](docs) | The guide, in English and Arabic |
| [`firmware`](firmware) | The source for the controller and the dongle, with a simulator and the tests |
| [`patches`](patches) | The changed bytes for the controller and the dongle |
| [`tools`](tools) | Backup, making the program, installing, going back |

Building everything yourself: [Building and testing](docs/building.md). What changed: [CHANGELOG](CHANGELOG.md).

## Licence

[MIT](LICENSE). Three tools come from another project, see [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md).
"8BitDo" and "Ultimate" are names of 8BitDo. The code was written with the help of Claude.
