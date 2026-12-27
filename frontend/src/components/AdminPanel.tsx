import React, { useEffect, useState } from 'react';
import { api, ApiError } from '../api';
import {
  ROLE_LABELS,
  type AuditLogSummary,
  type CategorySummary,
  type RoleCode,
  type UserSummary,
} from '../types';

type AdminTab = 'users' | 'categories' | 'audit';

interface AdminPanelProps {
  currentUser: UserSummary;
}

const ALL_ROLES: RoleCode[] = ['REPORTER', 'STAFF', 'TECHNICIAN', 'ADMIN'];

export function AdminPanel({ currentUser }: AdminPanelProps) {
  const [tab, setTab] = useState<AdminTab>('users');
  const [users, setUsers] = useState<UserSummary[]>([]);
  const [categories, setCategories] = useState<CategorySummary[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error' | 'warn'; text: string } | null>(null);

  // User edit modal
  const [editingUser, setEditingUser] = useState<UserSummary | null>(null);
  const [userForm, setUserForm] = useState({ login_id: '', first_name: '', last_name: '', email: '' });

  // Role modal
  const [roleTarget, setRoleTarget] = useState<UserSummary | null>(null);
  const [selectedRoles, setSelectedRoles] = useState<RoleCode[]>([]);

  // Category create/edit
  const [newCatName, setNewCatName] = useState('');
  const [newCatDesc, setNewCatDesc] = useState('');
  const [editingCat, setEditingCat] = useState<CategorySummary | null>(null);
  const [catForm, setCatForm] = useState({ name: '', description: '' });

  // NFR-08 mandatory confirmation modal
  const [confirmDeactUser, setConfirmDeactUser] = useState<UserSummary | null>(null);
  const [confirmDeactCat, setConfirmDeactCat] = useState<CategorySummary | null>(null);

  async function loadAll() {
    setLoading(true);
    try {
      const [u, c, a] = await Promise.all([
        api.getAdminUsers(),
        api.getAdminCategories(),
        api.getAuditLogs(),
      ]);
      setUsers(u);
      setCategories(c);
      setAuditLogs(a);
    } catch (err) {
      setFeedback({ type: 'error', text: err instanceof ApiError ? err.message : 'Gabim gjatë ngarkimit.' });
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  async function handleSaveUser(e: React.FormEvent) {
    e.preventDefault();
    if (!editingUser) return;
    setFeedback(null);
    try {
      await api.updateUser(editingUser.id, userForm);
      setEditingUser(null);
      setFeedback({ type: 'success', text: 'Të dhënat e llogarisë u përditësuan dhe u regjistruan në AuditLog.' });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err instanceof ApiError ? err.message : 'Gabim gjatë ruajtjes.' });
    }
  }

  async function handleSaveRoles(e: React.FormEvent) {
    e.preventDefault();
    if (!roleTarget) return;
    setFeedback(null);
    try {
      await api.assignUserRoles(roleTarget.id, selectedRoles);
      setRoleTarget(null);
      setFeedback({
        type: 'success',
        text: 'Rolet u përditësuan. Ndryshimi zbatohet menjëherë edhe për sesionet ekzistuese (FR-31).',
      });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err instanceof ApiError ? err.message : 'Gabim gjatë ndryshimit të roleve.' });
    }
  }

  async function handleConfirmUserDeactivation() {
    if (!confirmDeactUser) return;
    setFeedback(null);
    try {
      const res = await api.setUserStatus(confirmDeactUser.id, false, true);
      setConfirmDeactUser(null);
      if (res.warning) {
        setFeedback({ type: 'warn', text: `Llogaria u çaktivizua. ${res.warning}` });
      } else {
        setFeedback({ type: 'success', text: 'Llogaria u çaktivizua dhe sesionet aktive u ndërprenë.' });
      }
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err instanceof ApiError ? err.message : 'Gabim gjatë çaktivizimit.' });
      setConfirmDeactUser(null);
    }
  }

  async function handleActivateUser(u: UserSummary) {
    setFeedback(null);
    try {
      await api.setUserStatus(u.id, true, true);
      setFeedback({ type: 'success', text: `Llogaria «${u.login_id}» u riaktivizua.` });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err instanceof ApiError ? err.message : 'Gabim gjatë aktivizimit.' });
    }
  }

  async function handleCreateCategory(e: React.FormEvent) {
    e.preventDefault();
    setFeedback(null);
    try {
      await api.createCategory({ name: newCatName, description: newCatDesc });
      setNewCatName('');
      setNewCatDesc('');
      setFeedback({ type: 'success', text: 'Kategoria e re u krijua dhe u regjistrua në AuditLog.' });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err instanceof ApiError ? err.message : 'Gabim gjatë krijimit.' });
    }
  }

  async function handleUpdateCategory(e: React.FormEvent) {
    e.preventDefault();
    if (!editingCat) return;
    setFeedback(null);
    try {
      await api.updateCategory(editingCat.id, catForm);
      setEditingCat(null);
      setFeedback({ type: 'success', text: 'Kategoria u përditësua dhe u regjistrua në AuditLog.' });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err instanceof ApiError ? err.message : 'Gabim gjatë përditësimit.' });
    }
  }

  async function handleConfirmCatDeactivation() {
    if (!confirmDeactCat) return;
    setFeedback(null);
    try {
      await api.deactivateCategory(confirmDeactCat.id, true);
      setConfirmDeactCat(null);
      setFeedback({
        type: 'success',
        text: 'Kategoria u çaktivizua. Tiketat ekzistuese, historiku dhe statistikat ruhen (FR-33).',
      });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err instanceof ApiError ? err.message : 'Gabim gjatë çaktivizimit.' });
      setConfirmDeactCat(null);
    }
  }

  function toggleRole(code: RoleCode) {
    setSelectedRoles((prev) =>
      prev.includes(code) ? prev.filter((r) => r !== code) : [...prev, code],
    );
  }

  const activeUsersCount = users.filter((u) => u.is_active).length;
  const activeCatsCount = categories.filter((c) => c.is_active).length;

  return (
    <div className="stack">
      <div className="kpi-grid">
        <div className="kpi">
          <div className="kpi-label">Llogari aktive</div>
          <div className="kpi-val">{activeUsersCount}</div>
          <div className="muted">nga {users.length} gjithsej</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Kategori aktive</div>
          <div className="kpi-val">{activeCatsCount}</div>
          <div className="muted">nga {categories.length} gjithsej</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Veprime auditimi</div>
          <div className="kpi-val">{auditLogs.length}</div>
          <div className="muted">të pandryshueshme (FR-34)</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Ndarja e roleve</div>
          <div className="kpi-val">RBAC</div>
          <div className="muted">Admin ≠ trajtim tiketash</div>
        </div>
      </div>

      {feedback && (
        <div className={`alert alert-${feedback.type}`}>{feedback.text}</div>
      )}

      <div className="card">
        <div className="card-head">
          <div className="tabs" style={{ marginBottom: 0 }}>
            <button
              className={`tab-btn ${tab === 'users' ? 'active' : ''}`}
              onClick={() => setTab('users')}
            >
              Llogaritë & Rolet ({users.length})
            </button>
            <button
              className={`tab-btn ${tab === 'categories' ? 'active' : ''}`}
              onClick={() => setTab('categories')}
            >
              Kategoritë ({categories.length})
            </button>
            <button
              className={`tab-btn ${tab === 'audit' ? 'active' : ''}`}
              onClick={() => setTab('audit')}
            >
              Regjistri i auditimit ({auditLogs.length})
            </button>
          </div>
          <span className="muted">UI-06 · SC-04 / UC4 (FR-29–FR-34, NFR-08)</span>
        </div>

        {loading ? (
          <p className="muted">Duke ngarkuar të dhënat administrative...</p>
        ) : tab === 'users' ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Përdoruesi</th>
                  <th>Identifikuesi</th>
                  <th>Rolet</th>
                  <th>Gjendja</th>
                  <th>Tiketa të pazgjidhura</th>
                  <th>Veprimet</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <strong>{u.full_name}</strong>
                      <div className="muted">{u.email ?? '—'}</div>
                    </td>
                    <td className="mono">{u.login_id}</td>
                    <td>
                      <div className="actions-inline">
                        {u.roles.map((r) => (
                          <span key={r} className="badge badge-role">
                            {ROLE_LABELS[r]}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td>
                      <span className={`badge ${u.is_active ? 'badge-resolved' : 'badge-inactive'}`}>
                        {u.is_active ? 'Aktive' : 'Joaktive'}
                      </span>
                    </td>
                    <td>
                      {u.unresolved_assigned_count > 0 ? (
                        <span className={`badge ${!u.is_active ? 'badge-warn' : 'badge-assigned'}`}>
                          {u.unresolved_assigned_count} {!u.is_active ? '· për ricaktim' : 'aktive'}
                        </span>
                      ) : (
                        <span className="muted">0</span>
                      )}
                    </td>
                    <td>
                      <div className="actions-inline">
                        <button
                          className="btn btn-sm"
                          onClick={() => {
                            setEditingUser(u);
                            setUserForm({
                              login_id: u.login_id,
                              first_name: u.first_name,
                              last_name: u.last_name,
                              email: u.email ?? '',
                            });
                          }}
                        >
                          Përditëso
                        </button>
                        <button
                          className="btn btn-sm"
                          onClick={() => {
                            setRoleTarget(u);
                            setSelectedRoles(u.roles);
                          }}
                        >
                          Rolet
                        </button>
                        {u.is_active ? (
                          <button
                            className="btn btn-sm btn-danger-outline"
                            disabled={u.id === currentUser.id}
                            onClick={() => setConfirmDeactUser(u)}
                          >
                            Çaktivizo
                          </button>
                        ) : (
                          <button
                            className="btn btn-sm btn-teal"
                            onClick={() => void handleActivateUser(u)}
                          >
                            Aktivizo
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : tab === 'categories' ? (
          <div className="stack">
            <form onSubmit={(e) => void handleCreateCategory(e)} className="card" style={{ background: '#f8fafd' }}>
              <h3 style={{ marginBottom: 10 }}>Krijo kategori të re (FR-32)</h3>
              <div className="row-2">
                <div>
                  <label htmlFor="new-cat-name">Emërtimi</label>
                  <input
                    id="new-cat-name"
                    value={newCatName}
                    onChange={(e) => setNewCatName(e.target.value)}
                    placeholder="p.sh. Rrjeti Wi-Fi"
                  />
                </div>
                <div>
                  <label htmlFor="new-cat-desc">Përshkrimi</label>
                  <input
                    id="new-cat-desc"
                    value={newCatDesc}
                    onChange={(e) => setNewCatDesc(e.target.value)}
                    placeholder="Lloji i problemeve që përfshin kategoria"
                  />
                </div>
              </div>
              <div style={{ marginTop: 12 }}>
                <button className="btn btn-primary" type="submit">
                  Shto kategorinë
                </button>
              </div>
            </form>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Emërtimi</th>
                    <th>Përshkrimi</th>
                    <th>Tiketa</th>
                    <th>Gjendja</th>
                    <th>Veprimet</th>
                  </tr>
                </thead>
                <tbody>
                  {categories.map((c) => (
                    <tr key={c.id}>
                      <td><strong>{c.name}</strong></td>
                      <td className="muted">{c.description || '—'}</td>
                      <td>{c.ticket_count}</td>
                      <td>
                        <span className={`badge ${c.is_active ? 'badge-resolved' : 'badge-inactive'}`}>
                          {c.is_active ? 'Aktive' : 'Joaktive'}
                        </span>
                      </td>
                      <td>
                        <div className="actions-inline">
                          <button
                            className="btn btn-sm"
                            onClick={() => {
                              setEditingCat(c);
                              setCatForm({ name: c.name, description: c.description });
                            }}
                          >
                            Ndrysho
                          </button>
                          {c.is_active && (
                            <button
                              className="btn btn-sm btn-danger-outline"
                              onClick={() => setConfirmDeactCat(c)}
                            >
                              Çaktivizo
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Koha</th>
                  <th>Administratori</th>
                  <th>Objekti</th>
                  <th>Veprimi</th>
                  <th>Përshkrimi</th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="mono">{new Date(log.created_at).toLocaleString('sq-AL')}</td>
                    <td><strong>{log.actor_name}</strong></td>
                    <td><span className="badge badge-role">{log.entity_type}</span></td>
                    <td className="mono">{log.action}</td>
                    <td>
                      <div>{log.description}</div>
                      {(log.old_value || log.new_value) && (
                        <div className="muted mono" style={{ marginTop: 2 }}>
                          {log.old_value ?? '∅'} → {log.new_value ?? '∅'}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Modal: Edit User (DS4_KO1) */}
      {editingUser && (
        <div className="modal-backdrop">
          <form className="modal-card" onSubmit={(e) => void handleSaveUser(e)}>
            <h2>Përditëso llogarinë</h2>
            <p className="muted">Fjalëkalimet nuk shfaqen dhe nuk modifikohen këtu (FR-29).</p>
            <div>
              <label>Identifikuesi unik (login_id)</label>
              <input
                value={userForm.login_id}
                onChange={(e) => setUserForm({ ...userForm, login_id: e.target.value })}
              />
            </div>
            <div className="row-2">
              <div>
                <label>Emri</label>
                <input
                  value={userForm.first_name}
                  onChange={(e) => setUserForm({ ...userForm, first_name: e.target.value })}
                />
              </div>
              <div>
                <label>Mbiemri</label>
                <input
                  value={userForm.last_name}
                  onChange={(e) => setUserForm({ ...userForm, last_name: e.target.value })}
                />
              </div>
            </div>
            <div>
              <label>Email</label>
              <input
                value={userForm.email}
                onChange={(e) => setUserForm({ ...userForm, email: e.target.value })}
              />
            </div>
            <div className="actions-inline" style={{ justifyContent: 'flex-end' }}>
              <button type="button" className="btn" onClick={() => setEditingUser(null)}>Anulo</button>
              <button type="submit" className="btn btn-primary">Ruaj ndryshimet</button>
            </div>
          </form>
        </div>
      )}

      {/* Modal: Assign Roles (DS4_KO2) */}
      {roleTarget && (
        <div className="modal-backdrop">
          <form className="modal-card" onSubmit={(e) => void handleSaveRoles(e)}>
            <h2>Cakto rolet — {roleTarget.full_name}</h2>
            <p className="muted">Ndryshimi zbatohet edhe për kërkesat pasuese të sesionit ekzistues (FR-31).</p>
            <div className="role-checks">
              {ALL_ROLES.map((code) => (
                <label key={code} className="role-check-row">
                  <input
                    type="checkbox"
                    checked={selectedRoles.includes(code)}
                    onChange={() => toggleRole(code)}
                  />
                  <span>
                    <strong>{ROLE_LABELS[code]}</strong>
                    <span className="muted" style={{ display: 'block' }}>{code}</span>
                  </span>
                </label>
              ))}
            </div>
            <div className="actions-inline" style={{ justifyContent: 'flex-end' }}>
              <button type="button" className="btn" onClick={() => setRoleTarget(null)}>Anulo</button>
              <button type="submit" className="btn btn-primary">Ruaj rolet</button>
            </div>
          </form>
        </div>
      )}

      {/* Modal: Confirm User Deactivation (DS4_KO3 / NFR-08) */}
      {confirmDeactUser && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <h2>Konfirmo çaktivizimin e llogarisë</h2>
            <div className="alert alert-warn">
              Jeni i sigurt që dëshironi të çaktivizoni llogarinë <strong>{confirmDeactUser.full_name}</strong> ({confirmDeactUser.login_id})?
              <br />
              Sesionet aktive do të ndërpriten menjëherë. Tiketat dhe historiku ekzistues <strong>nuk fshihen</strong>.
              {confirmDeactUser.unresolved_assigned_count > 0 && (
                <>
                  <br />
                  <br />
                  <strong>Kujdes:</strong> Kjo llogari ka <strong>{confirmDeactUser.unresolved_assigned_count}</strong> tiketë të pazgjidhura që do të shënohen për ricaktim nga administrata.
                </>
              )}
            </div>
            <div className="actions-inline" style={{ justifyContent: 'flex-end' }}>
              <button className="btn" onClick={() => setConfirmDeactUser(null)}>Anulo</button>
              <button className="btn btn-danger" onClick={() => void handleConfirmUserDeactivation()}>
                Po, çaktivizo llogarinë
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Edit Category (DS4_KO5) */}
      {editingCat && (
        <div className="modal-backdrop">
          <form className="modal-card" onSubmit={(e) => void handleUpdateCategory(e)}>
            <h2>Ndrysho kategorinë</h2>
            <div>
              <label>Emërtimi</label>
              <input
                value={catForm.name}
                onChange={(e) => setCatForm({ ...catForm, name: e.target.value })}
              />
            </div>
            <div>
              <label>Përshkrimi</label>
              <textarea
                value={catForm.description}
                onChange={(e) => setCatForm({ ...catForm, description: e.target.value })}
              />
            </div>
            <div className="actions-inline" style={{ justifyContent: 'flex-end' }}>
              <button type="button" className="btn" onClick={() => setEditingCat(null)}>Anulo</button>
              <button type="submit" className="btn btn-primary">Ruaj</button>
            </div>
          </form>
        </div>
      )}

      {/* Modal: Confirm Category Deactivation (DS4_KO6 / NFR-08) */}
      {confirmDeactCat && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <h2>Konfirmo çaktivizimin e kategorisë</h2>
            <div className="alert alert-warn">
              Jeni i sigurt që dëshironi të çaktivizoni kategorinë <strong>«{confirmDeactCat.name}»</strong>?
              <br />
              Ajo nuk do të shfaqet për raportime të reja, por {confirmDeactCat.ticket_count} tiketat ekzistuese, historiku dhe statistikat ruhen plotësisht.
            </div>
            <div className="actions-inline" style={{ justifyContent: 'flex-end' }}>
              <button className="btn" onClick={() => setConfirmDeactCat(null)}>Anulo</button>
              <button className="btn btn-danger" onClick={() => void handleConfirmCatDeactivation()}>
                Po, çaktivizo kategorinë
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
