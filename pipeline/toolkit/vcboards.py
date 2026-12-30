# Browser fallback for cli/vc_boards.py (Sequoia, a16z). load("vcboards") after core.py.
# Use when the CLI errors on a board or prints "still truncated". Each writes rows in the CLI's shape;
# then run cli/vc_boards.py ... --from FILE so the usual title / location / dedup / JD steps apply.
import json as _json

A16Z_WORDS = ["engineer", "developer", "learning", "ai", "llm", "mlops", "technical staff"]


def a16z_browser(out, days=3, words=A16Z_WORDS, max_clicks=60):
    """Each word: open ?q=word&posted=days (US), click "Show more jobs" until it is gone or stops adding cards."""
    import urllib.parse
    rows, seen = [], set()
    for w in words:
        open_tab("https://jobs.a16z.com/jobs?" + urllib.parse.urlencode({"q": w, "posted": days, "locations": "country:us"}),
                 "jobs.a16z.com")
        wait_for_load(); wait(2)
        n = -1
        for _ in range(max_clicks):
            c = js("document.querySelectorAll('article').length")
            more = js("!![...document.querySelectorAll('button')].find(b => /show more jobs/i.test(b.innerText) && !b.disabled)")
            if c == n or not more:
                break
            n = c
            js("[...document.querySelectorAll('button')].find(b => /show more jobs/i.test(b.innerText)).click()")
            wait(2)
        got = _json.loads(js(js_file("a16z_cards")))
        print(f"a16z {w!r}: {len(got)} cards")
        for r in got:
            if r["apply_url"] not in seen:
                seen.add(r["apply_url"]); rows.append(r)
    close_work_tab("jobs.a16z.com")
    _json.dump(rows, open(out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return len(rows)


_SEQ_JS = r"""
(async () => {
  const tok = (document.documentElement.innerHTML.match(/"csrfToken":"([^"]+)"/) || [])[1];
  const rows = []; let seq = null;
  for (let i = 0; i < 50; i++) {
    const meta = {size: 100}; if (seq) meta.sequence = seq;
    const r = await fetch('/api-boards/search-jobs', {method: 'POST', credentials: 'include',
      headers: {'Content-Type': 'application/json', 'x-csrf-token': tok},
      body: JSON.stringify({meta, board: {id: 'sequoia-capital', isParent: true},
                            query: {postedSince: 'P%dD', locations: ['United States']}})});
    if (!r.ok) return JSON.stringify({error: r.status + ' ' + (await r.text()).slice(0, 200), rows});
    const d = await r.json();
    for (const j of d.jobs) rows.push({source: 'sequoia', company: j.companyName, title: j.title, locations: j.locations || [],
      apply_url: j.applyUrl || j.url, posted: j.timeStamp, salary: null, min_years: j.minYearsExp || null});
    seq = d.meta && d.meta.sequence;
    if (!d.jobs.length || !seq || rows.length >= d.total) break;
  }
  return JSON.stringify({rows});
})()
"""


def sequoia_browser(out, days=3):
    """Calls the board's own search API from the open page (its cookie and CSRF token)."""
    open_tab("https://jobs.sequoiacap.com/jobs", "jobs.sequoiacap.com")
    wait_for_load(); wait(4)
    d = _json.loads(js(_SEQ_JS % days))
    close_work_tab("jobs.sequoiacap.com")
    if d.get("error"):
        print("sequoia_browser:", d["error"], "- the API changed; read the page DOM instead (ops/discovery-sources.md)")
    _json.dump(d["rows"], open(out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"sequoia: {len(d['rows'])} rows")
    return len(d["rows"])
