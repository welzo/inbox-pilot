/**
 * API functions for sender-related endpoints.
 */

import apiClient from "./client";
import type {
  SenderListResponse,
  BulkActionResponse,
  UnsubscribeInfo,
  UndoResponse,
  User,
} from "../types";

/** Grant consent for full email body access */
export async function grantBodyAccessConsent(): Promise<User> {
  const { data } = await apiClient.post("/auth/body-access-consent");
  return data;
}

/** Fetch paginated sender list */
export async function fetchSenders(params: {
  page?: number;
  page_size?: number;
  search?: string;
}): Promise<SenderListResponse> {
  const { data } = await apiClient.get("/senders", { params });
  return data;
}

/** Get unsubscribe info for a sender */
export async function getUnsubscribeInfo(
  senderId: string
): Promise<UnsubscribeInfo> {
  const { data } = await apiClient.get(
    `/senders/${senderId}/unsubscribe-info`
  );
  return data;
}

/** Mark all emails from sender as read */
export async function markAllRead(
  senderId: string
): Promise<BulkActionResponse> {
  const { data } = await apiClient.post(
    `/senders/${senderId}/mark-all-read`
  );
  return data;
}

/** Delete (trash) all emails from sender */
export async function deleteAllFromSender(
  senderId: string
): Promise<BulkActionResponse> {
  const { data } = await apiClient.post(`/senders/${senderId}/delete-all`);
  return data;
}

/** Undo a bulk action */
export async function undoAction(undoToken: string): Promise<UndoResponse> {
  const { data } = await apiClient.post(`/senders/undo/${undoToken}`);
  return data;
}

/** Adjust importance bias for a sender (±0.05 per click, clamped to ±0.3) */
export async function adjustSenderBias(
  senderId: string,
  direction: "up" | "down"
): Promise<{ importance_bias: number }> {
  const { data } = await apiClient.post(`/senders/${senderId}/bias`, {
    direction,
  });
  return data;
}
