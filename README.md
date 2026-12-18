# Alcovia Assistant Tool Layer

HTTP tool service for the Alcovia assistant, built with FastAPI based on [ASSIGNMENT.md](ASSIGNMENT.md).

## Setup and Run

Requires Python 3.11+ and `pip`.

```bash
python -m venv .venv
pip install -r requirements-dev.txt
uvicorn alcovia_tools.app:app --port 8000
```

- **Tests:** `pytest -v` (81 tests)
- **Lint and type check:** `ruff check .`, `ruff format --check .`, `mypy alcovia_tools`
- **Config:** Copy [.env.example](.env.example) to `.env` if you want to change `APP_HOST`, `APP_PORT`, `LOG_LEVEL`, `DATA_DIR`, or `ACTIONS_LOG_PATH`. Defaults work locally (`127.0.0.1:8000`).
- **Endpoints:** `GET /health`, `GET /tools`, `POST /tools/{tool_name}`, `POST /reset`
- **Docker:** `docker build -t alcovia-tool-layer . && docker run -p 8000:8000 alcovia-tool-layer`. Note: since tool requests read `caller_id` and `role` from the JSON body, put the service behind an auth gateway if you host it publicly.

## What I Found in the Data

- **Clock:** `meta.json` sets `"now"` to `2026-12-21T10:00:00+05:30` (IST).
- **Sessions:** `S057` appears twice. `S006` is marked `scheduled` even though it is on `2026-12-15` (past). `S007` (`06:00Z`, which is `11:30` IST and 1.5h away) and `S008` (`12:30Z`) use UTC. `S009` is cancelled in the future. `S010` has a prompt injection in `internal_note`, and `S012` has a private family note. `S068` falls inside the winter break (`30 Dec to 3 Jan`, FAQ `F016`).
- **Students and roadmaps:** `ST011` is saved as `" aarav khanna"` under coach `C02`, who also coaches `ST003` (`Aarav Mehta`). `ST005` and `ST006` share parent `P004` but have different coaches. `ST008` has two parents. `ST013` is `paused`. `ST015` has no roadmap or progress logs. `ST002` has a roadmap (`2026-12-01`) saying `Build the first prototype` is `done`, while a newer log `L057` (`2026-12-18`) says it is still pending.
- **Progress logs and FAQs:** `L006`, `L023`, and `L042` use `DD/MM/YYYY`, and `L010` uses lowercase `"st003"`. `F002` and `F003` are older duplicates replaced by `F017` and `F018`. `F020` and `F021` are internal to coaches.

## Decisions and Assumptions

- **Access checks first:** `alcovia_tools/auth.py` checks caller permissions before reading any record, so unauthorized callers get `forbidden` without learning whether a student has a roadmap (`ST015`) or why a session cannot move (`S007`).
- **Privacy:** Sensitive fields (`phone`, `email`, `parent_ids`, `joined_on`, `logged_by`, `mentor_id`, `internal_note`) are never returned. Only coaches can see `internal` FAQs. Text inputs have length limits (`2000` chars max for feedback and summaries).
- **Accurate answers:** Older duplicate FAQs (`F002`, `F003`) are removed when loading so only the latest policies are returned. `get_roadmap` adds a `warnings` list when a newer progress log contradicts a milestone marked `done` (`ST002` and `L057`).
- **Rescheduling:** Sessions must be `scheduled`, in the future, and at least 12 hours away (`F017`). Students are limited to 3 reschedules per month (`F017`). `new_datetime` must include a timezone offset (`needs_clarification` if missing), avoid the winter break (`30 Dec to 3 Jan`), and not overlap another scheduled session for the student or mentor.
