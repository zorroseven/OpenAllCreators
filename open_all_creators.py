"""
OPEN ALL CREATORS - opens every creator as a tab in Infloww's
Infloww Messages window, with no human input.

How Infloww behaves (observed 2026-12-01):
  * The tab strip at the top holds one tab per open creator, then a "+".
    The "+" moves right as tabs are added.
  * "+" opens a "Creator list" tab: a grid of creator cards with a
    "Search by Creator name" box. Cards that are already open carry an
    "Opened" label.
  * Clicking a card turns that "Creator list" tab into the creator's tab,
    so the loop is: "+", pick a creator, "+", pick the next creator, and so on.
  * Only about 36 cards are on screen; the rest are in the accessibility
    tree with a 0x0 rectangle. Typing the name into the search box brings
    the card on screen, so the tool never has to scroll.

Like the Upsell tool, this reads Infloww's own UI through Windows UI
Automation. It uses no OCR and no fixed screen coordinates, so it does not
matter how many tabs are already open.

Usage:
  python open_all_creators.py                  open everyone not excluded
  python open_all_creators.py --dry-run        only list who would be opened
  python open_all_creators.py --only "CREATOR ONE" --only CREATOR2
  python open_all_creators.py --max 5          stop after 5 creators
Creators to skip go in excluded_creators.txt, one name per line.
"""
import os
import re
import sys
import time
import ctypes
import argparse

import uiautomation as auto

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

APP_DIR = os.path.dirname(sys.executable if getattr(sys, "frozen", False)
                          else os.path.abspath(__file__))
EXCLUDE_FILE = os.path.join(APP_DIR, "excluded_creators.txt")

WINDOW_PREFIX = "Infloww Messages"
TAB_BAR_MAX_Y = 65          # everything in the tab strip sits above this
SEARCH_BOX_NAME = "Search by Creator name"
CREATOR_LIST_TITLE = "Creator list"
IDLE_BUTTON = "Return to Messages Pro"


# --- generic UIA helpers ------------------------------------------------

def dfs(control, depth=0, max_depth=40):
    yield control, depth
    if depth >= max_depth:
        return
    try:
        children = control.GetChildren()
    except Exception:
        children = []
    for c in children:
        yield from dfs(c, depth + 1, max_depth)


def visible(control):
    try:
        r = control.BoundingRectangle
        return r.width() > 0 and r.height() > 0
    except Exception:
        return False


def texts(control, max_depth=8):
    return [n.Name for n, _ in dfs(control, max_depth=max_depth)
            if n.ControlTypeName == "TextControl" and n.Name]


def _enum_windows():
    user32 = ctypes.windll.user32
    found = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _):
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        found.append((hwnd, buf.value, cls.value))
        return True

    user32.EnumWindows(proc(cb), 0)
    return found


from uiautomation import uiautomation as _uia

_TREE_SCOPE_DESCENDANTS = 4


def _name_condition(name, ctype):
    ia = _uia._AutomationClient.instance().IUIAutomation
    cond = ia.CreatePropertyCondition(_uia.PropertyId.NameProperty, name)
    if ctype:
        cond = ia.CreateAndCondition(cond, ia.CreatePropertyCondition(
            _uia.PropertyId.ControlTypeProperty, getattr(_uia.ControlType, ctype)))
    return cond


def find_named(root, name, ctype=None):
    """First descendant with exactly this name (and control type). Done by
    Windows in one call - far faster than walking the tree from Python."""
    try:
        el = root.Element.FindFirst(_TREE_SCOPE_DESCENDANTS, _name_condition(name, ctype))
        return _uia.Control.CreateControlFromElement(el) if el else None
    except Exception:
        return None


def find_all_named(root, name, ctype=None):
    try:
        arr = root.Element.FindAll(_TREE_SCOPE_DESCENDANTS, _name_condition(name, ctype))
        return [_uia.Control.CreateControlFromElement(arr.GetElement(i))
                for i in range(arr.Length)]
    except Exception:
        return []


def wake_accessibility(hwnd):
    """Electron drops its accessibility tree when nobody asks for it; this
    is the request a screen reader sends, and it brings the tree back."""
    try:
        res = ctypes.c_void_p()
        ctypes.windll.user32.SendMessageTimeoutW(
            ctypes.c_void_p(hwnd), 0x003D, 0, 0xFFFFFFFC, 0x0002, 2000,
            ctypes.byref(res))
    except Exception:
        pass


