# Lineup Impact Explorer

A full-stack dashboard for comparing basketball lineups. It aggregates possession-level data into 1- to 5-player groups, then lets you rank and filter them by offensive, defensive, and rebounding performance.

[Portfolio project card](https://michael-shepherd.vercel.app/?project=lineup)

**Stack:** Django REST Framework, PostgreSQL, Angular

It runs on the real **2025-26 NBA regular season**: 1,230 games and 246,653 possessions built from public play-by-play data.

## What the 2025-26 data shows

Best five-player lineups with at least 500 possessions:

| Lineup | Team | Possessions (offense + defense) | Net rating |
|---|---|---:|---:|
| Holmgren, Gilgeous-Alexander, Williams, Wallace, Dort | Thunder | 567 | +27.3 |
| Robinson, Duren, Jenkins, Harris, Thompson | Pistons | 764 | +26.5 |
| Bridges, Diabaté, Miller, Knueppel, Ball | Hornets | 2,098 | +22.0 |
| Wiggins, Larsson, Adebayo, Mitchell, Powell | Heat | 510 | +21.7 |
| Holmgren, Gilgeous-Alexander, Hartenstein, Wallace, Dort | Thunder | 703 | +20.9 |

The Hornets group stands out: it kept that rating over nearly three times as many possessions as the Thunder group above it.

## What it does

- **Any group size:** looks at every player combination on the floor, not only full 5-player units
- **Two-way metrics:** offensive, defensive, and net rating, plus effective FG%, rebounding rates, and turnover rates
- **Filters:** team, minimum possessions, player search, and rank by any core metric
- **Leader cards:** best net rating, offense, and defense, each shown with its possession count

## How it works

```text
Public play-by-play -> build_season_data.py -> ingest script -> PostgreSQL -> /api/v1/lineups -> Angular dashboard
```

**Finding who was on the court.** The play-by-play feed logs substitutions but not who starts each period, so `backend/scripts/build_season_data.py` works it out: anyone who acts or is subbed out before being subbed in must have started the period. Players with no logged action carry over from the previous period.

**Checking the result.** Every possession has exactly five players per team. Points add up to within 1 of the official final scores across the season (284,393 of 284,394), and field-goal attempts match the separate shot log.

`backend/app/helpers/lineups.py` first totals possessions by five-player unit, then splits those units into every n-player combination. This keeps a full season fast: the first request loads the season, and later ones come from memory.

| Metric | Definition |
|---|---|
| Offensive / defensive rating | Points scored / allowed per 100 possessions |
| Net rating | Offensive rating minus defensive rating |
| Effective FG% | (FGM + 0.5 x 3PM) / FGA |
| Offensive / defensive rebound rate | Rebounds / rebound opportunities on that side of the ball |
| Turnover rate / forced turnover rate | Turnovers / possessions on that side of the ball |

Rate stats are returned on a 0-1 scale. Ratings are per 100 possessions.

## API

`GET /api/v1/lineups`

| Parameter | Default | Notes |
|---|---|---|
| `lineup_size` | `5` | 1 to 5 |
| `team_id` | none | Limit results to one team |
| `min_possessions` | `0` | Hide small samples |
| `sort_by` | `net_rating` | Rating, efficiency, rebounding, turnover, or possession fields |
| `sort_order` | `desc` | `asc` or `desc` |
| `limit` | `100` | 1 to 500 |

## Run it locally

You'll need Python 3.12, Node.js 22, and PostgreSQL.

**1. Create the database** (choose your own local password)

```sql
CREATE USER lineups_app WITH PASSWORD 'choose-a-local-password' CREATEDB;
CREATE DATABASE lineups OWNER lineups_app;
\c lineups
CREATE SCHEMA app AUTHORIZATION lineups_app;
```

**2. Set up the backend and load the data**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

export DJANGO_DEBUG=true         # Windows PowerShell: $env:DJANGO_DEBUG="true"
export POSTGRES_PASSWORD=choose-a-local-password
export PYTHONPATH=.              # Windows PowerShell: $env:PYTHONPATH="."

python manage.py migrate
python scripts/build_season_data.py --season 2025
python scripts/ingest_raw_data.py
python manage.py runserver
```

Building and loading the season takes a few minutes. The first page load then takes up to a minute while the server reads every possession. `.env.example` lists every setting; these are read from your environment, so a `.env` file isn't loaded automatically.

**3. Start the frontend**

```bash
cd frontend
npm install
npm start
```

Then open http://localhost:4200.

**Run the tests** (no database needed)

```bash
cd backend
python -m unittest app.tests.test_lineups
```

## Deployment

`backend/railway.json` and `frontend/railway.json` hold Railway build settings. In production, set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, and `DATABASE_URL`, and put your backend URL in `frontend/src/environments/environment.prod.ts`.

## Limitations

- Net rating is an on-court measure, so it doesn't separate a player's effect from their teammates' or opponents'. On/off splits and adjusted plus-minus would be the natural next steps.
- Small samples can look extreme, which is why the dashboard defaults to 100+ possessions and always shows possession counts.
- Traded players are listed under their last team, though each lineup's stats stay with the team it played for.
- Possessions come from the feed's possession marker and start-of-possession lineups, and possession counts include both offense and defense, so numbers can differ from other stats sites, which also filter lineups in different ways.
- The dashboard loads up to 500 groups, so the team filter can miss groups outside the top 500 in the largest views.

## Data

Play-by-play and shot logs come from the public [shufinskiy/nba_data](https://github.com/shufinskiy/nba_data) archive, which collects them from NBA.com. The data isn't stored in this repo; the build script downloads it. It's used here for non-commercial analysis, and this project isn't affiliated with the NBA or any team.

## How this was built

The project started from a provided Django/Angular starter template (project scaffolding, database models, and ingest script). I built the lineup aggregation, metrics, API options, tests, and dashboard, with AI coding assistance from OpenAI Codex and Claude.
