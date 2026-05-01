/**
 * API functions for email-related endpoints.
 */

import apiClient from "./client";
import type {
  SenderWithEmailsResponse,
  PaginatedResponse,
  Email,
  EmailActionResponse,
} from "../types";

/** Fetch emails for a specific sender (sender detail page) */
export async function fetchSenderEmails(
  senderId: string,
  params: { page?: number; page_size?: number }
): Promise<SenderWithEmailsResponse> {
  const { data } = await apiClient.get(`/emails/sender/${senderId}`, {
    params,
  });
  return data;
}

/** Fetch important emails (score + bias >= 0.7) */
export async function fetchImportantEmails(
  limit: number = 200
): Promise<PaginatedResponse<Email>> {
  const { data } = await apiClient.get("/emails/important", {
    params: { limit },
  });
  return data;
}

/** Star an email: force score >= 0.8, add Gmail STAR, bias +0.1 */
export async function markEmailImportant(
  emailId: string
): Promise<EmailActionResponse> {
  const { data } = await apiClient.post(`/emails/${emailId}/mark-important`);
  return data;
}

/** Mark email not important: cap score at 0.65, bias -0.1. Returns undo token. */
export async function markEmailNotImportant(
  emailId: string
): Promise<EmailActionResponse> {
  const { data } = await apiClient.post(
    `/emails/${emailId}/mark-not-important`
  );
  return data;
}

/** Mark a single email as read in Gmail + local DB */
export async function markEmailRead(
  emailId: string
): Promise<EmailActionResponse> {
  const { data } = await apiClient.post(`/emails/${emailId}/mark-read`);
  return data;
}

/** Undo a mark-not-important action */
export async function undoEmailAction(token: string): Promise<{ status: string }> {
  const { data } = await apiClient.post(`/emails/undo/${token}`);
  return data;
}
