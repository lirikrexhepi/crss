import { useEffect, useState } from 'react';
import { api, ApiError } from '../api';
import type { StatsResponse } from '../types';

function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

export function StatsView() {
  const [startDate, setStartDate] = useState(isoDaysAgo(30));
  const [endDate, setEndDate] = useState(isoDaysAgo(0));
  const [data, setData] = useState<StatsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load(s = startDate, e = endDate) {
    setError(null);
    try {
      setData(await api.getStats(s, e));
    } catch (err) {
      setData(null);
      setError(err instanceof ApiError ? err.message : 'Gabim gjatë llogaritjes së statistikave.');
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const maxStatus = Math.max(1, ...(data?.by_status.map((b) => b.count) ?? [1]));
  const maxCat = Math.max(1, ...(data?.by_category.map((b) => b.count) ?? [1]));

  return (
    <div className="stack">
      <div className="card">
        <div className="card-head">
          <h2>Përmbledhjet statistikore (UI-08)</h2>
          <span className="muted">SC-05 / UC5 · FR-35, FR-36</span>
        </div>
        <form
          className="row-2"
          style={{ alignItems: 'end' }}
          onSubmit={(e) => {
            e.preventDefault();
            void load();
          }}
        >
          <div className="row-2">
            <div>
              <label htmlFor="stats-start">Data e fillimit</label>
              <input id="stats-start" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            </div>
            <div>
              <label htmlFor="stats-end">Data e përfundimit</label>
              <input id="stats-end" type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
            </div>
          </div>
          <div>
            <button className="btn btn-primary" type="submit">Shfaq statistikat</button>
          </div>
        </form>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {data && (
        <>
          <div className="kpi-grid">
            <div className="kpi">
              <div className="kpi-label">Totali i tiketave</div>
              <div className="kpi-val">{data.total}</div>
              <div className="muted">{data.start_date} – {data.end_date}</div>
            </div>
            {data.by_status.slice(0, 3).map((b) => (
              <div className="kpi" key={b.key}>
                <div className="kpi-label">{b.label}</div>
                <div className="kpi-val">{b.count}</div>
              </div>
            ))}
          </div>

          {data.message ? (
            <div className="alert alert-info">{data.message}</div>
          ) : (
            <div className="row-2">
              <div className="card stack">
                <h3>Sipas statusit aktual</h3>
                {data.by_status.map((b) => (
                  <div className="bar-row" key={b.key}>
                    <div className="bar-label">
                      <span>{b.label}</span>
                      <span>{b.count}</span>
                    </div>
                    <div className="bar-track">
                      <div className="bar-fill" style={{ width: `${(b.count / maxStatus) * 100}%` }} />
                    </div>
                  </div>
                ))}
              </div>
              <div className="card stack">
                <h3>Sipas kategorisë (përfshirë joaktivet)</h3>
                {data.by_category.map((b) => (
                  <div className="bar-row" key={b.key}>
                    <div className="bar-label">
                      <span>{b.label} {!b.is_active && <em className="muted">(joaktive)</em>}</span>
                      <span>{b.count}</span>
                    </div>
                    <div className="bar-track">
                      <div
                        className={`bar-fill ${b.is_active ? 'teal' : 'muted'}`}
                        style={{ width: `${(b.count / maxCat) * 100}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
