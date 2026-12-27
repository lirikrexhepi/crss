import type {
  AuditLogSummary,
  AuthResponse,
  CategorySummary,
  DeactivationResult,
  NotificationSummary,
  PriorityCode,
  RoleCode,
  RoleSummary,
  StatsResponse,
  TicketDetails,
  TicketSummary,
  UserSummary,
} from './types';

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000/api';
const TOKEN_KEY = 'crss_access_token';

export class ApiError extends Error {
  status: number;
  fields?: Record<string, string>;

  constructor(message: string, status: number, fields?: Record<string, string>) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

export function getStoredToken(): string | null {
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    window.localStorage.setItem(TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) ?? {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!response.ok) {
    let message = 'Ndodhi një gabim gjatë komunikimit me serverin.';
    let fields: Record<string, string> | undefined;
    try {
      const body = await response.json();
      if (typeof body.detail === 'string') {
        message = body.detail;
      } else if (body.detail && typeof body.detail === 'object') {
        message = body.detail.message ?? message;
        fields = body.detail.fields;
      }
    } catch {
      // ruaj mesazhin e paracaktuar në shqip
    }
    throw new ApiError(message, response.status, fields);
  }
  return (await response.json()) as T;
}

export const api = {
  login: (login_id: string, password: string) =>
    request<AuthResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ login_id, password }),
    }),
  register: (payload: {
    first_name: string;
    last_name: string;
    login_id: string;
    email?: string;
    password: string;
  }) =>
    request<AuthResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  logout: () => request<{ message: string }>('/auth/logout', { method: 'POST' }),
  me: () => request<UserSummary>('/auth/me'),

  getActiveCategories: () => request<CategorySummary[]>('/categories/active'),
  createTicket: (payload: {
    title: string;
    description: string;
    category_id: string;
    location: string;
  }) =>
    request<TicketDetails>('/tickets', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getMyTickets: () => request<TicketSummary[]>('/tickets/my'),
  getPendingTickets: () => request<TicketSummary[]>('/tickets/pending'),
  getReviewTickets: () => request<TicketSummary[]>('/tickets/review'),
  getAssignedTickets: () => request<TicketSummary[]>('/tickets/assigned'),
  getTechnicians: () => request<UserSummary[]>('/technicians'),
  getTicketDetails: (id: string) => request<TicketDetails>(`/tickets/${id}`),
  updateReview: (id: string, payload: { category_id?: string; priority?: PriorityCode }) =>
    request<TicketDetails>(`/tickets/${id}/review`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  assignTicket: (id: string, technician_id: string) =>
    request<TicketDetails>(`/tickets/${id}/assign`, {
      method: 'POST',
      body: JSON.stringify({ technician_id }),
    }),
  startTreatment: (id: string) =>
    request<TicketDetails>(`/tickets/${id}/start`, { method: 'POST' }),
  addProgress: (id: string, description: string) =>
    request<TicketDetails>(`/tickets/${id}/progress`, {
      method: 'POST',
      body: JSON.stringify({ description }),
    }),
  sendMessage: (id: string, content: string) =>
    request<TicketDetails>(`/tickets/${id}/messages`, {
      method: 'POST',
      body: JSON.stringify({ content }),
    }),
  resolveTicket: (id: string, resolution_description: string) =>
    request<TicketDetails>(`/tickets/${id}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ resolution_description }),
    }),

  getNotifications: () => request<NotificationSummary[]>('/notifications'),
  markNotificationRead: (id: string) =>
    request<NotificationSummary>(`/notifications/${id}/read`, { method: 'POST' }),

  // Admin / UC4
  getAdminRoles: () => request<RoleSummary[]>('/admin/roles'),
  getAdminUsers: () => request<UserSummary[]>('/admin/users'),
  updateUser: (
    id: string,
    payload: { login_id?: string; first_name?: string; last_name?: string; email?: string },
  ) =>
    request<UserSummary>(`/admin/users/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  assignUserRoles: (id: string, role_codes: RoleCode[]) =>
    request<UserSummary>(`/admin/users/${id}/roles`, {
      method: 'PUT',
      body: JSON.stringify({ role_codes }),
    }),
  setUserStatus: (id: string, is_active: boolean, confirmed: boolean) =>
    request<DeactivationResult>(`/admin/users/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active, confirmed }),
    }),
  getAdminCategories: () => request<CategorySummary[]>('/admin/categories'),
  createCategory: (payload: { name: string; description: string }) =>
    request<CategorySummary>('/admin/categories', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateCategory: (id: string, payload: { name?: string; description?: string }) =>
    request<CategorySummary>(`/admin/categories/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deactivateCategory: (id: string, confirmed: boolean) =>
    request<CategorySummary>(`/admin/categories/${id}/deactivate`, {
      method: 'POST',
      body: JSON.stringify({ confirmed }),
    }),
  getAuditLogs: () => request<AuditLogSummary[]>('/admin/audit-logs'),

  // Stats / UC5
  getStats: (start_date: string, end_date: string) =>
    request<StatsResponse>(
      `/stats?start_date=${encodeURIComponent(start_date)}&end_date=${encodeURIComponent(end_date)}`,
    ),
};
