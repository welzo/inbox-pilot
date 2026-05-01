/**
 * UnreadBadge — shows unread email count as a blue pill.
 *
 * Displays the unread_display string ("42" or "99+").
 * Hidden when count is "0".
 */

export default function UnreadBadge({ display }: { display: string }) {
  if (display === "0") return null;

  return (
    <span className="inline-flex items-center justify-center px-2 py-0.5 text-xs font-medium bg-blue-100 text-blue-800 rounded-full min-w-[28px]">
      {display}
    </span>
  );
}
