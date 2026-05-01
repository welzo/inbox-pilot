/**
 * Hook for the sender detail page.
 *
 * Provides:
 * - Sender info + paginated emails
 * - Bulk action mutations (mark read, delete all)
 * - Undo mutation
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { fetchSenderEmails } from "../api/emails";
import {
  markAllRead,
  deleteAllFromSender,
  undoAction,
  adjustSenderBias,
} from "../api/senders";
import type { BulkActionResponse } from "../types";

/** Fetch sender info + emails */
export function useSenderEmails(
  senderId: string,
  params: { page: number; page_size?: number }
) {
  return useQuery({
    queryKey: ["sender-emails", senderId, params],
    queryFn: () => fetchSenderEmails(senderId, params),
    enabled: !!senderId, // Don't fetch if no senderId
  });
}

/** Mark all emails from sender as read */
export function useMarkAllRead(senderId: string) {
  const queryClient = useQueryClient();

  return useMutation<BulkActionResponse>({
    mutationFn: () => markAllRead(senderId),
    onSuccess: () => {
      // Refresh both the sender detail and the sender list
      queryClient.invalidateQueries({ queryKey: ["sender-emails", senderId] });
      queryClient.invalidateQueries({ queryKey: ["senders"] });
    },
  });
}

/** Delete all emails from sender */
export function useDeleteAll(senderId: string) {
  const queryClient = useQueryClient();

  return useMutation<BulkActionResponse>({
    mutationFn: () => deleteAllFromSender(senderId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["sender-emails", senderId] });
      queryClient.invalidateQueries({ queryKey: ["senders"] });
    },
  });
}

/** Undo a bulk action */
export function useUndo() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (undoToken: string) => undoAction(undoToken),
    onSuccess: () => {
      // Refresh everything after undo
      queryClient.invalidateQueries({ queryKey: ["senders"] });
      queryClient.invalidateQueries({ queryKey: ["sender-emails"] });
    },
  });
}

/** Adjust importance bias for a sender */
export function useAdjustBias(senderId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (direction: "up" | "down") =>
      adjustSenderBias(senderId, direction),
    onSuccess: () => {
      // Refresh sender data and important emails (bias affects ranking)
      queryClient.invalidateQueries({ queryKey: ["sender-emails", senderId] });
      queryClient.invalidateQueries({ queryKey: ["senders"] });
      queryClient.invalidateQueries({ queryKey: ["important-emails"] });
    },
  });
}
