import { useEffect, useState } from 'react';
import { api, ApiError } from '../api';
import {
  PRIORITY_OPTIONS,
  type CategorySummary,
  type PriorityCode,
  type TicketDetails,
  type UserSummary,
} from '../types';

interface TicketDetailViewProps {
  ticketId: string;
  currentUser: UserSummary;
  onBack: () => void;
}

const STATUS_ORDER = [
  { code: 'PENDING_REVIEW', label: 'Në pritje të shqyrtimit' },
  { code: 'ASSIGNED', label: 'E caktuar' },
  { code: 'IN_PROGRESS', label: 'Në trajtim' },
  { code: 'RESOLVED', label: 'E zgjidhur' },
];

export function statusBadgeClass(status: string): string {
  switch (status) {
    case 'PENDING_REVIEW': return 'badge badge-pending';
    case 'ASSIGNED': return 'badge badge-assigned';
    case 'IN_PROGRESS': return 'badge badge-progress';
    case 'RESOLVED': return 'badge badge-resolved';
    default: return 'badge badge-role';
  }
}

export function TicketDetailView({ ticketId, currentUser, onBack }: TicketDetailViewProps) {
  const [ticket, setTicket] = useState<TicketDetails | null>(null);
  const [categories, setCategories] = useState<CategorySummary[]>([]);
  const [technicians, setTechnicians] = useState<UserSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [msgText, setMsgText] = useState('');
  const [progressText, setProgressText] = useState('');
  const [resolutionText, setResolutionText] = useState('');
  const [selCategory, setSelCategory] = useState('');
  const [selPriority, setSelPriority] = useState<PriorityCode | ''>('');
  const [selTech, setSelTech] = useState('');

  const canReview = currentUser.permissions.includes('TICKET_REVIEW');
  const isCurrentAssignee = ticket?.assignee_id === currentUser.id && currentUser.permissions.includes('TICKET_TREAT');

  async function load() {
    setError(null);
    try {
      const detail = await api.getTicketDetails(ticketId);
      setTicket(detail);
      setSelCategory(detail.category_id);
      setSelPriority(detail.priority ?? '');
      setSelTech(detail.assignee_id ?? '');
      if (canReview) {
        const [cats, techs] = await Promise.all([api.getActiveCategories(), api.getTechnicians()]);
        setCategories(cats);
        setTechnicians(techs);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Nuk u arrit të hapet tiketa.');
    }
  }

  useEffect(() => {
    void load();
  }, [ticketId]);

  async function handleAction(fn: () => Promise<TicketDetails>, okMsg: string) {
    setError(null);
    setSuccess(null);
    try {
      const updated = await fn();
      setTicket(updated);
      setSuccess(okMsg);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Veprimi dështoi.');
    }
  }

  if (!ticket && !error) return <div className="card muted">Duke ngarkuar detajet e tiketës...</div>;
  if (!ticket) {
    return (
      <div className="stack">
        <button className="btn" style={{ width: 'fit-content' }} onClick={onBack}>← Kthehu</button>
        <div className="alert alert-error">{error}</div>
      </div>
    );
  }

  const currentIdx = STATUS_ORDER.findIndex((s) => s.code === ticket.status);

  return (
    <div className="stack">
      <div className="actions-inline" style={{ justifyContent: 'space-between' }}>
        <button className="btn" onClick={onBack}>← Kthehu te lista</button>
        <span className="muted">UI-04 · Detajet e tiketës ({ticket.code})</span>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {success && <div className="alert alert-success">{success}</div>}
      {ticket.needs_reassignment && (
        <div className="alert alert-warn">
          <strong>Kujdes:</strong> Përgjegjësi aktual ({ticket.assignee_name}) është çaktivizuar. Administrata duhet ta ricaktojë këtë tiketë (FR-30).
        </div>
      )}

      <div className="card stack">
        <div className="card-head" style={{ marginBottom: 4 }}>
          <div>
            <div className="mono muted">{ticket.code}</div>
            <h2 style={{ marginTop: 2 }}>{ticket.title}</h2>
          </div>
          <span className={statusBadgeClass(ticket.status)}>{ticket.status_label}</span>
        </div>

        <div className="status-stepper">
          {STATUS_ORDER.map((step, i) => (
            <div
              key={step.code}
              className={`step-chip ${i < currentIdx ? 'done' : i === currentIdx ? 'current' : ''}`}
            >
              {step.label}
            </div>
          ))}
        </div>

        <div className="meta-grid">
          <div className="meta-item"><small>Raportuesi</small><span>{ticket.reporter_name}</span></div>
          <div className="meta-item">
            <small>Kategoria</small>
            <span>{ticket.category_name} {!ticket.category_active && '(joaktive)'}</span>
          </div>
          <div className="meta-item"><small>Vendndodhja</small><span>{ticket.location}</span></div>
          <div className="meta-item"><small>Prioriteti</small><span>{ticket.priority_label ?? 'I pacaktuar'}</span></div>
          <div className="meta-item"><small>Përgjegjësi aktual</small><span>{ticket.assignee_name ?? 'Pa caktuar'}</span></div>
          <div className="meta-item"><small>Krijuar më</small><span>{new Date(ticket.created_at).toLocaleString('sq-AL')}</span></div>
        </div>

        <div>
          <label>Përshkrimi i problemit</label>
          <p>{ticket.description}</p>
        </div>

        {ticket.resolution_description && (
          <div className="alert alert-success">
            <strong>Përshkrimi i zgjidhjes (FR-20):</strong> {ticket.resolution_description}
          </div>
        )}
      </div>

      <div className="detail-grid">
        <div className="stack">
          <div className="card stack">
            <h3>Komunikimi / Mesazhet (FR-22)</h3>
            {ticket.messages.length === 0 ? (
              <p className="muted">Ende nuk ka mesazhe për këtë tiketë.</p>
            ) : (
              <div className="msg-list">
                {ticket.messages.map((m) => (
                  <div key={m.id} className="msg-item">
                    <div className="msg-head">
                      <strong>{m.author_name}</strong>
                      <span>{new Date(m.created_at).toLocaleString('sq-AL')}</span>
                    </div>
                    <div>{m.content}</div>
                  </div>
                ))}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void handleAction(async () => {
                  const res = await api.sendMessage(ticket.id, msgText);
                  setMsgText('');
                  return res;
                }, 'Mesazhi u dërgua me sukses.');
              }}
              className="stack"
            >
              <textarea
                placeholder="Shkruani mesazh ose kërkesë për sqarim..."
                value={msgText}
                onChange={(e) => setMsgText(e.target.value)}
              />
              <div>
                <button className="btn btn-primary" type="submit">Dërgo mesazhin</button>
              </div>
            </form>
          </div>

          <div className="card stack">
            <h3>Historiku kronologjik (FR-27, FR-28)</h3>
            <div className="timeline">
              {ticket.history.map((h) => (
                <div key={h.id} className="timeline-item">
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                    <strong>{h.actor_name}</strong>
                    <span className="muted">{new Date(h.created_at).toLocaleString('sq-AL')}</span>
                  </div>
                  <div style={{ marginTop: 2 }}>{h.description}</div>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="stack">
          {canReview && ticket.status !== 'RESOLVED' && (
            <div className="card stack">
              <h3>Shqyrtimi dhe caktimi (UI-05)</h3>
              <div>
                <label>Kategoria aktive</label>
                <select value={selCategory} onChange={(e) => setSelCategory(e.target.value)}>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label>Prioriteti</label>
                <select value={selPriority} onChange={(e) => setSelPriority(e.target.value as PriorityCode | '')}>
                  <option value="">Zgjidh prioritetin</option>
                  {PRIORITY_OPTIONS.map((p) => (
                    <option key={p.code} value={p.code}>{p.label}</option>
                  ))}
                </select>
              </div>
              <button
                className="btn"
                onClick={() =>
                  void handleAction(
                    () =>
                      api.updateReview(ticket.id, {
                        category_id: selCategory || undefined,
                        priority: (selPriority || undefined) as PriorityCode | undefined,
                      }),
                    'Kategoria/prioriteti u ruajtën në histori.',
                  )
                }
              >
                Ruaj kategorinë/prioritetin
              </button>

              <hr style={{ border: 0, borderTop: '1px solid var(--line)', margin: '4px 0' }} />

              <div>
                <label>Personeli teknik aktiv</label>
                <select value={selTech} onChange={(e) => setSelTech(e.target.value)}>
                  <option value="">Zgjidh teknikun</option>
                  {technicians.map((t) => (
                    <option key={t.id} value={t.id}>{t.full_name} ({t.login_id})</option>
                  ))}
                </select>
              </div>
              <button
                className="btn btn-primary"
                disabled={!selTech}
                onClick={() =>
                  void handleAction(
                    () => api.assignTicket(ticket.id, selTech),
                    ticket.assignee_id ? 'Tiketa u ricaktua (statusi u ruajt).' : 'Tiketa u caktua me sukses.',
                  )
                }
              >
                {ticket.assignee_id ? 'Ricakto tiketën' : 'Cakto tiketën'}
              </button>
            </div>
          )}

          {isCurrentAssignee && ticket.status !== 'RESOLVED' && (
            <div className="card stack">
              <h3>Trajtimi teknik (UI-09)</h3>
              {ticket.status === 'ASSIGNED' && (
                <button
                  className="btn btn-primary"
                  onClick={() => void handleAction(() => api.startTreatment(ticket.id), 'Trajtimi filloi.')}
                >
                  Fillo trajtimin (→ Në trajtim)
                </button>
              )}
              {ticket.status === 'IN_PROGRESS' && (
                <>
                  <div>
                    <label>Shto përditësim trajtimi (FR-19)</label>
                    <textarea
                      value={progressText}
                      onChange={(e) => setProgressText(e.target.value)}
                      placeholder="Përshkruani veprimet e kryera..."
                    />
                    <button
                      className="btn"
                      style={{ marginTop: 8 }}
                      onClick={() =>
                        void handleAction(async () => {
                          const res = await api.addProgress(ticket.id, progressText);
                          setProgressText('');
                          return res;
                        }, 'Përditësimi u regjistrua.')
                      }
                    >
                      Shto përditësim
                    </button>
                  </div>
                  <hr style={{ border: 0, borderTop: '1px solid var(--line)', margin: '4px 0' }} />
                  <div>
                    <label>Përshkrimi i zgjidhjes (i detyrueshëm — FR-20)</label>
                    <textarea
                      value={resolutionText}
                      onChange={(e) => setResolutionText(e.target.value)}
                      placeholder="Shkruani si u zgjidh problemi..."
                    />
                    <button
                      className="btn btn-teal"
                      style={{ marginTop: 8 }}
                      onClick={() =>
                        void handleAction(
                          () => api.resolveTicket(ticket.id, resolutionText),
                          'Tiketa u shënua «E zgjidhur».',
                        )
                      }
                    >
                      Shëno si «E zgjidhur»
                    </button>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
