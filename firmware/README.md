# The firmware source

You do not need this folder to install RingPad: the files in [`patches`](../patches) are enough. It is here
for reading, changing and testing. How to build and test: [Building and testing](../docs/building.md).

| Folder | |
| --- | --- |
| [`controller`](controller) | Our part of the controller's program. `build.py` puts it into the original |
| [`dongle`](dongle) | Our part of the dongle's program |
| [`toolchain`](toolchain) | A small assembler (`tcasm.py`) and a disassembler (`tc32.py`) for the Telink TC32 chip |
| [`simulator`](simulator) | Both chips of the controller, the dongle, the radio between them and the PC |
| [`tests`](tests) | The tests, started by `run_all.py` |
| [`history`](history) | The versions before this one, as patch files. The tests compare with them |

The sources hold only our own code and the places where it is hooked in, nothing of the original program.

## The parts of the controller's program

| File | |
| --- | --- |
| `lights.s` | The percentage on the rings, the red warning, the settings of the light patterns |
| `buttons.s` | Combinations, settings pages, reminder |
| `battery.s` | Percentage, charger, recording |
| `pc_keys.s` | PC keys and macros, by cable and through the dongle |
| `mouse.s` | Mouse mode |
| `speed_ring.s` | The blue ring for the speed of the mouse |
| `symbols.py`, `tables.py` | The names and numbers that these files use |

The controller has two chips. RingPad changes only the program of the main chip (TC32). The second one
(CH32X035, RISC-V) draws the lights and stays as it is.
