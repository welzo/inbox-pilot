/**
 * SenderDetailPage — shows all emails from a specific sender.
 *
 * Features:
 * - Sender header with name, email, stats
 * - Email table sorted by: high priority -> unread -> newest
 * - Bulk actions: "Mark All Read" and "Delete All"
 * - Confirm dialog before delete
 * - Undo snackbar after bulk actions (30s countdown)
 * - Pagination
 */

import { useState, useCallback } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import {
  ArrowLeft,
  CheckCheck,
  Trash2,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
} from "lucide-react";
import type { Email, EmailActionResponse } from "../types";
import {
  useSenderEmails,
  useMarkAllRead,
  useDeleteAll,
  useUndo,
} from "../hooks/useSenderEmails";
import { useMarkRead, useUndoEmailAction } from "../hooks/useEmailActions";
import PriorityBadge from "../components/PriorityBadge";
import ImportanceActions from "../components/ImportanceActions";
import ConfirmDialog from "../components/ConfirmDialog";
import UndoSnackbar from "../components/UndoSnackbar";

export default function SenderDetailPage() {
  const { senderId } = useParams<{ senderId: string }>();
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const [localReadIds, setLocalReadIds] = useState<Set<string>>(new Set());

  // Dialog and snackbar state
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [undoState, setUndoState] = useState<{
    message: string;
    token: string;
  } | null>(null);

  // Data fetching
  const { data, isLoading, isError } = useSenderEmails(senderId!, { page });
  const markAllReadMutation = useMarkAllRead(senderId!);
  const deleteAllMutation = useDeleteAll(senderId!);
  const undoMutation = useUndo();
  const markReadMutation = useMarkRead();
  const undoEmailMutation = useUndoEmailAction();

  // --- Bulk Action Handlers ---

  const handleMarkAllRead = async () => {
    const result = await markAllReadMutation.mutateAsync();
    if (result.undo_token) {
      setUndoState({
        message: `Marked ${result.updated_count} emails as read`,
        token: result.undo_token,
      });
    }
  };

  const handleDeleteAll = async () => {
    setShowDeleteConfirm(false);
    const result = await deleteAllMutation.mutateAsync();
    if (result.undo_token) {
      setUndoState({
        message: `Deleted ${result.deleted_count} emails`,
        token: result.undo_token,
      });
    }
  };

  const handleUndo = useCallback(
    (token: string) => {
      // Could be a bulk undo or an email-importance undo — check prefix isn't needed
      // since both undo stores use the same Redis key format.
      // Try email undo first; if that returns "expired", it was a bulk token.
      undoEmailMutation.mutate(token, {
        onError: () => undoMutation.mutate(token),
        onSuccess: (res) => {
          if (res.status === "expired") undoMutation.mutate(token);
        },
      });
    },
    [undoMutation, undoEmailMutation]
  );

  const dismissUndo = useCallback(() => {
    setUndoState(null);
  }, []);

  const handleNotImportant = useCallback((response: EmailActionResponse) => {
    if (response.undo_token) {
      setUndoState({ message: "Removed from important", token: response.undo_token });
    }
  }, []);

  // --- Open email in Gmail + mark as read optimistically ---
  const openInGmail = (e: React.MouseEvent, email: Email) => {
    e.stopPropagation();
    const id = email.thread_id || email.gmail_message_id;
    window.open(`https://mail.google.com/mail/u/0/#all/${id}`, "_blank", "noopener,noreferrer");
    if (!email.is_read && !localReadIds.has(email.id)) {
      setLocalReadIds((prev) => new Set(prev).add(email.id));
      markReadMutation.mutate(email.id);
    }
  };

  // --- Strip common prefix from snippets so repeated boilerplate disappears ---
  // Many senders start every email with the same header text (e.g. "View in browser").
  // This computes the shared prefix across all snippets on the page and removes it,
  // leaving only the part that actually differs between emails.
  const dedupeSnippets = (emails: Email[]): Map<string, string> => {
    const result = new Map<string, string>();
    const snippets = emails.map((e) => e.snippet ?? "");

    // Find longest common prefix among all non-empty snippets
    const nonEmpty = snippets.filter(Boolean);
    let prefix = nonEmpty[0] ?? "";
    for (const s of nonEmpty.slice(1)) {
      let i = 0;
      while (i < prefix.length && i < s.length && prefix[i] === s[i]) i++;
      prefix = prefix.slice(0, i);
    }
    // Only strip if it's meaningfully long (>= 15 chars) — short matches are coincidental
    const stripLen = prefix.length >= 15 ? prefix.length : 0;

    for (const email of emails) {
      const raw = email.snippet ?? "";
      result.set(email.id, raw.slice(stripLen).trim());
    }
    return result;
  };

  // --- Format date for display ---
  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr);
    const now = new Date();
    const diffDays = Math.floor(
      (now.getTime() - date.getTime()) / (1000 * 60 * 60 * 24)
    );

    if (diffDays === 0) return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    if (diffDays === 1) return "Yesterday";
    if (diffDays < 7) return date.toLocaleDateString([], { weekday: "short" });
    return date.toLocaleDateString([], { month: "short", day: "numeric" });
  };

  if (isLoading) {
    return <div className="text-center py-12 text-gray-500">Loading emails...</div>;
  }

  if (isError || !data) {
    return (
      <div className="text-center py-12">
        <p className="text-red-600 mb-4">Failed to load emails.</p>
        <Link to="/" className="text-blue-600 hover:underline">Back to senders</Link>
      </div>
    );
  }

  const { sender, emails } = data;

  return (
    <div>
      {/* --- Sender Header --- */}
      <div className="mb-6">
        {/* Back button */}
        <button
          onClick={() => navigate("/")}
          className="flex items-center gap-1 text-sm text-gray-600 hover:text-gray-900 mb-4"
        >
          <ArrowLeft size={16} />
          Back to senders
        </button>

        <div className="flex items-start justify-between">
          {/* Sender info */}
          <div>
            <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
              {sender.display_name || sender.email_address}
              <PriorityBadge show={sender.has_priority} />
            </h1>
            {sender.display_name && (
              <p className="text-gray-500">{sender.email_address}</p>
            )}
            <p className="text-sm text-gray-400 mt-1">
              {sender.total_count} emails
              {sender.unread_count > 0 &&
                ` / ${sender.unread_display} unread`}
            </p>
          </div>

          {/* Bulk action buttons */}
          <div className="flex gap-2">
            <button
              onClick={handleMarkAllRead}
              disabled={markAllReadMutation.isPending || sender.unread_count === 0}
              className="flex items-center gap-2 px-3 py-2 text-sm border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <CheckCheck size={16} />
              Mark All Read
            </button>
            <button
              onClick={() => setShowDeleteConfirm(true)}
              disabled={deleteAllMutation.isPending || sender.total_count === 0}
              className="flex items-center gap-2 px-3 py-2 text-sm text-red-600 border border-red-300 rounded-md hover:bg-red-50 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Trash2 size={16} />
              Delete All
            </button>
          </div>
        </div>
      </div>

      {/* --- Email Table --- */}
      {emails.items.length === 0 ? (
        <div className="text-center py-12 text-gray-500">
          No emails from this sender.
        </div>
      ) : (
        <>
          {(() => {
            // Compute deduped snippets once for the whole page
            const snippetMap = dedupeSnippets(emails.items);
            return (
              <div className="bg-white rounded-lg border border-gray-200 overflow-hidden">
                <table className="w-full table-fixed">
                  <colgroup>
                    <col className="w-16" />  {/* importance actions */}
                    <col className="w-8" />   {/* priority badge */}
                    <col />                    {/* subject + snippet */}
                    <col className="w-28" />  {/* date */}
                    <col className="w-10" />  {/* open link */}
                  </colgroup>
                  <thead>
                    <tr className="bg-gray-50 border-b border-gray-200">
                      <th className="px-2 py-3 w-16" />
                      <th className="px-3 py-3 w-8" />
                      <th className="text-left px-4 py-3 text-xs font-medium text-gray-500 uppercase">
                        Email
                      </th>
                      <th className="text-right px-4 py-3 text-xs font-medium text-gray-500 uppercase">
                        Date
                      </th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {emails.items.map((email) => {
                      const dedupedSnippet = snippetMap.get(email.id) ?? "";
                      const isRead = email.is_read || localReadIds.has(email.id);
                      return (
                        <tr
                          key={email.id}
                          onClick={(e) => openInGmail(e, email)}
                          className={`border-b border-gray-100 cursor-pointer group hover:bg-blue-50 transition-colors ${
                            isRead ? "bg-gray-50" : "bg-white"
                          }`}
                        >
                          {/* Importance actions: star + not-important */}
                          <td className="px-2 text-center align-middle">
                            <ImportanceActions
                              emailId={email.id}
                              isStarred={email.is_starred}
                              onNotImportant={handleNotImportant}
                            />
                          </td>

                          {/* Priority indicator */}
                          <td className="text-center px-3 py-3 align-top pt-4">
                            <PriorityBadge show={email.has_priority} />
                          </td>

                          {/* Subject + deduped snippet (Gmail style) */}
                          <td className="px-4 py-3 overflow-hidden">
                            <p
                              className={`truncate text-sm ${
                                isRead
                                  ? "font-normal text-gray-500"
                                  : "font-semibold text-gray-900"
                              }`}
                            >
                              {email.subject || "(no subject)"}
                            </p>
                            {dedupedSnippet && (
                              <p className="truncate text-xs text-gray-400 mt-0.5">
                                {dedupedSnippet}
                              </p>
                            )}
                          </td>

                          {/* Date */}
                          <td className="text-right px-4 py-3 text-xs text-gray-400 whitespace-nowrap align-top pt-4">
                            {formatDate(email.received_at)}
                          </td>

                          {/* External link icon (appears on hover) */}
                          <td className="pr-3 text-center align-top pt-3">
                            <ExternalLink
                              size={14}
                              className="text-gray-300 group-hover:text-blue-400 transition-colors"
                            />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            );
          })()}


          {/* Pagination */}
          {emails.total_pages > 1 && (
            <div className="flex items-center justify-between mt-4">
              <span className="text-sm text-gray-500">
                Page {emails.page} of {emails.total_pages} ({emails.total}{" "}
                emails)
              </span>
              <div className="flex gap-2">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="flex items-center gap-1 px-3 py-1.5 text-sm border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50"
                >
                  <ChevronLeft size={14} />
                  Prev
                </button>
                <button
                  onClick={() =>
                    setPage((p) => Math.min(emails.total_pages, p + 1))
                  }
                  disabled={page >= emails.total_pages}
                  className="flex items-center gap-1 px-3 py-1.5 text-sm border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50"
                >
                  Next
                  <ChevronRight size={14} />
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {/* --- Confirm Dialog (Delete All) --- */}
      <ConfirmDialog
        open={showDeleteConfirm}
        title="Delete all emails from this sender?"
        message={`This will move ${sender.total_count} emails to Trash in Gmail. You can undo this within 30 seconds.`}
        confirmLabel="Delete All"
        onConfirm={handleDeleteAll}
        onCancel={() => setShowDeleteConfirm(false)}
      />

      {/* --- Undo Snackbar --- */}
      {undoState && (
        <UndoSnackbar
          message={undoState.message}
          undoToken={undoState.token}
          onUndo={handleUndo}
          onDismiss={dismissUndo}
        />
      )}
    </div>
  );
}
