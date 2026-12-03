# Mise web app

React + TypeScript + FullCalendar (Vite).

```bash
npm install
npm run dev     # http://localhost:5173, proxies /api to the backend on :8000
npm run build   # type-check and build to dist/ (served by FastAPI in Docker)
```

- `src/App.tsx`: state, loading, edits, sick-call re-solve
- `src/components/ScheduleCalendar.tsx`: week view with drag/resize; shifts that break a rule turn red
- `src/components/CoverageGrid.tsx`: scheduled vs. needed per hour
- `src/components/Sidebar.tsx`: cost, rule check, explanations, hours per person
- `src/components/ShiftPanel.tsx`: shift details, call in sick, remove
