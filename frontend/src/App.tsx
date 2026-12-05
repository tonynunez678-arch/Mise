import { useEffect, useState } from "react";
import { api } from "./api";
import SchedulePage from "./pages/SchedulePage";
import StaffPage from "./pages/StaffPage";
import StorePage from "./pages/StorePage";
import TeamPage from "./pages/TeamPage";
import type { Store } from "./types";

type Route = "schedule" | "team" | "store" | "me";
const ROUTES: { id: Route; label: string }[] = [
  { id: "schedule", label: "Schedule" },
  { id: "team", label: "Team" },
  { id: "store", label: "Store" },
  { id: "me", label: "Staff view" },
];

function readRoute(): Route {
  const r = window.location.hash.replace(/^#\/?/, "");
  return ROUTES.some((x) => x.id === r) ? (r as Route) : "schedule";
}

export default function App() {
  const [stores, setStores] = useState<Store[]>([]);
  const [storeId, setStoreId] = useState<number | null>(null);
  const [route, setRoute] = useState<Route>(readRoute);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onHash = () => setRoute(readRoute());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    api
      .stores()
      .then((s) => {
        setStores(s);
        if (s.length) setStoreId(s[0].id);
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  const store = stores.find((s) => s.id === storeId) ?? null;
  const refreshStores = () => api.stores().then(setStores).catch(() => {});
  const ADD = "add";

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">Mise</span>
          <span className="tagline">Everything in its place. Everyone on time.</span>
        </div>
        <div className="controls">
          <label>
            Store
            <select
              value={storeId ?? ""}
              onChange={(e) => {
                if (e.target.value === ADD) window.location.hash = "#/store";
                else setStoreId(Number(e.target.value));
              }}
              disabled={!stores.length}
            >
              {stores.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
              <option value={ADD}>+ Add a store…</option>
            </select>
          </label>
        </div>
      </header>

      <nav className="tabs" aria-label="Sections">
        {ROUTES.map((r) => (
          <a key={r.id} href={`#/${r.id}`} className={route === r.id ? "tab active" : "tab"}
             aria-current={route === r.id ? "page" : undefined}>
            {r.label}
          </a>
        ))}
      </nav>

      {error && <p className="pill error">{error}</p>}
      {store && route === "schedule" && <SchedulePage key={store.id} store={store} />}
      {store && route === "team" && <TeamPage key={store.id} store={store} onChanged={refreshStores} />}
      {store && route === "store" && (
        <StorePage
          key={store.id}
          store={store}
          onChanged={refreshStores}
          onCreated={(created) => {
            setStores((all) => [...all, created]);
            setStoreId(created.id);
          }}
          onDeleted={() => {
            api.stores().then((all) => {
              setStores(all);
              setStoreId(all[0]?.id ?? null);
            });
          }}
        />
      )}
      {store && route === "me" && <StaffPage key={store.id} store={store} />}
    </div>
  );
}
