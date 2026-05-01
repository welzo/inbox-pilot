/**
 * SenderListPage — the primary view of the application.
 *
 * Shows all email senders in a table sorted by unread count (descending).
 * Each row shows:
 *   - Sender name + email
 *   - Unread badge (blue pill)
 *   - Priority badge (amber icon if importance >= 0.7)
 *   - Total email count
 *   - Unsubscribe button (if available)
 *
 * Clicking a sender row navigates to the sender detail page.
 */

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search, ExternalLink, ChevronLeft, ChevronRight } from "lucide-react";
import { useSenders } from "../hooks/useSenders";
import { useAuth } from "../hooks/useAuth";
import { getUnsubscribeInfo, grantBodyAccessConsent } from "../api/senders";
import PriorityBadge from "../components/PriorityBadge";
import UnreadBadge from "../components/UnreadBadge";
import BodyAccessConsentDialog from "../components/BodyAccessConsentDialog";

export default function SenderListPage() {
  const navigate = useNavigate();
  const { user, refreshUser } = useAuth();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");

  // Pending unsubscribe sender — set while waiting for consent
  const [pendingUnsubSenderId, setPendingUnsubSenderId] = useState<string | null>(null);

  // Fetch sender list
  const { data, isLoading, isError } = useSenders({
    page,
    page_size: 50,
    search: search || undefined,
  });

  // Debounced search: update on Enter or after typing stops
  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setSearch(searchInput);
    setPage(1);
  };

  // Open unsubscribe URL after we have confirmed body access
  const openUnsubscribe = async (senderId: string) => {
    try {
      const info = await getUnsubscribeInfo(senderId);
      if (info.unsubscribe_url) {
        window.open(info.unsubscribe_url, "_blank", "noopener,noreferrer");
      } else if (info.has_unsubscribe) {
        alert("Unsubscribe link found but it's a mailto: address — check the email directly.");
      } else {
        alert("No unsubscribe link found in this sender's emails.");
      }
    } catch {
      alert("Could not fetch unsubscribe info.");
    }
  };

  // Handle unsubscribe click
  const handleUnsubscribe = (e: React.MouseEvent, senderId: string) => {
    e.stopPropagation();
    if (user?.body_access_granted) {
      // Consent already given — go straight to body scan
      openUnsubscribe(senderId);
    } else {
      // Show consent dialog first
      setPendingUnsubSenderId(senderId);
    }
  };

  // User confirmed consent in the dialog
  const handleConsentConfirm = async () => {
    await grantBodyAccessConsent();
    await refreshUser(); // Update user state so we don't show the dialog again
    if (pendingUnsubSenderId) {
      setPendingUnsubSenderId(null);
      await openUnsubscribe(pendingUnsubSenderId);
    }
  };

  return (
    <div>
      {/* Consent dialog — shown before first body scan */}
      {pendingUnsubSenderId && (
        <BodyAccessConsentDialog
          onConfirm={handleConsentConfirm}
          onCancel={() => setPendingUnsubSenderId(null)}
        />
      )}

      {/* Page header + search */}
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Senders</h1>

        {/* Search bar */}
        <form onSubmit={handleSearchSubmit} className="flex gap-2">
          <div className="relative">
            <Search
              size={16}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"
            />
            <input
              type="text"
              placeholder="Search senders..."
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              className="pl-9 pr-4 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent w-64"
            />
          </div>
          <button
            type="submit"
            className="px-3 py-2 text-sm bg-gray-100 text-gray-700 rounded-md hover:bg-gray-200"
          >
            Search
          </button>
        </form>
      </div>

      {/* Loading state */}
      {isLoading && (
        <div className="text-center py-12 text-gray-500">
          Loading senders...
        </div>
      )}

      {/* Error state */}
      {isError && (
        <div className="text-center py-12 text-red-600">
          Failed to load senders. Please try syncing your inbox first.
        </div>
      )}

      {/* Empty state */}
      {data && data.items.length === 0 && (
        <div className="text-center py-12 text-gray-500">
          <p className="text-lg mb-2">No senders found</p>
          <p className="text-sm">
            Click "Sync Inbox" in the top bar to fetch your emails.
          </p>
        </div>
      )}

      {/* Sender table */}
      {data && data.items.length > 0 && (
        <>
          <div className="bg-white rounded-lg border border-gray-200 overflow-hidden">
            <table className="w-full">
              <thead>
                <tr className="bg-gray-50 border-b border-gray-200">
                  <th className="text-left px-4 py-3 text-xs font-medium text-gray-500 uppercase">
                    Sender
                  </th>
                  <th className="text-center px-4 py-3 text-xs font-medium text-gray-500 uppercase w-24">
                    Unread
                  </th>
                  <th className="text-center px-4 py-3 text-xs font-medium text-gray-500 uppercase w-20">
                    Priority
                  </th>
                  <th className="text-center px-4 py-3 text-xs font-medium text-gray-500 uppercase w-20">
                    Total
                  </th>
                  <th className="text-center px-4 py-3 text-xs font-medium text-gray-500 uppercase w-32">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((sender) => (
                  <tr
                    key={sender.id}
                    onClick={() => navigate(`/senders/${sender.id}`)}
                    className="border-b border-gray-100 hover:bg-blue-50 cursor-pointer transition-colors"
                  >
                    {/* Sender name + email */}
                    <td className="px-4 py-3">
                      <div className="font-medium text-gray-900">
                        {sender.display_name || sender.email_address}
                      </div>
                      {sender.display_name && (
                        <div className="text-sm text-gray-500">
                          {sender.email_address}
                        </div>
                      )}
                    </td>

                    {/* Unread badge */}
                    <td className="text-center px-4 py-3">
                      <UnreadBadge display={sender.unread_display} />
                    </td>

                    {/* Priority badge */}
                    <td className="text-center px-4 py-3">
                      <PriorityBadge show={sender.has_priority} />
                    </td>

                    {/* Total count */}
                    <td className="text-center px-4 py-3 text-sm text-gray-500">
                      {sender.total_count}
                    </td>

                    {/* Actions */}
                    <td className="text-center px-4 py-3">
                      {sender.has_unsubscribe && (
                        <button
                          onClick={(e) => handleUnsubscribe(e, sender.id)}
                          className="inline-flex items-center gap-1 px-2 py-1 text-xs text-gray-600 bg-gray-100 rounded hover:bg-gray-200"
                          title="Find unsubscribe link"
                        >
                          <ExternalLink size={12} />
                          Unsub
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {data.total_pages > 1 && (
            <div className="flex items-center justify-between mt-4">
              <span className="text-sm text-gray-500">
                Page {data.page} of {data.total_pages} ({data.total} senders)
              </span>
              <div className="flex gap-2">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="flex items-center gap-1 px-3 py-1.5 text-sm border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <ChevronLeft size={14} />
                  Prev
                </button>
                <button
                  onClick={() =>
                    setPage((p) => Math.min(data.total_pages, p + 1))
                  }
                  disabled={page >= data.total_pages}
                  className="flex items-center gap-1 px-3 py-1.5 text-sm border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  Next
                  <ChevronRight size={14} />
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
