/**
 * TypeScript types matching the backend Pydantic schemas.
 *
 * Keep these in sync with backend/app/schemas/*.py.
 * In a production app you'd auto-generate these from OpenAPI.
 */

// === User ===
export interface User {
  id: string;
  email: string;
  display_name: string | null;
  body_access_granted: boolean;
}

// === Sender ===
export interface Sender {
  id: string;
  email_address: string;
  display_name: string | null;
  unread_count: number;
  unread_display: string; // "42" or "99+"
  total_count: number;
  has_priority: boolean; // (max_importance_score + importance_bias) >= 0.7
  max_importance_score: number;
  importance_bias: number; // user-adjusted offset, range [-0.3, +0.3]
  last_email_at: string | null;
  has_unsubscribe: boolean;
}

// === Email ===
export interface Email {
  id: string;
  sender_id: string;
  gmail_message_id: string;
  thread_id: string | null;
  subject: string | null;
  snippet: string | null;
  is_read: boolean;
  label_ids: string[];
  importance_score: number | null;
  has_priority: boolean;
  is_starred: boolean;
  received_at: string;
  has_list_unsubscribe: boolean;
}

export interface EmailActionResponse {
  success: boolean;
  undo_token: string | null;
  undo_expires_at: string | null;
}

// === Pagination ===
export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

// === API Responses ===
export type SenderListResponse = PaginatedResponse<Sender>;

export interface SenderWithEmailsResponse {
  sender: Sender;
  emails: PaginatedResponse<Email>;
}

export interface BulkActionResponse {
  updated_count?: number;
  deleted_count?: number;
  undo_token: string | null;
  undo_expires_at: string | null;
}

export interface UndoResponse {
  status: "reverted" | "expired";
  affected_count: number;
}

export interface UnsubscribeInfo {
  has_unsubscribe: boolean;
  unsubscribe_url: string | null;
  source: string | null;
}

export interface SyncResult {
  status: string;
  messages_synced: number;
  senders_found: number;
}

// Progress events streamed by GET /sync/stream
export type SyncPhase =
  | "fetching_ids"
  | "fetching"
  | "saving"
  | "reconciling"
  | "scoring"
  | "finishing"
  | "done"
  | "error";

export type SyncMode = "auto" | "load_more";

export interface SyncProgress {
  phase: SyncPhase;
  done?: number;
  total?: number;
  // present when phase === "done"
  mode?: "initial" | "incremental" | "load_more";
  messages_synced?: number;
  senders_found?: number;
  // present when phase === "error"
  message?: string;
}

export interface SyncStatus {
  has_synced: boolean;
  last_synced_at: string | null;
  oldest_synced_at: string | null;
}
