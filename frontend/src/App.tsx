import React, { useEffect, useState } from 'react';
import { api, ApiError, getStoredToken, setStoredToken } from './api';
import { AdminPanel } from './components/AdminPanel';
import { StatsView } from './components/StatsView';
import { statusBadgeClass, TicketDetailView } from './components/TicketDetailView';
import {
  ROLE_LABELS,
  type CategorySummary,
  type NotificationSummary,
  type TicketSummary,
  type UserSummary,
} from './types';

type View =
  | 'my-tickets'
  | 'new-ticket'
  | 'review'
  | 'assigned'
  | 'notifications'
  | 'stats'
  | 'admin'
  | 'detail';

const DEMO_ACCOUNTS = [
  { label: 'Administrator', sub: 'admin.crss (UC4)', login: 'admin.crss' },
  { label: 'Administratë', sub: 'elira.gashi (UC2/5)', login: 'elira.gashi' },
  { label: 'Raportues (Student)', sub: 'ardit.krasniqi (UC1)', login: 'ardit.krasniqi' },
  { label: 'Personel teknik', sub: 'flamur.berisha (UC3)', login: 'flamur.berisha' },
];

function defaultViewFor(user: UserSummary): View {
  if (user.permissions.includes('USER_MANAGE')) return 'admin';
  if (user.permissions.includes('TICKET_REVIEW')) return 'review';
  if (user.permissions.includes('TICKET_TREAT')) return 'assigned';
  return 'my-tickets';
}

