# Mise

**Tagline:** Everything in its place. Everyone on time.

> From *mise en place*, "everything in its place": the chef's rule of preparing before service. Every chef preps before the rush. Mise preps your team.

## Core Concept
Cafe managers spend hours building weekly schedules by hand and still end up with too many staff during slow hours or too few during the rush. Mise builds the schedule automatically. It predicts how busy each hour will be, then assigns shifts that cover that demand while respecting staff availability, skills, labor laws and the budget.

## Key Features
**Demand forecasting**
- Predicts customer traffic per hour from past sales, day of week, weather and holidays
- Converts traffic into staff needed (e.g. 1 barista per 25 orders per hour)
- **Kaizen loop:** each week, compares predictions to what actually happened and retrains the model, so forecasts keep improving

**Automatic schedule builder**
- **Hard rules (must always hold):** staff availability, maximum hours per week, minimum rest between shifts, required breaks, at least one trained barista on every shift
- **Soft preferences (met when possible):** preferred shifts, even distribution of weekend shifts, fewer split shifts, staying under the labor budget
- Produces a schedule in seconds and explains its choices, e.g. "Added a 2nd barista Sat 8–11am: forecast 60 orders/hr"

**Staff and manager tools**
- Staff submit availability and request shift swaps from their phone
- Managers drag and drop to adjust shifts; the tool warns about any rule that breaks
- Dashboard shows labor cost as a percentage of predicted sales, coverage gaps and hours per person

## Technical Challenges & Solutions
| Challenge | Solution |
|---|---|
| Building a schedule that follows dozens of rules | Google OR-Tools CP-SAT solver with hard constraints and weighted soft goals |
| Accurate demand predictions | Gradient boosting (LightGBM) or Prophet, compared against a "same as last week" baseline |
| Schedules that feel fair | Track shift history; penalize giving the same person too many closing or weekend shifts |
| Small changes shouldn't reshuffle everything | When re-solving after a sick call, penalize changes to existing shifts |
| Solve speed | Time limits on the solver; break the week into days when needed |

## Suggested Stack
- **Backend:** Python + FastAPI with OR-Tools; Postgres
- **Forecasting:** pandas, LightGBM or Prophet
- **Frontend:** React with a calendar component (e.g. FullCalendar)
- **Infra:** Docker, GitHub Actions; background jobs for long solves

## Data
- Kaggle coffee-shop or bakery sales datasets (timestamped transactions)
- Weather history from the Open-Meteo API
- Generated fake staff profiles for testing, or real ones if you partner with a local cafe

## MVP (about 3–5 weeks)
1. Hourly demand forecast from a sales dataset
2. Staff profiles with availability and skills
3. Solver that produces a weekly schedule following all hard rules
4. Calendar view with drag-and-drop editing and rule warnings
5. Cost and coverage summary

**Stretch goals:** shift-swap marketplace, re-scheduling after a sick call, and SMS notifications.

## Metrics to Track
- Forecast error compared with the baseline (e.g. "18% lower error than same-as-last-week")
- Labor cost saved compared with a hand-built or fixed schedule
- Hours of understaffing and overstaffing reduced
- Time to build a schedule: seconds instead of hours by hand

## Branding
- **Name:** Mise (pronounced "MEEZ")
- **Taglines:** Everything in its place. Everyone on time. / Prep your team before the rush. / The right crew, at the right time.
- **Distinctive name for repo/domain:** mise-schedule, getmise, mise-cafe

## Resume Bullet
> Built Mise, a staff scheduling optimizer using LightGBM demand forecasting and Google OR-Tools constraint solving, generating labor-law-compliant weekly schedules in under 5 seconds and reducing simulated overstaffing hours by 22%.
