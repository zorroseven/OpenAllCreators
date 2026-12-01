# Open All Creators

A small Windows app that opens every creator as a tab in
[Infloww](https://infloww.com)'s **Messages** window, with no clicking on your
part. You can mark creators to skip, and it closes the tabs of skipped
creators that are already open.

It drives the real Infloww desktop app through Windows UI Automation, the same
interface screen readers use. It uses no OCR, no screenshots and no API keys,
and nothing is sent anywhere.

## Download

Get **`OPEN ALL CREATORS.exe`** from the
[latest release](../../releases/latest). There's no installer: put it in its own
folder and double-click it.

Windows SmartScreen may warn about an unrecognised app the first time. Click
**More info → Run anyway**.

## Using it

1. Open Infloww and its **Messages** window.
2. Open the app and press **Refresh from Infloww**. It reads your creator list
   (it opens Infloww's Creator list, reads every name, then closes it again).
3. Search for creators and **click them to mark SKIP** (red). Click again to
   unmark. **Skip all shown** and **Unskip all shown** apply to whatever the
   search is showing.
4. Press **START**. Every creator not marked SKIP gets opened (about 1.5
   seconds each). If a SKIP creator is already open, its tab gets closed.
5. **REMOVE SKIPPED** only closes the tabs of SKIP creators and opens nobody.

While it runs, it uses your real mouse and keyboard, so leave the PC alone
until it's done. A pop-up tells you when it has finished. **STOP** stops after
the current creator.

It also copes with these things on its own:
- **The idle screen:** it presses "Return to Messages Pro" if Messages has
  gone idle.
- **A full tab bar:** once the bar is full, Infloww moves older tabs into a
  "N ⌄" menu. The tool still finds them and counts them.
- **Notification pop-ups:** it clicks the top edge of the "+" and "×" icons,
  because the pop-ups and unread badges cover the rest of them.

Your settings are saved next to the exe:

| File | What it holds |
| --- | --- |
| `creators.json` | the creator list from the last refresh |
| `excluded_creators.txt` | your SKIP list, one name per line |

## How it works

For each creator: press **+** → the "Creator list" tab opens → paste the
name into **Search by Creator name** → click the card → the tab turns into
that creator's tab. To close a tab, it searches the same way (clicking an
already-open creator's card brings their tab to the front) and presses the
**×** on the tab.

## Running from source

```
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python open_all_creators_gui.py
```

There is also a command-line version:

```
.venv\Scripts\python open_all_creators.py --dry-run      list who would be opened
.venv\Scripts\python open_all_creators.py                open everyone not skipped
.venv\Scripts\python open_all_creators.py --only "NAME"  just this creator
```

To build the exe:

```
.venv\Scripts\pip install pyinstaller
.venv\Scripts\python -m PyInstaller --noconfirm --onefile --windowed --name "OPEN ALL CREATORS" open_all_creators_gui.py
```

## Disclaimer

This is unofficial and not affiliated with Infloww. It automates the interface
of an app you are already signed into, on your own computer. Check that this is
acceptable under any agreements that apply to you.
