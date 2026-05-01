/**
 * Hooks for per-email importance actions.
 *
 * markImportant  — star + force score >= 0.8 + sender bias +0.1
 * markNotImportant — cap score at 0.65 + sender bias -0.1, returns undo token
 * markRead       — called on row click; marks as read in Gmail + local DB
 * undoEmailAction — reverses a mark-not-important within 30 s
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  markEmailImportant,
  markEmailNotImportant,
  markEmailRead,
  undoEmailAction,
} from "../api/emails";
import type { EmailActionResponse } from "../types";

function invalidateAll(queryClient: ReturnType<typeof useQueryClient>) {
  queryClient.invalidateQueries({ queryKey: ["important-emails"] });
  queryClient.invalidateQueries({ queryKey: ["sender-emails"] });
  queryClient.invalidateQueries({ queryKey: ["senders"] });
}

export function useMarkImportant() {
  const queryClient = useQueryClient();
  return useMutation<EmailActionResponse, Error, string>({
    mutationFn: markEmailImportant,
    onSuccess: () => invalidateAll(queryClient),
  });
}

export function useMarkNotImportant() {
  const queryClient = useQueryClient();
  return useMutation<EmailActionResponse, Error, string>({
    mutationFn: markEmailNotImportant,
    onSuccess: () => invalidateAll(queryClient),
  });
}

export function useMarkRead() {
  // No query invalidation — visual change is handled optimistically via localReadIds.
  // The list only updates on manual refresh; emails don't vanish from Unread view on click.
  return useMutation<EmailActionResponse, Error, string>({
    mutationFn: markEmailRead,
  });
}

export function useUndoEmailAction() {
  const queryClient = useQueryClient();
  return useMutation<{ status: string }, Error, string>({
    mutationFn: undoEmailAction,
    onSuccess: () => invalidateAll(queryClient),
  });
}
