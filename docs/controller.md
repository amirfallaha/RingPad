# 1. The controller

**English** · [العربية](ar/controller.md) · [Back to the start](../README.md)

This takes about ten minutes. First you make a backup, then your own copy of the RingPad program, and then
you install it.

## Before you begin

- Windows 10 or 11 and a USB cable
- [Python 3](https://www.python.org/), then once: `pip install hidapi`
- This project: *Code*, then *Download ZIP*, and unpack it
- Close the 8BitDo app

All commands are for PowerShell, in the folder of the project. Start with:

```powershell
mkdir backups, build
```

## Make a backup

Turn the controller on and connect it with the cable. This only reads:

```powershell
python tools/u2w_read_flash.py --start 0 --length 0x80000 --verify -o backups/controller-full.bin
```

Keep a second copy of this file somewhere safe. It holds the pairing data of your controller, so **never
publish it**.

## Make the program

This works only on files:

```powershell
python tools/make_image.py patches/ringpad-controller-v12.patch.json backups/controller-full.bin build/ringpad-controller-v12.bin --save-stock backups/controller-stock.bin
```

If your original is another version, it stops here and makes nothing.

## Install

1. **Rescue mode:** turn the controller off, hold **LB + RB**, and plug in the cable while holding them.
2. **Look first.** This only reads and tells you what it would do:

   ```powershell
   python tools/flash.py --image build/ringpad-controller-v12.bin --base backups/controller-stock.bin
   ```

3. **Install.** Leave the cable in until it is finished (about half a minute):

   ```powershell
   python tools/flash.py --image build/ringpad-controller-v12.bin --base backups/controller-stock.bin --execute
   ```

Always give `--image` and `--base` as above. Without them `flash.py` looks for a different modification,
which is not part of RingPad.

Now hold **Square + Star**: the rings show the charge. Everything else is in [How to use it](usage.md).

## If it was interrupted

Go into rescue mode again and repeat the last command. The tools never write the part of the memory that
holds the rescue mode.

## Back to the original

In rescue mode:

```powershell
python tools/flash.py --restore backups/controller-stock.bin --execute
```

Next: [2. The dongle](dongle.md)
