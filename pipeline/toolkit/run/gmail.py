# Gmail verification step runner (pipe into browser-harness).
#   STEP=find  QUERY='from:<sender> newer_than:1h': open a Gmail tab on that search and list the top rows (no thread opened)
#   STEP=link  QUERY= LINK_RX='verif|validat|activat|confirm' [HOST_RX='<sender>'] [FOLLOW=1]: open the newest match,
#              print the link it found (FOLLOW=1 opens it in a new tab and prints that page), then close the Gmail tab
#   STEP=code  QUERY= [CODE_RX=]: open the newest match and print the code it holds (type it, never save it), then close
# Read only the one matching email; never reply / forward / delete / archive (toolkit/gmail.py docstring).
# Needs the gmail consent in consents.json; without it this stops before opening Gmail: ask the user for the code.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("gmail")
_profile.gmail_consent()
step = env("STEP", "find")
rows = gm_search(env("QUERY", required=True))
for r in rows:
    print("ROW", r)
if step in ("link", "code"):
    if not rows:
        print("NO MATCH: nothing for that search (wait a minute, check spam with 'in:anywhere')")
    else:
        body, links = gm_read_first()
        if step == "code":
            print("CODE:", pick_code(body, env("CODE_RX")))
        else:
            url = pick_link(links, env("LINK_RX", "verif|validat|activat|confirm"), env("HOST_RX"))
            print("LINK:", url or "NONE (links: %s)" % [t for t, _ in links][:8])
            if url and env("FOLLOW") == "1":
                u, text = gm_follow(url)
                print("OPENED:", u)
                print(text)
print("gmail tab:", gm_close())
