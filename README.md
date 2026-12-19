# JustDashboards

*Formerly GoUp Converter. From 0.3.8 the app is called JustDashboards on your computer too; updating replaces the old* GoUp Converter *app.*

Puts your **JustGoUp** bouldering sessions into Garmin Connect **with one route per boulder**:
the Routes tab, route count, hardest grade and climbing time, like Garmin's own climbing activity.

From 0.4.0 it does the same for **JustGoHigher** rope-climbing sessions: one route per climb, graded
in French, UIAA or YDS, with each climb's height, falls and takes and a height chart. Each app gets its own
dashboard tab (Bouldering, Rope climbing). Both apps' sessions are imported in one go.

Connect IQ apps can't write Garmin's climbing routes. So with **Save to › MyStuff** the watch keeps the
session for this app, which builds the complete activity on your computer and copies it back to the
watch. The watch uploads it to Garmin Connect at its next sync.

## Download

Version 0.4.1 (all versions: [releases](https://github.com/G-JustGoUp/JustDashboards/releases)):

| Computer | Download |
|---|---|
| Mac with Apple silicon (M1 and newer) | [JustDashboards-mac-arm64.zip](https://github.com/G-JustGoUp/JustDashboards/releases/latest/download/JustDashboards-mac-arm64.zip) |
| Mac with Intel | [JustDashboards-mac-intel.zip](https://github.com/G-JustGoUp/JustDashboards/releases/latest/download/JustDashboards-mac-intel.zip) |
| Windows | [JustDashboards-windows.zip](https://github.com/G-JustGoUp/JustDashboards/releases/latest/download/JustDashboards-windows.zip) |

Not sure which Mac you have? Apple menu › **About This Mac**: "Apple M…" is Apple silicon. Installing: see [Install](#install) below.

## Use it

1. On the watch, in JustGoUp (or JustGoHigher): **Settings › Save to › MyStuff** (called *GoUp* in older versions of JustGoUp). (The default, *Garmin Connect*,
   saves sessions as Garmin activities straight away, without routes.)
2. Climb and save your sessions as usual. The watch keeps about 25 sessions for the converter.
3. Connect the watch to your computer by USB (the header says *Watch connected*), open JustDashboards and
   click the import button (**Import from watch**, top right). A panel shows each session as it's built and copied back to the watch.
4. Unplug the watch and sync it with the Garmin Connect app: the sessions appear with their routes.

Imported sessions are removed from the watch. A copy of every activity file stays on your computer
(**Show activities folder**, in the **•••** menu). Nothing is sent anywhere: the app only talks to your watch.

**Edit sessions** (in the **•••** menu) corrects sessions before they're imported: the sessions waiting on the watch on the left,
a session's boulders and tries on the right. Change a boulder's grade, mark tries Sent or Fell, merge
boulders climbed one after the other (e.g. one boulder split in two by mistake), split a boulder in two
(two boulders recorded as one), delete a try that wasn't one (e.g. logged while walking), or make a boulder
a project with **Project ▾** (a new one in its hold colour, or one of the place's projects, so its tries are linked
across sessions in the dashboard's **Projects**). Every change can be undone.
**Save to watch** writes the corrections into the sessions on the watch (a backup of the watch's file is kept
on the computer); saved or not, the next import uses them, so the activity files have them too.

JustDashboards is one window: the **dashboard**, with the import button (**Import from watch**, a box with
an arrow pointing in), the share button (**Help us with Stuff**) and a **•••** menu (**Edit sessions**, **Show activities folder**, **Export to CSV/JSON**, **My dashboards on the web**, **Send an idea**, and **Update** when
there is a new version) at the top. The dashboard shows every imported session, for the last month, 3 or 6 months, year,
or all of it (the slider at the top), and updates by itself after an import. One scrolling page:
- **Overview:** send rate, your level and tries per send, each with its trend, your level as a line, and
  your totals.
- **Trends:** the chosen time range against the same length of time before it (All: your history split
  into two equal halves, with their dates), with an arrow for each: sessions a week, send rate, flash rate,
  tries per send, your typical hardest send, your level, session duration and time on the wall a session.
- **Grades:** your grade pyramid (boulders flashed, sent and not sent per grade), a calendar of your
  climbing days, and how long your tries take at each grade.
- **Time on the wall:** every try's climb time added up: in total, a session, as a share of the session
  and a try, with one bar per session (time on the wall inside the session's duration).
- **Heart rate:** minutes in each heart-rate zone per session (zones from your highest recorded heart
  rate) with your average as a dotted line; each session's card has its average and max, the drop in the
  minute after a try, JustGoUp's aerobic and anaerobic estimates and Body Battery.
- **Records:** personal bests (most sends in a session, hardest send and flash, weeks in a row...) and
  milestones: the day of each new hardest send and flash.
- **Projects:** a project's tries linked across sessions (JustGoUp 1.0.7+): tries, days tried, and the
  day and number of tries it took to send it.
- **Sessions** (last): one stacked bar per session (its tries: flashed, sent after falls, fell); the chart
  scrolls past 10 sessions. Below it, a list of session cards: click one for its details and heart rate,
  and **Edit session** to correct an imported session (kept on this computer, and its activity file
  rebuilt; with the watch connected, the file waiting on the watch is corrected too, before it syncs to
  Garmin Connect).

**Export to CSV/JSON** writes the sessions imported since the last export to a CSV file (one row per attempt: date, place, boulder,
grade, result, climb time, landing impact, heart rate) and a JSON file (sessions with their attempts),
for spreadsheets or your own analysis. Each export has only new sessions, so nothing appears twice. From the terminal: `python -m goupconverter --export`.

## Sync2Stuff (optional, from 0.3.6)

**Sync2Stuff** (the button at the top of the dashboard, next to the watch status) backs up every imported or corrected session to [JustDoStuff.eu](https://justdostuff.eu), where
**Open my dashboards on the web** (also in **••• › My dashboards on the web**) shows your dashboards there, and your backed-up sessions as files. Off until you turn it on. Always included: date, times, every try and the
watch model (never its serial number). Heart rate, Body Battery, stress, location, Atmospheric Info (weather and air
pressure) and skin temperature each have their own switch, off by default; switching one off deletes it online at
once. **Delete my data from JustDoStuff.eu** removes everything.

**Recovery code** (from 0.3.7): the Sync2Stuff screen shows a 40-character code (10 groups of 4) that brings your backup to a new
computer or a fresh install: type it under **Recovery code** and click **Restore my backup**, and your backed-up sessions come back. It then
changes, so an old copy stops working. Sessions backed up before 0.3.7 come back once the old computer, on 0.3.7, has synced again. Details: [privacy policy](https://justdostuff.eu/privacy.html).

## Ideas and contact

Ideas and wishes: **••• › Send an idea**, or [ideas@justdostuff.eu](mailto:ideas@justdostuff.eu).
Your data, privacy or anything else: [admin@justdostuff.eu](mailto:admin@justdostuff.eu).

## Help us with Stuff (optional)

**Help us with Stuff** shares anonymised session data to improve JustGoUp's landing detection (false stops, missed landings). It only sends
when you click it, look at the data and press **Send**. The window lists every field with the reason for it,
and shows exactly what would be sent. Sent: the share format, the activity type (bouldering), JustGoUp version, watch family (e.g. fēnix 7),
and per session the recorded minutes, each attempt's timing, how it ended, landing impact, result, boulder
number and motion summary, and the event log (auto-stops, false stops, caught impacts, your Sent/Fell choices,
"grade changed", pauses). **What we DO NOT collect:** dates, times and time zone; gym, place and position; the watch's serial
number or any ID; heart rate and all other health data; max G; grades and colour names. The receiver stores the
shared data and the day it arrived, not your internet address; only the developer can read it. Each session is
shared at most once.

## Install

On a Mac, the Terminal line below is the quickest; otherwise download the zip for your computer (links above).

- **Mac, easiest**: open **Terminal** (Applications › Utilities), paste this line and press Return:

  ```
  curl -fsSL https://raw.githubusercontent.com/G-JustGoUp/JustDashboards/main/install-mac.sh | sh
  ```

  It downloads the newest version for your Mac into Applications and opens it, without macOS's
  "could not verify" message (that message is for apps downloaded in a browser). Run it again to update.
  What it does: [install-mac.sh](install-mac.sh).
- **Mac, from the zip**: unzip and move *JustDashboards* to Applications. The first time, macOS says it
  could not verify the app (it isn't from the App Store): click **Done**, open **System Settings ›
  Privacy & Security**, click **Open Anyway** and confirm.
- **Mac, both ways**: when you connect the watch, click **Allow** if macOS asks about the accessory.
  Close OpenMTP and Garmin Express while importing: only one program can use the watch at a time.
- **Windows**: unzip and run *JustDashboards.exe*. Windows SmartScreen may warn about an unknown app:
  click **More info › Run anyway**.

### Updates

From version 0.2.4 the app updates itself: when a newer version is out, an **Update to …** button
appears at the bottom of the window. It downloads the new version from this page's releases, checks
it against GitHub's checksum, replaces the app and restarts it, without macOS or Windows warnings. From 0.2.11 the button always
installs: in /Applications on a standard Mac account macOS asks for an administrator password, and a
copy in a folder that can't be changed installs to your own Applications (Mac) or
`%LOCALAPPDATA%\Programs\JustDashboards` (Windows).
To check, the app asks GitHub for the newest release at each start; nothing about you or your
sessions is sent.

## Watches

fēnix 6 Pro / 6S Pro / 6X Pro, fēnix 7 and fēnix 8 families, Forerunner 645 Music. Needs JustGoUp 1.0 or newer.

## From source

```bash
pip install -r requirements.txt
python -m goupconverter          # the window
python -m goupconverter --cli    # in the terminal; --dry-run builds the files without changing the watch
python tests/test_converter.py
pip install pytest playwright && python -m playwright install chromium
python -m pytest tests/test_triggers.py tests/test_page.py   # what starts each feature, by a click and on its own
```

`tests/test_triggers.py` and `tests/test_page.py` follow the test plan's IDs (A = automatic, M = manual). The watch
and JustDoStuff.eu are simulated. To run the Sync2Stuff tests against the real PHP code, serve a copy of `web/public`
with its database (see `web/README.md`) and set `JDS_TEST_SITE`, e.g. `JDS_TEST_SITE=http://127.0.0.1:8088`.
