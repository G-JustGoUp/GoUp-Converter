# GoUp Converter

Puts your **JustGoUp** bouldering sessions into Garmin Connect **with one route per boulder**:
the Routes tab, route count, hardest grade and climbing time, like Garmin's own climbing activity.

Connect IQ apps can't write Garmin's climbing routes. So in GoUp Converter mode the watch keeps the
session for this app, which builds the complete activity on your computer and copies it back to the
watch. The watch uploads it to Garmin Connect at its next sync.

## Use it

1. On the watch, in JustGoUp: **Settings › Save to › GoUp Converter**. (The default, *Garmin Connect*,
   saves sessions as Garmin activities straight away, without routes.)
2. Climb and save your sessions as usual. The watch keeps about 25 sessions for the converter.
3. Connect the watch to your computer by USB, open GoUp Converter and click **Import from watch**.
4. Unplug the watch and sync it with the Garmin Connect app: the sessions appear with their routes.

Imported sessions are removed from the watch. A copy of every activity file stays on your computer
(**Show activities**). Nothing is sent anywhere: the app only talks to your watch.

## Install

Download the zip for your computer from the latest **Release** on this page.

- **Mac**: unzip and move *GoUp Converter* to Applications. The app isn't from the App Store, so the first
  time macOS says it can't check it: open **System Settings › Privacy & Security** and click
  **Open Anyway**. When you connect the watch, click **Allow** if macOS asks about the accessory.
  Close OpenMTP and Garmin Express while importing: only one program can use the watch at a time.
  *Apple silicon* is for M1 and newer Macs, *Intel* for older ones.
- **Windows**: unzip and run *GoUp Converter.exe*. Windows SmartScreen may warn about an unknown app:
  click **More info › Run anyway**. Windows may ask you to confirm when the app replaces a file on the watch.

## Watches

The watches JustGoUp supports (fēnix 7 and 8 families, Forerunner 645). Needs JustGoUp 1.0.5 or newer.

## From source

```bash
pip install -r requirements.txt
python -m goupconverter          # the window
python -m goupconverter --cli    # in the terminal; --dry-run builds the files without changing the watch
python tests/test_converter.py
```
