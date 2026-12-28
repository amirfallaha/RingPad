# 3. The add-on for the 8BitDo app

**English** · [العربية](ar/addon.md) · [Back to the start](../README.md)

With it you choose PC keys and record macros inside the 8BitDo app. It needs RingPad on the controller,
see [step 1](controller.md). With the original firmware the choices do nothing.

It is made for the app *8BitDo Ultimate Software V2*, version 1.16. Another version may not work. No file of
the app is changed.

## Set it up

1. Unpack `RingPad-Addon.zip` from the [Releases page](../../../releases/latest) into a folder that you keep.
   Your keys and macros are saved there, in `data`.
2. Close the 8BitDo app, then open `RingPad.exe`. Windows may warn about an unknown publisher, because the
   program is not signed.
3. The first time it asks where your 8BitDo app is.

From then on open the app with `RingPad.exe`. Opened the usual way, it is the app as before, without the
add-on. To remove the add-on, delete its folder.

## Choose a key

Choose a button on the **Mapping** page, then *Keyboard* or *Mouse*. Each profile has its own keys.

![Choosing a key](images/keyboard.png)

## Record a macro

Macros are on the **Macros** page. A macro can hold keyboard keys, mouse buttons, the wheel, movements of the
mouse and buttons of the controller, with the delays you recorded, a fixed delay or none.

![The macro page](images/macro-editor.png)

- **Record, Pause, Continue, Stop** are also on F9 to F12. You can choose other keys.
- **Clear all** empties the macro. The same button brings the steps back until you add a new one.
- **Delete all PC macros**, under the list, removes them all after a second click. The macros of the 8BitDo
  app itself stay.
- A macro plays once, as long as the button is held, or until the button is pressed again.

The line at the foot of the page tells you when everything is saved in the controller. After that the keys
work without the app.

Next: [How to use it](usage.md)