export function App() {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [booting, setBooting] = useState(true);
  const [authTab, setAuthTab] = useState<'login' | 'register'>('login');
  const [loginId, setLoginId] = useState('');
  const [password, setPassword] = useState('');
  const [regForm, setRegForm] = useState({ first_name: '', last_name: '', login_id: '', email: '', password: '' });
  const [authError, setAuthError] = useState<string | null>(null);

  const [view, setView] = useState<View>('my-tickets');
  const [prevView, setPrevView] = useState<View>('my-tickets');
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null);

  const [tickets, setTickets] = useState<TicketSummary[]>([]);
  const [activeCategories, setActiveCategories] = useState<CategorySummary[]>([]);
  const [notifications, setNotifications] = useState<NotificationSummary[]>([]);
  const [listError, setListError] = useState<string | null>(null);

  // New ticket form (UI-03)
  const [ticketForm, setTicketForm] = useState({ title: '', description: '', category_id: '', location: '' });
  const [ticketFieldsErr, setTicketFieldsErr] = useState<Record<string, string>>({});
  const [ticketError, setTicketError] = useState<string | null>(null);
  const [createdTicket, setCreatedTicket] = useState<{ id: string; code: string } | null>(null);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setBooting(false);
      return;
    }
    api
      .me()
      .then((u) => {
        setUser(u);
        setView(defaultViewFor(u));
      })
      .catch(() => {
        setStoredToken(null);
      })
      .finally(() => setBooting(false));
  }, []);

  async function refreshNotifications() {
    if (!user) return;
    try {
      setNotifications(await api.getNotifications());
    } catch {
      // ignoro nëse sesioni sapo ka përfunduar
    }
  }

  async function loadViewData(targetView: View, activeUser: UserSummary) {
    setListError(null);
    try {
      if (targetView === 'my-tickets') {
        setTickets(await api.getMyTickets());
      } else if (targetView === 'review') {
        setTickets(await api.getReviewTickets());
      } else if (targetView === 'assigned') {
        setTickets(await api.getAssignedTickets());
      } else if (targetView === 'new-ticket') {
        const cats = await api.getActiveCategories();
        setActiveCategories(cats);
      } else if (targetView === 'notifications') {
        setNotifications(await api.getNotifications());
      }
      if (activeUser) {
        setNotifications(await api.getNotifications());
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setStoredToken(null);
        setUser(null);
        setAuthError(err.message);
        return;
      }
      setListError(err instanceof ApiError ? err.message : 'Gabim gjatë leximit të të dhënave.');
    }
  }

  useEffect(() => {
    if (!user || view === 'detail' || view === 'admin' || view === 'stats') {
      if (user) void refreshNotifications();
      return;
    }
    void loadViewData(view, user);
  }, [user, view]);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setAuthError(null);
    try {
      const res = await api.login(loginId, password);
      setStoredToken(res.access_token);
      setUser(res.user);
      setView(defaultViewFor(res.user));
    } catch (err) {
      setAuthError(err instanceof ApiError ? err.message : 'Kyçja dështoi.');
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setAuthError(null);
    try {
      const res = await api.register(regForm);
      setStoredToken(res.access_token);
      setUser(res.user);
      setView(defaultViewFor(res.user));
    } catch (err) {
      setAuthError(err instanceof ApiError ? err.message : 'Regjistrimi dështoi.');
    }
  }

  async function handleLogout() {
    try {
      await api.logout();
    } catch {
      // pastro lokalisht pavarësisht
    }
    setStoredToken(null);
    setUser(null);
    setSelectedTicketId(null);
    setCreatedTicket(null);
    setPassword('');
  }

  async function handleCreateTicket(e: React.FormEvent) {
    e.preventDefault();
    setTicketError(null);
    setTicketFieldsErr({});
    setCreatedTicket(null);
    try {
      const res = await api.createTicket(ticketForm);
      setCreatedTicket({ id: res.id, code: res.code });
      setTicketForm({ title: '', description: '', category_id: '', location: '' });
    } catch (err) {
      if (err instanceof ApiError) {
        setTicketError(err.message);
        if (err.fields) setTicketFieldsErr(err.fields);
      } else {
        setTicketError('Regjistrimi i tiketës dështoi.');
      }
    }
  }

  function openTicket(id: string) {
    setPrevView(view === 'detail' ? prevView : view);
    setSelectedTicketId(id);
    setView('detail');
  }

  if (booting) {
    return <div style={{ padding: 48, textAlign: 'center', color: 'var(--muted)' }}>Duke ngarkuar CRSS...</div>;
  }

  if (!user) {
    return (
      <div className="auth-page">
        <section className="auth-hero">
          <div className="brand-mark">
            <div className="brand-badge">CR</div>
            <div>
              <div className="brand-title">CRSS · FIEK</div>
              <div className="brand-sub">Universiteti i Prishtinës</div>
            </div>
          </div>

          <div className="hero-body">
            <span className="hero-eyebrow">Platformë e pavarur · Faza 3</span>
            <h1>Campus Report & Support System</h1>
            <p>
              Raportoni problemet teknike, laboratorike, infrastrukturore ose administrative në FIEK dhe përcillni çdo tiketë me identifikues unik deri në zgjidhje.
            </p>
            <div className="hero-points">
              <div className="hero-point">
                <strong>01</strong>
                <span>Raportim i thjeshtë në shqip me ruajtje të sigurt të të dhënave dhe historik kronologjik.</span>
              </div>
              <div className="hero-point">
                <strong>02</strong>
                <span>Shqyrtim dhe caktim i qartë nga administrata te personeli teknik përgjegjës.</span>
              </div>
              <div className="hero-point">
                <strong>03</strong>
                <span>Administrim i llogarive, roleve dhe kategorive me konfirmim dhe regjistër auditimi (AuditLog).</span>
              </div>
            </div>
          </div>

          <div className="hero-foot">
            FIEK — Inxhinieria Softuerike 2026–2027 · Pa varësi nga SEMS në versionin fillestar.
          </div>
        </section>

        <section className="auth-panel">
          <div className="auth-card">
            <div className="tabs">
              <button
                className={`tab-btn ${authTab === 'login' ? 'active' : ''}`}
                onClick={() => { setAuthTab('login'); setAuthError(null); }}
              >
                Kyçu
              </button>
              <button
                className={`tab-btn ${authTab === 'register' ? 'active' : ''}`}
                onClick={() => { setAuthTab('register'); setAuthError(null); }}
              >
                Regjistrohu
              </button>
            </div>

            {authError && <div className="alert alert-error" style={{ marginBottom: 14 }}>{authError}</div>}

            {authTab === 'login' ? (
              <form className="stack" onSubmit={(e) => void handleLogin(e)}>
                <div>
                  <h2>Hyrja në platformë (UI-01)</h2>
                  <p className="muted" style={{ marginTop: 4 }}>Përdorni kredencialet tuaja për të vazhduar.</p>
                </div>
                <div>
                  <label htmlFor="login-id">Identifikuesi i hyrjes</label>
                  <input
                    id="login-id"
                    value={loginId}
                    onChange={(e) => setLoginId(e.target.value)}
                    placeholder="p.sh. admin.crss"
                    required
                  />
                </div>
                <div>
                  <label htmlFor="login-pass">Fjalëkalimi</label>
                  <input
                    id="login-pass"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    required
                  />
                </div>
                <button className="btn btn-primary" type="submit" style={{ minHeight: 42 }}>
                  Kyçu në CRSS
                </button>
              </form>
            ) : (
              <form className="stack" onSubmit={(e) => void handleRegister(e)}>
                <div>
                  <h2>Krijo llogari raportuesi</h2>
                  <p className="muted" style={{ marginTop: 4 }}>Regjistrimi publik cakton vetëm rolin Raportues (FR-01).</p>
                </div>
                <div className="row-2">
                  <div>
                    <label>Emri</label>
                    <input value={regForm.first_name} onChange={(e) => setRegForm({ ...regForm, first_name: e.target.value })} required />
                  </div>
                  <div>
                    <label>Mbiemri</label>
                    <input value={regForm.last_name} onChange={(e) => setRegForm({ ...regForm, last_name: e.target.value })} required />
                  </div>
                </div>
                <div>
                  <label>Identifikuesi i hyrjes</label>
                  <input value={regForm.login_id} onChange={(e) => setRegForm({ ...regForm, login_id: e.target.value })} required />
                </div>
                <div>
                  <label>Email (opsional)</label>
                  <input type="email" value={regForm.email} onChange={(e) => setRegForm({ ...regForm, email: e.target.value })} />
                </div>
                <div>
                  <label>Fjalëkalimi (min. 8 karaktere)</label>
                  <input type="password" value={regForm.password} onChange={(e) => setRegForm({ ...regForm, password: e.target.value })} required />
                </div>
                <button className="btn btn-primary" type="submit" style={{ minHeight: 42 }}>
                  Regjistrohu
                </button>
              </form>
            )}

            <div className="demo-box">
              <div className="demo-box-title">Llogari demonstrative fiktive (fjalëkalimi: CrssDemo2026!)</div>
              <div className="demo-grid">
                {DEMO_ACCOUNTS.map((acc) => (
                  <button
                    key={acc.login}
                    type="button"
                    className="demo-btn"
                    onClick={() => {
                      setAuthTab('login');
                      setLoginId(acc.login);
                      setPassword('CrssDemo2026!');
                      setAuthError(null);
                    }}
                  >
                    {acc.label}
                    <span>{acc.sub}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>
      </div>
    );
  }

  const unreadCount = notifications.filter((n) => !n.is_read).length;
  const needsReassignCount = view === 'review' ? tickets.filter((t) => t.needs_reassignment).length : 0;

  const titles: Record<View, { title: string; sub: string }> = {
    'my-tickets': { title: 'Tiketat e mia', sub: 'UI-02 · Paraqitja dhe përcjellja e raportimeve personale (FR-10–FR-12)' },
    'new-ticket': { title: 'Raporto problem të ri', sub: 'UI-03 · Formulari i raportimit (FR-05–FR-09)' },
    review: { title: 'Shqyrtimi dhe caktimi', sub: 'UI-05 · Administrata e tiketave (FR-13–FR-16)' },
    assigned: { title: 'Tiketat e mia të caktuara', sub: 'UI-09 · Personeli teknik (FR-17–FR-21)' },
    notifications: { title: 'Njoftimet', sub: 'UI-07 · Përditësimet e platformës (FR-23–FR-26)' },
    stats: { title: 'Statistikat', sub: 'UI-08 · Përmbledhjet sipas statusit, kategorisë dhe periudhës' },
    admin: { title: 'Administrimi i platformës', sub: 'UI-06 · Llogaritë, rolet, kategoritë dhe regjistri i auditimit' },
    detail: { title: 'Detajet e tiketës', sub: 'UI-04 · Historiku, komunikimi dhe veprimet e autorizuara' },
  };

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand-mark" style={{ padding: '0 6px' }}>
          <div className="brand-badge">CR</div>
          <div>
            <div className="brand-title">CRSS · FIEK</div>
            <div className="brand-sub">Versioni bazë 0.5</div>
          </div>
        </div>

        <nav className="stack">
          {user.permissions.includes('TICKET_VIEW_OWN') && (
            <div>
              <div className="nav-section">Raportuesi</div>
              <div className="nav-list">
                <button className={`nav-item ${view === 'my-tickets' ? 'active' : ''}`} onClick={() => setView('my-tickets')}>
                  <span>Tiketat e mia</span>
                </button>
                <button className={`nav-item ${view === 'new-ticket' ? 'active' : ''}`} onClick={() => setView('new-ticket')}>
                  <span>+ Raportim i ri</span>
                </button>
              </div>
            </div>
          )}

          {user.permissions.includes('TICKET_REVIEW') && (
            <div>
              <div className="nav-section">Administrata</div>
              <div className="nav-list">
                <button className={`nav-item ${view === 'review' ? 'active' : ''}`} onClick={() => setView('review')}>
                  <span>Shqyrtimi & caktimi</span>
                </button>
                <button className={`nav-item ${view === 'stats' ? 'active' : ''}`} onClick={() => setView('stats')}>
                  <span>Statistikat</span>
                </button>
              </div>
            </div>
          )}

          {user.permissions.includes('TICKET_TREAT') && (
            <div>
              <div className="nav-section">Personeli teknik</div>
              <div className="nav-list">
                <button className={`nav-item ${view === 'assigned' ? 'active' : ''}`} onClick={() => setView('assigned')}>
                  <span>Lista e punës</span>
                </button>
              </div>
            </div>
          )}

          {user.permissions.includes('USER_MANAGE') && (
            <div>
              <div className="nav-section">Platforma (UC4)</div>
              <div className="nav-list">
                <button className={`nav-item ${view === 'admin' ? 'active' : ''}`} onClick={() => setView('admin')}>
                  <span>Administrimi (UI-06)</span>
                </button>
              </div>
            </div>
          )}

          <div>
            <div className="nav-section">Komunikimi</div>
            <div className="nav-list">
              <button className={`nav-item ${view === 'notifications' ? 'active' : ''}`} onClick={() => setView('notifications')}>
                <span>Njoftimet</span>
                {unreadCount > 0 && <span className="nav-pill">{unreadCount}</span>}
              </button>
            </div>
          </div>
        </nav>

        <div className="identity-box">
          <div>
            <div className="identity-name">{user.full_name}</div>
            <div className="identity-meta">
              {user.roles.map((r) => ROLE_LABELS[r]).join(', ')} · {user.login_id}
            </div>
          </div>
          <button className="btn btn-sidebar btn-sm" onClick={() => void handleLogout()}>
            Çkyçu
          </button>
        </div>
      </aside>

      <div className="main-col">
        <header className="topbar">
          <div>
            <h1>{titles[view].title}</h1>
            <div className="topbar-sub">{titles[view].sub}</div>
          </div>
          <div className="actions-inline">
            {user.permissions.includes('TICKET_CREATE') && view !== 'new-ticket' && (
              <button className="btn btn-primary" onClick={() => setView('new-ticket')}>
                + Raporto problem
              </button>
            )}
          </div>
        </header>

        <main className="content">
          {view === 'admin' && <AdminPanel currentUser={user} />}
          {view === 'stats' && <StatsView />}
          {view === 'detail' && selectedTicketId && (
            <TicketDetailView
              ticketId={selectedTicketId}
              currentUser={user}
              onBack={() => setView(prevView)}
            />
          )}

          {view === 'new-ticket' && (
            <div className="card" style={{ maxWidth: 740 }}>
              <div className="card-head">
                <h2>Paraqitja e një problemi (UI-03)</h2>
                <span className="muted">FR-05–FR-09</span>
              </div>

              {createdTicket && (
                <div className="alert alert-success" style={{ marginBottom: 16 }}>
                  Tiketa u regjistrua me sukses me identifikuesin <strong>{createdTicket.code}</strong>!{' '}
                  <button className="ticket-link" onClick={() => openTicket(createdTicket.id)}>
                    Hap detajet e tiketës →
                  </button>
                </div>
              )}

              {ticketError && <div className="alert alert-error" style={{ marginBottom: 14 }}>{ticketError}</div>}

              <form className="stack" onSubmit={(e) => void handleCreateTicket(e)}>
                <div>
                  <label htmlFor="t-title">Titulli përmbledhës *</label>
                  <input
                    id="t-title"
                    aria-invalid={Boolean(ticketFieldsErr.title)}
                    value={ticketForm.title}
                    onChange={(e) => setTicketForm({ ...ticketForm, title: e.target.value })}
                    placeholder="p.sh. Projektori në sallën 204 nuk shfaq figurë"
                  />
                  {ticketFieldsErr.title && <div className="field-error">{ticketFieldsErr.title}</div>}
                </div>

                <div className="row-2">
                  <div>
                    <label htmlFor="t-cat">Kategoria aktive *</label>
                    <select
                      id="t-cat"
                      aria-invalid={Boolean(ticketFieldsErr.category_id)}
                      value={ticketForm.category_id}
                      onChange={(e) => setTicketForm({ ...ticketForm, category_id: e.target.value })}
                    >
                      <option value="">Zgjidhni kategorinë...</option>
                      {activeCategories.map((c) => (
                        <option key={c.id} value={c.id}>{c.name}</option>
                      ))}
                    </select>
                    {ticketFieldsErr.category_id && <div className="field-error">{ticketFieldsErr.category_id}</div>}
                  </div>
                  <div>
                    <label htmlFor="t-loc">Vendndodhja *</label>
                    <input
                      id="t-loc"
                      aria-invalid={Boolean(ticketFieldsErr.location)}
                      value={ticketForm.location}
                      onChange={(e) => setTicketForm({ ...ticketForm, location: e.target.value })}
                      placeholder="p.sh. Salla 204, Kati 2"
                    />
                    {ticketFieldsErr.location && <div className="field-error">{ticketFieldsErr.location}</div>}
                  </div>
                </div>

                <div>
                  <label htmlFor="t-desc">Përshkrimi i problemit *</label>
                  <textarea
                    id="t-desc"
                    aria-invalid={Boolean(ticketFieldsErr.description)}
                    value={ticketForm.description}
                    onChange={(e) => setTicketForm({ ...ticketForm, description: e.target.value })}
                    placeholder="Përshkruani qartë problemin që administrata dhe tekniku ta kuptojnë shpejt..."
                  />
                  {ticketFieldsErr.description && <div className="field-error">{ticketFieldsErr.description}</div>}
                </div>

                <div className="actions-inline">
                  <button className="btn btn-primary" type="submit">Dërgo raportimin</button>
                  <button className="btn" type="button" onClick={() => setView('my-tickets')}>Anulo</button>
                </div>
              </form>
            </div>
          )}

          {(view === 'my-tickets' || view === 'review' || view === 'assigned') && (
            <div className="stack">
              {needsReassignCount > 0 && (
                <div className="alert alert-warn">
                  Janë <strong>{needsReassignCount}</strong> tiketë të pazgjidhura me personel teknik të çaktivizuar. Hapni detajet për t'i ricaktuar (FR-30).
                </div>
              )}
              {listError && <div className="alert alert-error">{listError}</div>}

              <div className="card">
                <div className="card-head">
                  <h2>
                    {view === 'my-tickets'
                      ? 'Raportimet e mia'
                      : view === 'review'
                      ? 'Të gjitha tiketat për shqyrtim'
                      : 'Tiketat që më janë caktuar'}
                  </h2>
                  <span className="muted">{tickets.length} gjithsej</span>
                </div>

                {tickets.length === 0 ? (
                  <div className="alert alert-info">
                    Nuk ka tiketa për të shfaqur në këtë pamje.
                  </div>
                ) : (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Kodi</th>
                          <th>Titulli</th>
                          <th>Kategoria</th>
                          <th>Vendndodhja</th>
                          <th>Prioriteti</th>
                          <th>Statusi</th>
                          <th>Përgjegjësi</th>
                          <th></th>
                        </tr>
                      </thead>
                      <tbody>
                        {tickets.map((t) => (
                          <tr key={t.id}>
                            <td className="mono">{t.code}</td>
                            <td>
                              <button className="ticket-link" onClick={() => openTicket(t.id)}>
                                {t.title}
                              </button>
                              <div className="muted">{new Date(t.created_at).toLocaleDateString('sq-AL')} · {t.reporter_name}</div>
                            </td>
                            <td>
                              {t.category_name}
                              {!t.category_active && <div className="muted">(joaktive)</div>}
                            </td>
                            <td>{t.location}</td>
                            <td>{t.priority_label ?? <span className="muted">—</span>}</td>
                            <td><span className={statusBadgeClass(t.status)}>{t.status_label}</span></td>
                            <td>
                              {t.assignee_name ?? <span className="muted">Pa caktuar</span>}
                              {t.needs_reassignment && (
                                <div style={{ marginTop: 4 }}>
                                  <span className="badge badge-warn">Për ricaktim</span>
                                </div>
                              )}
                            </td>
                            <td>
                              <button className="btn btn-sm" onClick={() => openTicket(t.id)}>Hap</button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}

          {view === 'notifications' && (
            <div className="card stack">
              <div className="card-head">
                <h2>Njoftimet personale (UI-07)</h2>
                <span className="muted">{unreadCount} të palexuara</span>
              </div>
              {notifications.length === 0 ? (
                <div className="alert alert-info">Nuk keni njoftime të reja.</div>
              ) : (
                notifications.map((n) => (
                  <div key={n.id} className={`notif-item ${!n.is_read ? 'unread' : ''}`}>
                    <div>
                      <div className="mono muted">{n.ticket_code} · {new Date(n.created_at).toLocaleString('sq-AL')}</div>
                      <div style={{ marginTop: 3, fontWeight: n.is_read ? 400 : 600 }}>{n.message}</div>
                    </div>
                    <div className="actions-inline">
                      <button className="btn btn-sm" onClick={() => openTicket(n.ticket_id)}>Hap tiketën</button>
                      {!n.is_read && (
                        <button
                          className="btn btn-sm btn-primary"
                          onClick={async () => {
                            await api.markNotificationRead(n.id);
                            await refreshNotifications();
                          }}
                        >
                          Shëno të lexuar
                        </button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
