# Resume bullets for Mise

These bullets use only numbers measured in [reports/](../reports). If you change the code, regenerate the reports (`python -m mise.forecast`, `python -m mise.simulate`) and update these.

**Project line**
Mise: Cafe Staff Scheduling Optimizer | Python, FastAPI, OR-Tools, LightGBM, PostgreSQL, React, TypeScript, Docker | github.com/tonynunez678-arch/Mise

**Bullets (pick 2–4)**
- Built a staff scheduling optimizer that forecasts hourly cafe demand with LightGBM and generates labor-rule-compliant weekly schedules with Google OR-Tools CP-SAT. Every schedule is solved to a proven optimum, with a median solve time of 0.32s.
- Trained a one-week-ahead hourly demand model on 148k coffee-shop transactions. It cut forecast error 28% compared with a same-as-last-week baseline in an 8-week rolling backtest with no data leakage.
- Modeled availability, max hours, rest periods, breaks and skill coverage as hard constraints, and fairness, preferences and labor budget as weighted soft goals. Added minimal-change re-solving for sick calls.
- In a 24 store-week simulation, forecast-driven schedules cut total under- and overstaffing by 23% (overstaffing by 31%) compared with copying last week's staffing.
- Built a React + FullCalendar interface with drag-and-drop editing, live rule-violation warnings and plain-English explanations, deployed as one Docker image with CI on GitHub Actions.
- Added PostgreSQL persistence (SQLAlchemy + Alembic) and a staff self-service flow where employees swap shifts only with coworkers who can legally take them; manager approval re-validates every labor rule. CI tests run against SQLite and Postgres.

**Be ready to explain**
- Why predict orders relative to the recent level: tree models can't extrapolate a growing trend.
- Why the 4-week average is a fairer baseline, and that LightGBM still beats it by 13.5%.
- Why the fixed template has less overstaffing than Mise: it plans for average demand and understaffs peaks (17% more short-staffed hours).
- How the CP-SAT model works: one yes/no variable per (person, day, possible shift), with coverage linked through slack variables.
- Why weather didn't help: you measured that this dataset barely reacts to rain (~3.5% at the hourly level), and you didn't tune the model to "win" on the test weeks. Interviewers like hearing an honest negative result.
- How swap suggestions stay legal: each candidate is checked by re-running the rule checker on the schedule with the shift moved.