# --- starting Infloww and opening Messages -----------------------------

HOME_TITLE = "Infloww Home"
MESSAGES_PRO_ITEM = "Messages Pro"     # left-sidebar item in Infloww Home


def _infloww_windows():
    return [(h, t) for h, t, c in _enum_windows()
            if c == "Chrome_WidgetWin_1" and t.startswith("Infloww")
            and "Visual Studio Code" not in t and " - Google Chrome" not in t]


def _messages_windows():
    return [(h, t) for h, t in _infloww_windows() if t.startswith(WINDOW_PREFIX)]


def _find_infloww_exe():
    """Infloww.exe (or its Start Menu shortcut) on this PC, or None."""
    import glob
    env = {k: os.environ.get(k, "") for k in ("ProgramFiles", "ProgramFiles(x86)",
                                              "LOCALAPPDATA", "APPDATA", "ProgramData")}
    patterns = [(env["LOCALAPPDATA"], ("Programs", "*nfloww*", "Infloww.exe")),
                (env["LOCALAPPDATA"], ("*nfloww*", "Infloww.exe")),
                (env["ProgramFiles"], ("*nfloww*", "Infloww.exe")),
                (env["ProgramFiles(x86)"], ("*nfloww*", "Infloww.exe"))]
    for base, parts in patterns:
        if not base:
            continue
        hits = [h for h in glob.glob(os.path.join(base, *parts)) if os.path.isfile(h)]
        if hits:
            return sorted(hits)[0]
    try:
        import winreg
        for root, key in ((winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                          (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                          (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall")):
            try:
                base = winreg.OpenKey(root, key)
            except OSError:
                continue
            for i in range(winreg.QueryInfoKey(base)[0]):
                try:
                    sub = winreg.OpenKey(base, winreg.EnumKey(base, i))
                    if "infloww" not in str(winreg.QueryValueEx(sub, "DisplayName")[0]).lower():
                        continue
                    for v in ("InstallLocation", "DisplayIcon"):
                        try:
                            raw = str(winreg.QueryValueEx(sub, v)[0]).strip('"').split(",")[0]
                        except OSError:
                            continue
                        exe = raw if raw.lower().endswith(".exe") else os.path.join(raw, "Infloww.exe")
                        if raw and os.path.isfile(exe):
                            return exe
                except OSError:
                    continue
    except Exception:
        pass
    for base in (env["APPDATA"], env["ProgramData"]):
        if not base:
            continue
        for lnk in sorted(glob.glob(os.path.join(base, "Microsoft", "Windows", "Start Menu",
                                                 "Programs", "**", "Infloww*.lnk"), recursive=True)):
            return lnk
    return None


def open_messages_window(log=print, timeout=120):
    """Make sure an 'Infloww Messages' window exists: start Infloww if it
    is closed, wait for Infloww Home, click 'Messages Pro' in its left
    sidebar, and wait for the Messages window. Returns True when it's up."""
    if _messages_windows():
        return True
    end = time.time() + timeout

    if not _infloww_windows():
        exe = _find_infloww_exe()
        if exe is None:
            raise RuntimeError("Infloww is not open and could not be found on this PC - "
                               "open it yourself, then try again.")
        log("Infloww is closed - starting it...")
        try:
            os.startfile(exe)
        except Exception as e:
            raise RuntimeError(f"Could not start Infloww: {e}")

    log("Waiting for Infloww Home...")
    home = None
    while time.time() < end:
        if _messages_windows():
            return True
        hits = [h for h, t in _infloww_windows() if t == HOME_TITLE]
        if hits:
            home = hits[0]
            break
        time.sleep(1.0)
    if home is None:
        raise RuntimeError("Infloww Home did not appear - open Infloww yourself, then try again.")

    log("Opening Messages Pro...")
    win = auto.ControlFromHandle(home)
    clicked_at = 0.0
    while time.time() < end:
        if _messages_windows():
            break
        if time.time() - clicked_at > 15:       # (re)click every 15s until it opens
            try:
                win.SetActive()
            except Exception:
                pass
            wake_accessibility(home)
            time.sleep(0.5)
            item = None
            for n, d in dfs(win, max_depth=8):
                if n.ControlTypeName == "MenuItemControl" and \
                        (n.Name or "").startswith(MESSAGES_PRO_ITEM) and visible(n):
                    item = n
                    break
            if item is not None:
                r = item.BoundingRectangle
                auto.Click((r.left + r.right) // 2, (r.top + r.bottom) // 2, waitTime=0.3)
                clicked_at = time.time()
        time.sleep(1.0)
    if not _messages_windows():
        raise RuntimeError("The Messages window did not open - open Messages Pro yourself, "
                           "then try again.")

    # The new window takes a moment to load its tab bar.
    h = _messages_windows()[0][0]
    w = auto.ControlFromHandle(h)
    load_end = time.time() + 30
    while time.time() < load_end:
        wake_accessibility(h)
        if any(n.ControlTypeName == "StatusBarControl" for n, d in dfs(w, max_depth=7)):
            break
        time.sleep(1.0)
    time.sleep(2.0)
    log("Messages is open.")
    return True


# --- Infloww Messages window -------------------------------------------

class Messages:
    def __init__(self, log=print):
        open_messages_window(log=log)
        hits = _messages_windows()
        if not hits:
            raise RuntimeError("Could not find the Infloww Messages window. "
                               "Open Messages in Infloww, then run this again.")
        self.hwnd, self.title = hits[0]
        self.win = auto.ControlFromHandle(self.hwnd)

    def activate(self):
        try:
            self.win.SetActive()
        except Exception:
            pass
        wake_accessibility(self.hwnd)
        time.sleep(0.4)
        self.handle_idle()

    def handle_idle(self):
        """'Messages Pro has gone idle due to inactivity.' covers the whole
        page until 'Return to Messages Pro' is pressed. Press it if it's up."""
        n = find_named(self.win, IDLE_BUTTON, "ButtonControl")
        if n is None or not visible(n):
            return False
        r = n.BoundingRectangle
        auto.Click((r.left + r.right) // 2, (r.top + r.bottom) // 2, waitTime=0.5)
        wait_for(lambda: find_named(self.win, IDLE_BUTTON, "ButtonControl") is None,
                 8, refresh=self.refresh)
        time.sleep(1.0)
        self.refresh()
        return True

    def top_text(self, name):
        """A visible text labelled exactly `name` up in the tab bar - i.e.
        an open tab's title. One native lookup instead of reading every tab."""
        for n in find_all_named(self.win, name, "TextControl"):
            if visible(n) and n.BoundingRectangle.bottom <= TAB_BAR_MAX_Y:
                return n
        return None

    def refresh(self):
        wake_accessibility(self.hwnd)

    # The tab strip is one group whose children are: the tabs, the "+"
    # group, the right-hand icons (SFW toggle etc.), then the page body.
    # With few tabs, the tab buttons are direct children of the strip.
    # Once they fill the bar, Infloww wraps them in an extra container (and
    # shrinks them), and the "+" sits right after that container. Both
    # layouts are handled below.
    def tab_strip(self):
        for n, d in dfs(self.win, max_depth=10):
            if n.ControlTypeName != "GroupControl":
                continue
            try:
                if n.BoundingRectangle.height() < 300:
                    continue
                kids = n.GetChildren()
            except Exception:
                continue
            # The strip is the group whose direct children include the tab
            # buttons (or their overflow container) up in the top bar. Don't
            # rely on the page body under it: the idle screen replaces that.
            for k in kids:
                r = k.BoundingRectangle
                if not (0 < r.bottom <= TAB_BAR_MAX_Y):
                    continue
                if k.ControlTypeName == "StatusBarControl":
                    return n
                if k.ControlTypeName == "ButtonControl" and texts(k, 4):
                    return n
                if k.ControlTypeName == "GroupControl" and any(
                        c.ControlTypeName == "ButtonControl" for c in k.GetChildren()):
                    return n
        return None

    def _tab_nodes(self, strip):
        """Top-strip children plus the children of a tab container, in order."""
        out = []
        for k in strip.GetChildren():
            r = k.BoundingRectangle
            if r.bottom > TAB_BAR_MAX_Y:
                continue
            if k.ControlTypeName == "GroupControl" and any(
                    c.ControlTypeName == "ButtonControl" for c in k.GetChildren()):
                out.extend(k.GetChildren())     # the overflow container
            else:
                out.append(k)
        return out

    def open_tabs(self):
        """Names of the creator tabs that are open, left to right. The
        'Creator list' tab is reported as CREATOR_LIST_TITLE."""
        strip = self.tab_strip()
        if strip is None:
            return []
        names = []
        for k in self._tab_nodes(strip):
            t = texts(k, max_depth=4)
            if CREATOR_LIST_TITLE in t:
                names.append(CREATOR_LIST_TITLE)
            elif k.ControlTypeName == "ButtonControl" and t:
                names.append(t[0])
        return names

    def visible_tab(self, name):
        strip = self.tab_strip()
        if strip is None:
            return None
        for k in self._tab_nodes(strip):
            if k.ControlTypeName == "ButtonControl" and visible(k) and texts(k, 4)[:1] == [name]:
                return k
        return None

    def close_visible_tab(self, name):
        """Press the x on a creator's tab (the small group at its right end),
        at its top edge so notifications can't swallow the click."""
        tab = self.visible_tab(name)
        if tab is None:
            return False
        xs = [c for c in tab.GetChildren() if c.ControlTypeName == "GroupControl"
              and visible(c) and c.BoundingRectangle.width() <= 25
              and any(g.ControlTypeName == "ImageControl" for g in c.GetChildren())]
        if not xs:
            return False
        r = xs[-1].BoundingRectangle
        x, y = (r.left + r.right) // 2, r.top + 3
        auto.MoveTo(x, y, moveSpeed=2)
        time.sleep(0.3)
        auto.Click(x, y, waitTime=0.3)
        return bool(wait_for(lambda: self.visible_tab(name) is None, 4, refresh=self.refresh))

    def overflow_panel(self):
        for n, d in dfs(self.win, max_depth=8):
            if n.ControlTypeName == "ToolTipControl" and "Open Creators" in (n.Name or ""):
                return n
        return None

    def bring_forward(self, name):
        """A tab hidden in the 'N v' overflow menu: open the menu and click
        the creator's name (left side - the toasts cover the right side,
        where the menu's own x buttons are). That moves the tab to the
        front of the bar."""
        strip = self.tab_strip()
        if strip is None:
            return False
        btn = None
        for k in strip.GetChildren():
            t = texts(k, 3)
            if k.ControlTypeName == "GroupControl" and t and re.fullmatch(r"\d+", t[0]) \
                    and 0 < k.BoundingRectangle.bottom <= TAB_BAR_MAX_Y:
                btn = k
        if btn is None:
            return False
        r = btn.BoundingRectangle
        auto.Click((r.left + r.right) // 2, r.top + 3, waitTime=0.3)
        panel = wait_for(self.overflow_panel, 4, refresh=self.refresh)
        if panel is None:
            return False

        def rows():
            """(row_index_of_target, target_text, [indices of on-screen rows])"""
            idx, tgt, shown = None, None, []
            items = []
            for n, d in dfs(panel, max_depth=3):
                kids = n.GetChildren() if n.ControlTypeName == "GroupControl" else []
                if len(kids) > 5 and sum(1 for k in kids if texts(k, 3)) > 5:
                    items = kids            # the list of rows
                    break
            for i, r in enumerate(items):
                t = [x for x, _ in dfs(r, max_depth=3)
                     if x.ControlTypeName == "TextControl" and x.Name]
                if t and t[0].Name == name:
                    idx, tgt = i, t[0]
                if visible(r) and r.BoundingRectangle.height() > 30:
                    shown.append(i)
            return idx, tgt, shown

        idx, target, shown = rows()
        if target is None:
            return False
        pr = panel.BoundingRectangle
        last_shown = None
        # The panel keeps its scroll position between openings, so the row
        # can be above OR below what's on screen. Scroll toward it, by more
        # ticks the further away it is, until it's on screen.
        for _ in range(60):
            if visible(target) and target.BoundingRectangle.top >= pr.top:
                break
            if not shown:
                break
            if idx < shown[0]:
                gap, wheel = shown[0] - idx, auto.WheelUp
            elif idx > shown[-1]:
                gap, wheel = idx - shown[-1], auto.WheelDown
            else:
                gap, wheel = 1, auto.WheelDown    # in range but clipped
            auto.MoveTo(pr.left + 80, (pr.top + pr.bottom) // 2, moveSpeed=2)
            wheel(max(1, min(10, gap)), waitTime=0.25)
            self.refresh()
            idx, target, shown = rows()
            if target is None:
                return False
            if shown == last_shown:     # hit the top/bottom - no movement
                break
            last_shown = shown
        if not visible(target):
            return False
        tr = target.BoundingRectangle
        auto.Click((tr.left + tr.right) // 2, (tr.top + tr.bottom) // 2, waitTime=0.8)
        return bool(wait_for(lambda: self.visible_tab(name), 4, refresh=self.refresh))

    def bring_forward_via_list(self, name):
        """The user's way: '+' -> Creator list -> search the name -> click
        the card. For a creator that is already open this switches to their
        existing tab (no duplicate) and moves it to the front of the bar,
        so no scrolling through the overflow menu is needed."""
        if not ensure_creator_list(self):
            return False
        box = self.search_box()
        if box is None:
            return False
        type_into(box, name)

        def card():
            self.refresh()
            return self.find_card(name)

        c = wait_for(card, 5)
        if c is None:
            return False
        r = c.BoundingRectangle
        auto.Click(r.left + r.width() // 3, r.top + r.height() // 3, waitTime=0.5)
        return bool(wait_for(lambda: self.visible_tab(name), 5, refresh=self.refresh))

    def close_creator(self, name):
        self.handle_idle()
        if self.visible_tab(name) is None and not self.bring_forward_via_list(name) \
                and not self.bring_forward(name):
            return False, "could not bring the tab forward to close it"
        if self.close_visible_tab(name):
            return True, None
        return False, "pressed x, but the tab is still open"

    def close_creator_list(self):
        """Close a 'Creator list' tab via the x right after its title."""
        strip = self.tab_strip()
        if strip is None:
            return False
        nodes = self._tab_nodes(strip)
        for i, k in enumerate(nodes):
            if k.ControlTypeName == "TextControl" and k.Name == CREATOR_LIST_TITLE and visible(k):
                for x in nodes[i + 1:i + 3]:
                    r = x.BoundingRectangle
                    if x.ControlTypeName == "GroupControl" and visible(x) \
                            and r.left >= k.BoundingRectangle.right and r.width() <= 50:
                        # Top edge again: notification toasts in the top-right
                        # corner start just below it and cover the middle.
                        auto.Click((r.left + r.right) // 2, r.top + 3, waitTime=0.3)
                        return True
        return False

    def overflow_count(self):
        """Once the bar is full, Infloww puts new tabs at the front and
        moves the older ones into a 'N v' menu right of the '+'. Returns N
        (0 when there is no such menu)."""
        strip = self.tab_strip()
        if strip is None:
            return 0
        for k in strip.GetChildren():
            if k.ControlTypeName != "GroupControl" or k.BoundingRectangle.bottom > TAB_BAR_MAX_Y:
                continue
            t = texts(k, 3)
            if t and re.fullmatch(r"\d+", t[0]):
                return int(t[0])
        return 0

    def plus_button(self):
        """The '+': a small text-less group holding one image, the first
        such thing to the right of the last tab. Absent while a Creator
        list tab is open (that tab's own close icon looks similar, so
        don't look for '+' then)."""
        strip = self.tab_strip()
        if strip is None:
            return None
        nodes = self._tab_nodes(strip)
        if any(k.Name == CREATOR_LIST_TITLE for k in nodes):
            return None
        # Creator tabs are buttons named "<creator> <badges>", so a name
        # check is enough here - no need to read each tab's texts.
        tab_right = max((k.BoundingRectangle.right for k in nodes
                         if k.ControlTypeName == "ButtonControl" and k.Name
                         and visible(k)), default=0)
        best = None
        for k in strip.GetChildren():
            r = k.BoundingRectangle
            if (k.ControlTypeName == "GroupControl" and 0 < r.bottom <= TAB_BAR_MAX_Y
                    and 15 <= r.width() <= 50 and r.left >= tab_right - 15
                    and [c.ControlTypeName for c in k.GetChildren()] == ["ImageControl"]):
                if best is None or r.left < best.BoundingRectangle.left:
                    best = k
        return best

    def click_plus(self):
        plus = self.plus_button()
        if plus is None or not visible(plus):
            return False
        r = plus.BoundingRectangle
        # Click near the TOP edge: the unread badges and notifications sit
        # over the lower half of the strip and can swallow a centred click.
        x = (r.left + r.right) // 2
        y = r.top + max(3, r.height() // 6)
        auto.Click(x, y, waitTime=0.1)
        return True

    def search_box(self):
        n = find_named(self.win, SEARCH_BOX_NAME, "EditControl")
        return n if n is not None and visible(n) else None

    def card_controls(self):
        """Every creator card in the Creator list section. Chromium nests
        them in a grid wrapper when there are many, but flattens that
        wrapper away when a search leaves only a few - so search by shape
        at any depth instead of relying on one container."""
        box = self.search_box()
        if box is None:
            return []
        section = box.GetParentControl()
        if section is not None:
            section = section.GetParentControl()
        if section is None:
            return []
        return [n for n, d in dfs(section, max_depth=4)
                if n.ControlTypeName == "GroupControl" and is_card(n)]

    def find_card(self, name):
        """The on-screen card for `name` (exact, then any capitalisation).
        Cheaper than read_cards: no 'Opened' check, on-screen cards only."""
        loose = None
        for c in self.card_controls():
            if not visible(c):
                continue
            for k in c.GetChildren():
                if k.ControlTypeName == "TextControl" and k.Name:
                    if k.Name == name:
                        return c
                    if loose is None and k.Name.lower() == name.lower():
                        loose = c
                    break
        return loose

    def read_cards(self):
        """[(name, opened, card_control)] for every card, on screen or not."""
        out = []
        for c in self.card_controls():
            name = None
            for k in c.GetChildren():
                if k.ControlTypeName == "TextControl" and k.Name:
                    name = k.Name
                    break
            if not name:
                t = texts(c, 3)
                name = t[0] if t else None
            if name:
                out.append((name, "Opened" in texts(c, 6), c))
        return out


def is_card(c):
    """A creator card: an avatar group (holding an image) followed by the
    creator's name as a direct text child."""
    try:
        kids = c.GetChildren()
    except Exception:
        return False
    has_avatar = any(k.ControlTypeName == "GroupControl"
                     and any(g.ControlTypeName == "ImageControl" for g in k.GetChildren())
                     for k in kids[:1])
    has_name = any(k.ControlTypeName == "TextControl" and k.Name for k in kids)
    return has_avatar and has_name


def wait_for(fn, timeout=6.0, poll=0.12, refresh=None):
    end = time.time() + timeout
    while time.time() < end:
        if refresh:
            refresh()
        v = fn()
        if v:
            return v
        time.sleep(poll)
    return None


def type_into(box, text):
    """Replace the box's text. Pastes instead of typing key by key, and
    clicks without gliding the mouse - both were most of the per-creator
    time. An empty text just clears the box."""
    r = box.BoundingRectangle
    auto.Click((r.left + r.right) // 2, (r.top + r.bottom) // 2, waitTime=0.05)
    auto.SendKeys("{Ctrl}a{Back}", interval=0.01, waitTime=0.05)
    if not text:
        return
    try:
        try:
            saved = auto.GetClipboardText()      # put the user's clipboard back after
        except Exception:
            saved = None
        auto.SetClipboardText(text)
        auto.SendKeys("{Ctrl}v", interval=0.01, waitTime=0.1)
        if saved is not None:
            auto.SetClipboardText(saved)
        if (box.GetValuePattern().Value or "") == text:
            return
        auto.SendKeys("{Ctrl}a{Back}", interval=0.01, waitTime=0.05)
    except Exception:
        pass
    safe = re.sub(r"([{}()+^%~])", r"{\1}", text)
    auto.SendKeys(safe, interval=0.01, waitTime=0.1)


# --- the actual job -----------------------------------------------------

def load_excluded():
    if not os.path.exists(EXCLUDE_FILE):
        return set()
    out = set()
    with open(EXCLUDE_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line:
                out.add(line.lower())
    return out


def ensure_creator_list(m):
    """Get a 'Creator list' tab on screen: reuse one that is open, else '+'."""
    m.refresh()
    # Fast path for the middle of a run: the last card click used up the
    # Creator list, so just press '+'. The other checks only run if that
    # doesn't bring the list up.
    if m.click_plus() and wait_for(m.search_box, 3, refresh=m.refresh):
        return True
    if m.search_box():
        return True
    if m.handle_idle() and m.search_box():
        return True
    title = m.top_text(CREATOR_LIST_TITLE)
    if title is not None:
        # Open but not the active tab - click its title.
        r = title.BoundingRectangle
        auto.Click((r.left + r.right) // 2, r.top + 3, waitTime=0.1)
        if wait_for(m.search_box, 4, refresh=m.refresh):
            return True
    for attempt in range(3):
        if not m.click_plus():
            m.refresh()
            time.sleep(0.8)
            continue
        if wait_for(m.search_box, 5, refresh=m.refresh):
            return True
    return False


def open_creator(m, name):
    """With the Creator list on screen, open `name`. True once its tab exists."""
    box = m.search_box()
    if box is None:
        return False, "search box not found"
    type_into(box, name)

    def target():
        m.refresh()
        return m.find_card(name)

    card = wait_for(target, 5)
    if card is None:
        return False, "card did not appear after searching"
    r = card.BoundingRectangle
    # Click on the card's name area (left-middle, away from badges).
    auto.Click(r.left + r.width() // 3, r.top + r.height() // 3, waitTime=0.1)

    def tab_is_open():
        m.refresh()
        return m.top_text(name) is not None and m.top_text(CREATOR_LIST_TITLE) is None

    if wait_for(tab_is_open, 6):
        return True, None
    return False, "clicked, but no tab appeared"


def save_excluded(names):
    with open(EXCLUDE_FILE, "w", encoding="utf-8") as f:
        f.write("# Creators the tool should NOT open - one per line, as shown in\n"
                "# Infloww's Creator list (capital letters don't matter).\n")
        for n in sorted(names, key=str.lower):
            f.write(n + "\n")


def _clear_search(m):
    """A Creator list left open may still have a search typed in, which
    would hide everyone else - clear it before reading."""
    box = m.search_box()
    if box is None:
        return
    try:
        current = box.GetValuePattern().Value
    except Exception:
        current = "?"
    if current:
        type_into(box, "")
        time.sleep(1.0)
        m.refresh()


def read_creator_names(log=print):
    """Open the Creator list, read every creator name, close it again.
    Returns [(name, opened)]."""
    m = Messages(log=log)
    m.activate()
    before = m.open_tabs()
    if not ensure_creator_list(m):
        raise RuntimeError("Could not open the Creator list (the '+' was not found or did nothing).")
    _clear_search(m)
    cards = [(n, op) for n, op, _ in m.read_cards()]
    if CREATOR_LIST_TITLE not in before:
        m.refresh()
        m.close_creator_list()
    log(f"Read {len(cards)} creators from Infloww.")
    return cards


def remove_creators(names, log=print, should_stop=lambda: False):
    """Close the tabs of these creators (the SKIP list). Opens nobody.
    Uses the Creator list's 'Opened' labels to know who is actually open,
    so creators that aren't open are just reported, not hunted for."""
    wanted = {n.lower() for n in names}
    if not wanted:
        log("Nobody selected - nothing to close.")
        return [], []
    m = Messages(log=log)
    log(f"Window: {m.title}")
    m.activate()
    before = m.open_tabs()
    if not ensure_creator_list(m):
        raise RuntimeError("Could not open the Creator list (the '+' was not found or did nothing).")
    _clear_search(m)
    cards = m.read_cards()
    if not cards:
        raise RuntimeError("Creator list opened but no creator cards could be read.")
    to_close = [n for n, opened, _ in cards if n.lower() in wanted and (opened or n in before)]
    not_open = [n for n, opened, _ in cards if n.lower() in wanted and n not in to_close]
    # Done with the list - close it so it doesn't sit in the bar.
    if CREATOR_LIST_TITLE not in before:
        m.refresh()
        m.close_creator_list()
    if not_open:
        log("Not open, nothing to close: " + ", ".join(not_open))
    log(f"Closing ({len(to_close)}): {', '.join(to_close) or '-'}")

    closed, failed = [], []
    for i, name in enumerate(to_close, 1):
        if should_stop():
            log("Stopped.")
            break
        ok, why = m.close_creator(name)
        log(f"[{i}/{len(to_close)}] close {name}: " + ("ok" if ok else f"FAILED - {why}"))
        (closed if ok else failed).append(name)
    m.refresh()
    if CREATOR_LIST_TITLE in m.open_tabs():     # don't leave a spare one behind
        m.close_creator_list()
        m.refresh()
    log("")
    log(f"Closed {len(closed)} of {len(to_close)}. "
        f"Tabs now open: {len(m.open_tabs()) + m.overflow_count()}.")
    if failed:
        log("! Not closed: " + ", ".join(failed) + " - press CLOSE again to retry them.")
    return closed, failed


def run(excluded, only=(), max_n=0, dry_run=False, log=print, should_stop=lambda: False,
        close_skipped=False):
    """Open every creator not in `excluded` (lower-case names). Skipped
    creators are left alone, unless close_skipped is set, in which case
    their open tabs are closed too. Returns (opened, failed) name lists."""
    excluded = {e.lower() for e in excluded}
    m = Messages(log=log)
    log(f"Window: {m.title}")
    m.activate()

    before = m.open_tabs()
    hidden_before = m.overflow_count()
    log(f"Tabs already open: {len(before) + hidden_before}")

    if not ensure_creator_list(m):
        raise RuntimeError("Could not open the Creator list (the '+' was not found or did nothing).")
    _clear_search(m)

    cards = m.read_cards()
    if not cards:
        raise RuntimeError("Creator list opened but no creator cards could be read.")
    log(f"Creators in the list: {len(cards)}")

    only_l = [o.lower() for o in only]
    targets, n_excluded, n_open = [], 0, 0
    for name, opened, _ in cards:
        low = name.lower()
        if only_l and low not in only_l:
            continue
        if low in excluded:
            n_excluded += 1
        elif opened or name in before:
            n_open += 1
        else:
            targets.append(name)
    for o in only:
        if o.lower() not in {n.lower() for n, _, _ in cards}:
            log(f"! '{o}' is not in the creator list")
    if max_n:
        targets = targets[:max_n]

    to_close = [name for name, opened, _ in cards
                if close_skipped and (opened or name in before) and name.lower() in excluded
                and (not only_l or name.lower() in only_l)]
    log(f"Skipping {n_excluded} on the skip list and {n_open} already open.")
    if to_close:
        log(f"Open but on the skip list - closing ({len(to_close)}): {', '.join(to_close)}")
    log(f"To open ({len(targets)}): {', '.join(targets) or '-'}")
    closed, close_failed = [], []
    if to_close and not dry_run:
        for name in to_close:
            if should_stop():
                break
            ok, why = m.close_creator(name)
            log(f"close {name}: " + ("ok" if ok else f"FAILED - {why}"))
            (closed if ok else close_failed).append(name)
        if close_failed:
            log("! Could not close: " + ", ".join(close_failed))

    if dry_run or not targets:
        # Leave the bar as it was: close the Creator list if we opened it.
        if CREATOR_LIST_TITLE not in before:
            m.refresh()
            m.close_creator_list()
        return [], []

    done, failed = [], []
    start = time.time()
    for i, name in enumerate(targets, 1):
        if should_stop():
            log("Stopped.")
            if CREATOR_LIST_TITLE in m.open_tabs():
                m.close_creator_list()
            break
        ok, why = False, None
        for attempt in range(2):
            if not ensure_creator_list(m):
                why = "could not open the Creator list"
                continue
            ok, why = open_creator(m, name)
            if ok:
                break
        log(f"[{i}/{len(targets)}] {name}: " + ("ok" if ok else f"FAILED - {why}"))
        (done if ok else failed).append(name)

    m.refresh()
    after = m.open_tabs()
    hidden = m.overflow_count()
    log("")
    log(f"Opened {len(done)} of {len(targets)} in {time.time() - start:.0f}s. "
        f"Tabs now open: {len(after) + hidden}.")
    # Tabs pushed into the overflow menu aren't readable by name, so only
    # check for vanished tabs when nothing has overflowed.
    lost = [t for t in before if t not in after and t != CREATOR_LIST_TITLE]
    if lost and not hidden:
        log("! These tabs were open before but are gone now: " + ", ".join(lost))
    if failed:
        log("! Not opened: " + ", ".join(failed) + " - press Start again to retry them.")
    return done, failed


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", action="append", default=[],
                    help="open just this creator (repeat for several)")
    ap.add_argument("--max", type=int, default=0, help="stop after N creators")
    ap.add_argument("--dry-run", action="store_true",
                    help="list who would be opened, open nothing")
    args = ap.parse_args()
    try:
        run(load_excluded(), args.only, args.max, args.dry_run,
            log=lambda t: print(t, flush=True))
    except RuntimeError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
