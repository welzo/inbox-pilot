/**
 * PriorityBadge — small icon shown next to senders/emails with high importance.
 *
 * Displays an amber triangle alert icon.
 * Only renders if show=true.
 */

import { AlertTriangle } from "lucide-react";

export default function PriorityBadge({ show }: { show: boolean }) {
  if (!show) return null;

  return (
    <span
      className="inline-flex items-center text-amber-500"
      title="High priority"
    >
      <AlertTriangle size={16} />
    </span>
  );
}
