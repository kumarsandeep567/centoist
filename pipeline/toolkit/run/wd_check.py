# Read one Workday posting without starting an application.
# URL=<posting URL> browser-harness < toolkit/run/wd_check.py
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("workday")


def wd_check(url):
    url = wd_posting_url(url)
    if not url:
        return "UNSURE", "provide one Workday posting URL"
    existing = {tab["targetId"] for tab in tabs()}
    existing.add(tab_id())  # tabs() omits the current tab if another agent claimed it
    try:
        open_tab(url, new=True)  # core waits for load and the SPA
        page = js(r"""(() => ({
            url: location.origin + location.pathname,
            text: document.body?.innerText || '',
            apply: [...document.querySelectorAll('a,button')].some(e =>
                /^apply$/i.test(e.innerText.trim()) && e.getBoundingClientRect().width > 0 &&
                e.getBoundingClientRect().height > 0 && getComputedStyle(e).visibility === 'visible' &&
                !e.matches(':disabled,[aria-disabled=true]'))
        }))()""")
        if not page or page["url"].rstrip("/") != url:
            return "UNSURE", "posting did not load at the requested URL"
        return wd_posting_state(page["text"], page["apply"])
    except Exception:
        return "UNSURE", "could not load or read the posting"
    finally:
        # Loading can fail before or after open_tab switches to the new tab.
        if (current := tab_id()) and current not in existing and any(t["targetId"] == current for t in tabs()):
            close_work_tab()


print(*wd_check(env("URL", required=True)))
