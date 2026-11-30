# hasharat

Read-only archive rebuild of hasharat.co.il from the Wayback Machine.

`scripts/survey.py` lists archived captures and saves a sample to `survey/`.

## Download

`scripts/download.py` saves reviews, then writer pages and letter indexes, then review images, to `archive/`.
It resumes where it stopped. Progress is in `archive/progress.json`.

It starts when `.github/start-download` changes (or from the Actions tab).
Total Actions time, including the survey, is capped at 500 minutes in `scripts/budget.py`.
The cap does not reset monthly; raise it only with the owner's approval.
