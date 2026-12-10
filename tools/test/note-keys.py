#!/usr/bin/env python3
"""Regression test: typing in a note must not trigger the global shortcuts.

The document-level keydown handler used to skip only <input> and <textarea>.
The note body is a contenteditable div, so letters typed into it ran shortcuts
instead: 'n' pressed the + button (creating a task or a note), '1'..'4' switched
tabs away from the editor, 't' jumped to today, arrows changed the day.

Usage:  python3 tools/test/note-keys.py            # serves dist/ itself
        python3 tools/test/note-keys.py http://host/   # tests a running instance
Requires: playwright (pip install playwright) and Google Chrome.
Exits non-zero on failure.
"""
import sys, os, threading, functools, http.server, socketserver
from playwright.sync_api import sync_playwright

ROOT   = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIST   = os.path.join(ROOT, "dist")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
TYPED  = "note 3 test"   # n -> +, t -> today, 3 -> notes tab, all shortcuts


def serve(directory):
    """Serve `directory` on a free port; returns (url, shutdown)."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=directory)
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{httpd.server_address[1]}/", httpd.shutdown


def page(p):
    b = p.chromium.launch(executable_path=CHROME) if os.path.exists(CHROME) else p.chromium.launch()
    return b


def typing_in_a_note(p, url):
    b = page(p)
    pg = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                    user_agent=("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
                                "Mobile/15E148 Safari/604.1"))
    pg.goto(url, wait_until="load")
    pg.wait_for_selector("#fab")

    state = lambda: pg.evaluate("JSON.parse(localStorage.getItem('planly.v1')||'{}')")
    before = state()
    tasks, notes, day = len(before.get("tasks", [])), len(before.get("notes", [])), before.get("date")

    pg.click('.tab[data-view="notes"]');  pg.wait_for_selector("#v-notes.on")
    pg.click("#fab");                     pg.wait_for_selector("#v-note.on")

    # A fresh note focuses its title after 60ms. Let that land, then follow the
    # real flow: title, Enter, body.
    pg.wait_for_function("document.activeElement && document.activeElement.id==='nTitle'")
    pg.keyboard.type("Shopping", delay=40)
    pg.keyboard.press("Enter")
    pg.wait_for_function("document.activeElement && document.activeElement.id==='nBody'")
    pg.keyboard.type(TYPED, delay=40)
    pg.wait_for_timeout(900)              # the autosave debounce is 600ms

    after = state()
    out = {
        "note editor still open": pg.is_visible("#v-note.on"),
        "no sheet on top":        pg.locator(".sheet").count() == 0,
        "no task created":        len(after.get("tasks", [])) == tasks,
        "one note created":       len(after.get("notes", [])) - notes == 1,
        "day unchanged":          after.get("date") == day,
        "body kept the text":     pg.inner_text("#nBody").strip() == TYPED,
    }
    b.close()
    return out


def shortcuts_still_work(p, url):
    """The guard must not disable the desktop shortcuts themselves."""
    b = page(p)
    pg = b.new_page(viewport={"width": 1200, "height": 900})
    pg.goto(url, wait_until="load")
    pg.wait_for_selector("#fab")
    pg.keyboard.press("3"); notes = pg.is_visible("#v-notes.on")
    pg.keyboard.press("1"); day   = pg.is_visible("#v-day.on")
    pg.keyboard.press("n"); pg.wait_for_timeout(300)
    sheet = pg.locator(".sheet").count() > 0
    b.close()
    return {"'3' opens notes": notes, "'1' opens day": day, "'n' opens the editor": sheet}


def main():
    stop = None
    if len(sys.argv) > 1:
        url = sys.argv[1]
    else:
        if not os.path.exists(os.path.join(DIST, "index.html")):
            sys.exit("dist/index.html is missing — run ./build.sh first")
        url, stop = serve(DIST)
    try:
        with sync_playwright() as p:
            results = {}
            results.update(typing_in_a_note(p, url))
            results.update(shortcuts_still_work(p, url))
    finally:
        if stop:
            stop()

    for name, ok in results.items():
        print(("  ok   " if ok else "  FAIL ") + name)
    failed = [k for k, v in results.items() if not v]
    if failed:
        print("\nFAILED: " + ", ".join(failed))
        return 1
    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
