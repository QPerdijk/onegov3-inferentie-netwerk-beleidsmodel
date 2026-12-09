#!/usr/bin/env bash
# Zelfstandig Mesa-prototype. Gebruik: bash scripts/abm.sh setup|check|calendar-check|run [opties].
set -euo pipefail
cd "$(dirname "$0")/.."
action="${1:-run}"
if [[ $# -gt 0 ]]; then shift; fi
python_abm="abm/.venv/bin/python"
case "$action" in
  setup)
    python3 -c 'import sys; assert sys.version_info >= (3, 12), "Python 3.12 of nieuwer nodig"'
    python3 -m venv abm/.venv
    "$python_abm" -m pip install -r abm/requirements.txt
    ;;
  check|calendar-check|run)
    if [[ ! -x "$python_abm" ]]; then
      echo "FAIL: voer eerst bash scripts/abm.sh setup uit." >&2
      exit 1
    fi
    if [[ "$action" == calendar-check ]]; then
      if [[ ! -x backend/.venv/bin/python ]]; then
        echo "FAIL: voor kalendervergelijking is ook de bestaande backend-omgeving nodig." >&2
        exit 1
      fi
      # Vergelijk alle dagen met de oorspronkelijke functie, zonder deze in het ABM te importeren.
      reference_abm="$(mktemp "${TMPDIR:-/tmp}/onegov-abm-calendar.XXXXXX")"
      trap 'rm -f -- "$reference_abm"' EXIT
      (cd backend && .venv/bin/python - "$reference_abm" <<'PY'
import datetime as dt
import json
import sys
from pathlib import Path
from app.year import load_config, day_plan
cfg = load_config()
orgs = ["ministerie", "uitvoering", "provincie", "gemeenten"]
start = dt.date(cfg["year"], 1, 1)
days = (dt.date(cfg["year"] + 1, 1, 1) - start).days
plans = {}
for i in range(days):
    day = start + dt.timedelta(days=i)
    plans[day.isoformat()] = day_plan(day, cfg, orgs)["factors"]
Path(sys.argv[1]).write_text(json.dumps(plans))
PY
      )
      "$python_abm" - "$reference_abm" <<'PY'
import datetime as dt
import json
import sys
from pathlib import Path
from abm.model import InferenceNetwork, annual_factors
model = InferenceNetwork()
reference = json.loads(Path(sys.argv[1]).read_text())
for date, expected in reference.items():
    actual = annual_factors(dt.date.fromisoformat(date), model.year_config, list(model.organisations))
    if actual != expected:
        raise SystemExit(f"FAIL: jaarfactoren verschillen op {date}")
print(f"OK: alle {len(reference)} kalenderdagen zijn gelijk aan het eerdere jaarmodel.")
PY
    elif [[ "$action" == check ]]; then
      "$python_abm" -m unittest discover -s abm/tests -v
      echo "OK: ABM-controles geslaagd."
    else
      "$python_abm" -m abm.model_run "$@"
    fi
    ;;
  *) echo "Gebruik: bash scripts/abm.sh setup|check|calendar-check|run [opties]" >&2; exit 2 ;;
esac
