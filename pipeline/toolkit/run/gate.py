# Pre-submit gate runner (pipe into browser-harness). Logs the result and records employer AI holds. Never fills, clicks or closes anything.
#   SUB=<tab substring> [JOB=jobs/FILE.md]   run toolkit/gate.py on that tab (JOB is found from the tab url when it
#                                            matches an active job file's url / apply_url; provide it for custom domains)
# Run before submitting. Runners that require a logged PASS also recheck the live form before clicking.
# Exit line: "GATE PASS" or "GATE FAIL n" (a FAIL is fixed in the form, or the user decides and the send runs FORCE=1).
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("gate")
attach(env("SUB", required=True), take=False)
fails, warns = gate(job_path(env("JOB")) if env("JOB") else None)
print("GATE PASS" if not fails else "GATE FAIL %d" % len(fails))
