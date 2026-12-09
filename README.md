# Open All Creators

A small Windows app that opens your creators as tabs in
[Infloww](https://infloww.com)'s **Messages Pro** window, with no clicking on
your part. It can also close the creators you pick, and clear out the fan chat
tabs that pile up on every creator.

It drives the real Infloww desktop app through Windows UI Automation, the same
interface screen readers use. It uses no OCR, no screenshots and no API keys,
and nothing is sent anywhere.

## Download

Get **`OpenAllCreators.exe`** from the
[latest release](../../releases/latest). There's no installer: put it in its own
folder and double-click it.

Windows SmartScreen may warn about an unrecognised app the first time. Click
**More info → Run anyway**.

The first time you open it, it loads your creators from Infloww by itself. If
Infloww is closed, it starts it, opens Messages Pro, and reads your Creator
list. Leave the mouse alone until the list appears.

## The three options

**1 · OPEN ALL EXCEPT**: click the creators you want to skip (they turn red),
then press **OPEN ALL**. Everyone else gets opened. If you click nobody, it
opens everyone. Creators that are already open are left as they are. This
option never closes anything.

**2 · CLOSE THESE**: click the creators whose tabs you want closed, then press
**CLOSE**. This option never opens anything.

**3 · CLEAR CHATS**: closes the fan chat tabs (the row under the creator tabs)
on every open creator, leaving just **Home**. Infloww is built on Chromium, so
every open chat tab costs memory, and clearing them makes it less laggy. Click
the creators whose chats you want to keep (they turn blue), then press **CLEAR
ALL CHATS**. If you click nobody, it clears everyone. It never closes a creator
tab.

Each option remembers its own selection.

## Your creator list

- **Add a creator:** type the name in the box and press **+ Add** (or Enter).
- **Remove one:** right-click the name.
- **Refresh from Infloww:** re-reads the list from Infloww and keeps any names
  you added yourself.

Everything is saved next to the exe, so it's remembered next time:

| File | What it holds |
| --- | --- |
| `creators.json` | your creator list |
| `excluded_creators.txt` | who to skip in OPEN ALL EXCEPT |
| `close_creators.txt` | who to close in CLOSE THESE |
| `keep_chats.txt` | whose chats to keep in CLEAR CHATS |

## While it runs

It uses your real mouse and keyboard, so leave the PC alone until it's done. A
pop-up tells you when it has finished, and **STOP** stops after the current
creator. Opening takes about 1.5 seconds per creator.

It also copes with these things on its own:
- **Infloww closed:** it starts Infloww, then clicks **Messages Pro** in Infloww
  Home.
- **The idle screen:** it presses "Return to Messages Pro" if Messages has gone
  idle.
- **A full tab bar:** once the bar is full, Infloww moves older tabs into a
  "N ⌄" menu. The tool still finds and closes those tabs.
- **Notification pop-ups:** it clicks the top edge of the "+" and "×" icons,
  because the pop-ups and unread badges cover the rest of them.

## How it works

To open a creator: press **+** → the "Creator list" tab opens → paste the
name into **Search by Creator name** → click the card. To close one, it
searches the same way (clicking an already-open creator's card brings their tab
to the front) and presses the **×** on the tab. To clear chats, it switches to each open creator
and presses the **×** on the leftmost chat tab until only Home is left. Chats in
the overflow menu slide into the row as room frees up. That takes about 0.6
seconds per chat tab.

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
.venv\Scripts\python open_all_creators.py --clear-chats  close every chat tab on every creator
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
