#!/usr/bin/env python3
"""Work out how many Actions minutes this run may use. Fails closed on any error."""
import datetime as dt, json, math, os, sys, urllib.request

LIMIT = 500      # total for the survey plus all download runs; raise only with the owner's approval
MARGIN = 6       # setup, final save and GitHub's rounding
MAX_RUN = 330    # a single GitHub job is capped at 6 hours


def minutes_used(runs, current_id):
    total = 0
    for r in runs:
        if str(r["id"]) == str(current_id) or r.get("conclusion") == "skipped":
            continue
        if r["status"] != "completed":
            raise RuntimeError(f"run {r['id']} has not finished")
        a, b = (dt.datetime.fromisoformat(r[k].replace("Z", "+00:00")) for k in ("run_started_at", "updated_at"))
        total += math.ceil((b - a).total_seconds() / 60)
    return total


def allowance(used):
    return max(0, min(MAX_RUN, LIMIT - used - MARGIN))


def main():
    if os.environ.get("GITHUB_RUN_ATTEMPT", "1") != "1":
        sys.exit("Re-runs are disabled because they hide earlier usage. Start a new run.")
    runs, page = [], 1
    while True:
        url = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs?per_page=100&page={page}"
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]})
        with urllib.request.urlopen(req, timeout=60) as resp:
            batch = json.load(resp)["workflow_runs"]
        runs += batch
        if len(batch) < 100:
            break
        page += 1
    used = minutes_used(runs, os.environ["GITHUB_RUN_ID"])
    mins = allowance(used)
    print(f"Used so far: {used} of {LIMIT} minutes. This run may download for up to {mins}.")
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        f.write(f"minutes={mins}\n")


if __name__ == "__main__":
    main()
