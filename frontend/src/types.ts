export type RoleCode = 'REPORTER' | 'STAFF' | 'TECHNICIAN' | 'ADMIN';
export type TicketStatus = 'PENDING_REVIEW' | 'ASSIGNED' | 'IN_PROGRESS' | 'RESOLVED';
export type PriorityCode = 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT';

export interface UserSummary {
  id: string;
  login_id: string;
  first_name: string;
  last_name: string;
  full_name: string;
  email: string | null;
  is_active: boolean;
  roles: RoleCode[];
  permissions: string[];
  unresolved_assigned_count: number;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: UserSummary;
}

export interface RoleSummary {
  id: string;
  code: RoleCode;
  name: string;
  description: string;
  permissions: string[];
}

export interface CategorySummary {
  id: string;
  name: string;
  description: string;
  is_active: boolean;
  ticket_count: number;
  created_at: string;
}

export interface TicketSummary {
  id: string;
  code: string;
  title: string;
  location: string;
  category_id: string;
  category_name: string;
  category_active: boolean;
  reporter_id: string;
  reporter_name: string;
  priority: PriorityCode | null;
  priority_label: string | null;
  status: TicketStatus;
  status_label: string;
  assignee_id: string | null;
  assignee_name: string | null;
  assignee_active: boolean | null;
  needs_reassignment: boolean;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface AssignmentSummary {
  id: string;
  assignee_id: string;
  assignee_name: string;
  assignee_active: boolean;
  assigned_by_id: string;
  assigned_by_name: string;
  assigned_at: string;
  ended_at: string | null;
}

export interface MessageSummary {
  id: string;
  ticket_id: string;
  author_id: string;
  author_name: string;
  content: string;
  created_at: string;
}

export interface HistorySummary {
  id: string;
  ticket_id: string;
  actor_id: string;
  actor_name: string;
  action: string;
  field_name: string | null;
  old_value: string | null;
  new_value: string | null;
  description: string;
  created_at: string;
}

export interface TicketDetails extends TicketSummary {
  description: string;
  resolution_description: string | null;
  assignments: AssignmentSummary[];
  messages: MessageSummary[];
  history: HistorySummary[];
}

export interface NotificationSummary {
  id: string;
  ticket_id: string;
  ticket_code: string;
  event_type: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface AuditLogSummary {
  id: string;
  actor_id: string;
  actor_name: string;
  entity_type: string;
  entity_id: string;
  action: string;
  old_value: string | null;
  new_value: string | null;
  description: string;
  created_at: string;
}

export interface DeactivationResult {
  user: UserSummary;
  revoked_sessions: number;
  unresolved_ticket_ids: string[];
  unresolved_ticket_codes: string[];
  warning: string | null;
}

export interface StatBucket {
  key: string;
  label: string;
  count: number;
  is_active: boolean;
}

export interface StatsResponse {
  start_date: string;
  end_date: string;
  total: number;
  by_status: StatBucket[];
  by_category: StatBucket[];
  message: string | null;
}

export const ROLE_LABELS: Record<RoleCode, string> = {
  REPORTER: 'Raportues',
  STAFF: 'Administratë',
  TECHNICIAN: 'Personel teknik',
  ADMIN: 'Administrator',
};

export const PRIORITY_OPTIONS: { code: PriorityCode; label: string }[] = [
  { code: 'LOW', label: 'I ulët' },
  { code: 'MEDIUM', label: 'Mesatar' },
  { code: 'HIGH', label: 'I lartë' },
  { code: 'URGENT', label: 'Urgjent' },
];
