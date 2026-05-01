/**
 * ImportantEmailsPage — emails with adjusted score >= 0.7.
 *
 * Column order: [actions] [score] [subject+snippet] [date] [open-link]
 * - actions: star (★) and not-important (✕)
 * - Clicking a row opens in Gmail AND marks as read
 * - "Not important" shows an undo snackbar
 */

import { useCallback, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { fetchImportantEmails } from "../api/emails";
import ImportanceActions from "../components/ImportanceActions";
import UndoSnackbar from "../components/UndoSnackbar";
import { useMarkRead, useUndoEmailAction } from "../hooks/useEmailActions";
import type { Email, EmailActionResponse } from "../types";

export default function ImportantEmailsPage() {
  const [showUnreadOnly, setShowUnreadOnly] = useState(true);
  const [localReadIds, setLocalReadIds] = useState<Set<string>>(new Set());
  const [undoState, setUndoState] = useState<{
    message: string;
    token: string;
  } | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["important-emails"],
    queryFn: () => fetchImportantEmails(200),
    staleTime: 30_000,
  });

  const markRead = useMarkRead();
  const undoMutation = useUndoEmailAction();

  const emails = data?.items ?? [];
  const filteredEmails = showUnreadOnly ? emails.filter((e) => !e.is_read) : emails;

  const handleRowClick = (email: Email) => {
    const id = email.thread_id || email.gmail_message_id;
    window.open(`https://mail.google.com/mail/u/0/#all/${id}`, "_blank", "noopener,noreferrer");
    if (!email.is_read && !localReadIds.has(email.id)) {
      setLocalReadIds((prev) => new Set(prev).add(email.id));
      markRead.mutate(email.id);
    }
  };

  const handleNotImportant = useCallback((response: EmailActionResponse) => {
    if (response.undo_token) {
      setUndoState({ message: "Removed from important", token: response.undo_token });
    }
  }, []);

  const handleUndo = useCallback((token: string) => {
    undoMutation.mutate(token);
  }, [undoMutation]);

  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr);
    const now = new Date();
    const diffDays = Math.floor((now.getTime() - date.getTime()) / (1000 * 60 * 60 * 24));
    if (diffDays === 0) return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    if (diffDays === 1) return "Yesterday";
    if (diffDays < 7) return date.toLocaleDateString([], { weekday: "short" });
    return date.toLocaleDateString([], { month: "short", day: "numeric" });
  };

  const ScorePill = ({ score }: { score: number | null }) => {
    if (score === null) return <span className="text-xs text-gray-300">—</span>;
    const pct = Math.round(score * 100);
    const colour =
      pct >= 80 ? "bg-red-100 text-red-700" :
      pct >= 70 ? "bg-amber-100 text-amber-700" :
                  "bg-gray-100 text-gray-500";
    return (
      <span className={`inline-block text-xs font-semibold px-1.5 py-0.5 rounded ${colour}`}>
        {pct}%
      </span>
    );
  };

  if (isLoading) return <div className="text-center py-12 text-gray-500">Loading…</div>;

  if (isError) {
    return (
      <div className="text-center py-12 text-red-600">
        Failed to load. Try syncing your inbox first.
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <h1 className="text-2xl font-bold text-gray-900">Important Emails</h1>
        <div className="flex rounded-md border border-gray-200 overflow-hidden text-sm">
          <button
            onClick={() => setShowUnreadOnly(true)}
            className={`px-3 py-1.5 ${showUnreadOnly ? "bg-blue-600 text-white font-medium" : "bg-white text-gray-500 hover:bg-gray-50"}`}
          >
            Unread
          </button>
          <button
            onClick={() => setShowUnreadOnly(false)}
            className={`px-3 py-1.5 border-l border-gray-200 ${!showUnreadOnly ? "bg-blue-600 text-white font-medium" : "bg-white text-gray-500 hover:bg-gray-50"}`}
          >
            All
          </button>
        </div>
      </div>
      <p className="text-sm text-gray-400 mb-6">
        Emails with importance score ≥ 70%.
      </p>

      {data && filteredEmails.length === 0 && (
        <div className="text-center py-12 text-gray-500">
          {emails.length === 0
            ? `No important emails yet — click "Sync Inbox" to get started.`
            : "No unread important emails."}
        </div>
      )}

      {data && filteredEmails.length > 0 && (
        <div className="bg-white rounded-lg border border-gray-200 overflow-hidden">
          <table className="w-full table-fixed">
            <colgroup>
              <col className="w-16" /> {/* actions */}
              <col className="w-14" /> {/* score */}
              <col />                  {/* subject + snippet */}
              <col className="w-28" />{/* date */}
              <col className="w-10" />{/* open link */}
            </colgroup>
            <thead>
              <tr className="bg-gray-50 border-b border-gray-200">
                <th />
                <th className="text-center px-3 py-3 text-xs font-medium text-gray-500 uppercase">
                  Score
                </th>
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
              {filteredEmails.map((email) => {
                const isRead = email.is_read || localReadIds.has(email.id);
                return (
                <tr
                  key={email.id}
                  onClick={() => handleRowClick(email)}
                  className={`border-b border-gray-100 cursor-pointer group hover:bg-blue-50 transition-colors ${
                    isRead ? "bg-gray-50" : "bg-white"
                  }`}
                >
                  {/* Actions: star + not-important */}
                  <td className="px-2 text-center align-middle">
                    <ImportanceActions
                      emailId={email.id}
                      isStarred={email.is_starred}
                      onNotImportant={handleNotImportant}
                    />
                  </td>

                  {/* Score */}
                  <td className="text-center px-3 py-3 align-top pt-4">
                    <ScorePill score={email.importance_score} />
                  </td>

                  {/* Subject + snippet */}
                  <td className="px-4 py-3 overflow-hidden">
                    <p className={`truncate text-sm ${
                      isRead ? "font-normal text-gray-500" : "font-semibold text-gray-900"
                    }`}>
                      {email.subject || "(no subject)"}
                    </p>
                    {email.snippet && (
                      <p className="truncate text-xs text-gray-400 mt-0.5">{email.snippet}</p>
                    )}
                  </td>

                  {/* Date */}
                  <td className="text-right px-4 py-3 text-xs text-gray-400 whitespace-nowrap align-top pt-4">
                    {formatDate(email.received_at)}
                  </td>

                  {/* Open in Gmail icon */}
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
      )}

      {undoState && (
        <UndoSnackbar
          message={undoState.message}
          undoToken={undoState.token}
          onUndo={handleUndo}
          onDismiss={() => setUndoState(null)}
        />
      )}
    </div>
  );
}
