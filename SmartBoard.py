import os, sys, json, time, threading, datetime
import pyperclip, keyboard, pystray
from PIL import Image, ImageDraw
from tkinter import messagebox

HERE = os.path.dirname(os.path.abspath(sys.argv[0]))
CONF = os.path.join(HERE, "hotkey.json")

ENABLED = True
HISTORY = []
HISTORY_SIZE = 100
HOTKEY_HANDLES = []
TRIGGER_HANDLES = []

# Common system-reserved/global hotkeys we should not attempt to register
RESERVED_HOTKEYS = {
    "alt+tab", "alt+f4", "alt+esc", "alt+space",
    "ctrl+alt+del", "ctrl+shift+esc",
    "win+d", "win+l", "win+tab", "win+space", "win+r", "win+prtsc",
}

def _norm_hotkey(hk: str) -> str:
    """Normalize a hotkey string for reliable comparison."""
    if not isinstance(hk, str):
        return ""
    parts = [p.strip() for p in hk.lower().split("+") if p.strip()]
    return "+".join(parts)

def _icon_img(size=64):
    img = Image.new("RGBA", (size, size), (30, 30, 30, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([10, 14, 54, 50], outline=(220, 220, 220, 255), width=3)
    d.rectangle([14, 10, 58, 46], outline=(120, 200, 255, 255), width=3)
    return img

def load_config():
    global HISTORY_SIZE
    if not os.path.exists(CONF):
        with open(CONF, "w", encoding="utf-8") as f:
            json.dump({
                "history_size": 100,
                "snippets": [
                    {"name":"GitHub","hotkey":"ctrl+alt+1","text":"https://github.com/"},
                    {"name":"Email Sig","hotkey":"ctrl+alt+2","text":"Best,\nJake\n{{date}}"},
                    {"name":"PR Template","trigger":";pr","text":"Title:\nSummary:\nSteps:\n"}
                ]
            }, f, indent=2)
    with open(CONF, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    HISTORY_SIZE = int(cfg.get("history_size", 100))
    return cfg.get("snippets", [])

def render_vars(text: str) -> str:
    now = datetime.datetime.now()
    repl = {
        "{{date}}": now.strftime("%Y-%m-%d"),
        "{{time}}": now.strftime("%H:%M"),
        "{{datetime}}": now.strftime("%Y-%m-%d %H:%M"),
        "{{clipboard}}": (HISTORY[-1] if HISTORY else "")
    }
    for k, v in repl.items():
        text = text.replace(k, v)
    return text

def paste_text(raw: str):
    if not ENABLED:
        return
    txt = render_vars(raw)
    try:
        prev = pyperclip.paste()
    except Exception:
        prev = None
    try:
        pyperclip.copy(txt)
        keyboard.send("ctrl+v")
        if prev is not None:
            pyperclip.copy(prev)
    except Exception as e:
        messagebox.showerror("Snips", f"Paste failed:\n{e}")

def register(snippets):
    # Clear previous
    for h in HOTKEY_HANDLES + TRIGGER_HANDLES:
        try: keyboard.remove_hotkey(h)
        except Exception: pass
    HOTKEY_HANDLES.clear(); TRIGGER_HANDLES.clear()

    # Hotkeys
    seen_hotkeys = set()
    warnings = []
    for s in snippets:
        text = s.get("text", "")
        if "hotkey" in s:
            raw_hk = s.get("hotkey", "")
            norm = _norm_hotkey(raw_hk)
            if not norm:
                warnings.append(f"Invalid hotkey format: {raw_hk}")
                continue
            if norm in seen_hotkeys:
                warnings.append(f"Duplicate hotkey skipped: {raw_hk}")
                continue
            if norm in RESERVED_HOTKEYS or norm.startswith("win+"):
                warnings.append(f"Reserved/OS hotkey skipped: {raw_hk}")
                continue
            try:
                h = keyboard.add_hotkey(raw_hk, lambda t=text: paste_text(t))
                HOTKEY_HANDLES.append(h)
                seen_hotkeys.add(norm)
            except Exception as e:
                warnings.append(f"Failed to register {raw_hk}: {e}")

    # Simple text triggers (static). Note: no variables here.
    for s in snippets:
        if "trigger" in s and "{{" not in s.get("text", ""):
            h = keyboard.add_abbreviation(s["trigger"], s["text"])
            TRIGGER_HANDLES.append(h)

    # Surface any issues once after attempting to register all
    if warnings:
        msg = "\n".join(warnings[:20])
        if len(warnings) > 20:
            msg += f"\n...and {len(warnings) - 20} more"
        messagebox.showwarning("Snips - Hotkey issues", msg)

def clipboard_worker():
    last = None
    while True:
        try:
            cur = pyperclip.paste()
            if isinstance(cur, str) and cur != last and cur.strip() != "":
                HISTORY.append(cur)
                del HISTORY[:-HISTORY_SIZE]
                last = cur
        except Exception:
            pass
        time.sleep(0.3)

def toggle_enabled(icon, item):
    global ENABLED
    ENABLED = not ENABLED
    item.text = "Disable" if ENABLED else "Enable"
    icon.title = f"Snips ({'On' if ENABLED else 'Off'})"

def open_config(icon=None, item=None):
    try:
        os.startfile(CONF)  # Windows
    except Exception:
        messagebox.showinfo("Snips", f"Config: {CONF}")

def reload_config(icon=None, item=None):
    try:
        snippets = load_config()
        register(snippets)
    except Exception as e:
        messagebox.showerror("Snips", f"Reload failed:\n{e}")

def quit_app(icon, item):
    icon.stop()
    os._exit(0)

def main():
    snippets = load_config()
    register(snippets)

    t = threading.Thread(target=clipboard_worker, daemon=True)
    t.start()

    menu = pystray.Menu(
        pystray.MenuItem("Disable", toggle_enabled),
        pystray.MenuItem("Reload config", reload_config),
        pystray.MenuItem("Open hotkey.json", open_config),
        pystray.MenuItem("Quit", quit_app),
    )
    icon = pystray.Icon("Snips", _icon_img(), "Snips (On)", menu)
    icon.run()

if __name__ == "__main__":
    main()
