/**
 * ImportanceActions — per-email star (★) and not-important (✕) buttons.
 *
 * ★  = mark important  → star in Gmail, force score >= 0.8, sender bias +0.1
 * ✕  = not important   → cap score at 0.65, sender bias -0.1, shows undo snackbar
 *
 * Filled star shown when email is already starred (is_starred=true) or has
 * high importance (score >= 0.8).
 */

import { Star, X } from "lucide-react";
import { useMarkImportant, useMarkNotImportant } from "../hooks/useEmailActions";
import type { EmailActionResponse } from "../types";

interface ImportanceActionsProps {
  emailId: string;
  isStarred: boolean;
  /** Called after "not important" with the undo token so parent can show snackbar */
  onNotImportant: (response: EmailActionResponse) => void;
}

export default function ImportanceActions({
  emailId,
  isStarred,
  onNotImportant,
}: ImportanceActionsProps) {
  const markImportant = useMarkImportant();
  const markNotImportant = useMarkNotImportant();

  const handleStar = (e: React.MouseEvent) => {
    e.stopPropagation();
    markImportant.mutate(emailId);
  };

  const handleNotImportant = (e: React.MouseEvent) => {
    e.stopPropagation();
    markNotImportant.mutate(emailId, {
      onSuccess: (response) => onNotImportant(response),
    });
  };

  const isPending = markImportant.isPending || markNotImportant.isPending;

  return (
    <div className="flex items-center gap-0.5" onClick={(e) => e.stopPropagation()}>
      {/* Star button */}
      <button
        onClick={handleStar}
        disabled={isPending}
        title="Mark important"
        className="p-1 rounded hover:bg-amber-50 disabled:opacity-40 transition-colors group"
      >
        <Star
          size={14}
          strokeWidth={1.8}
          className={
            isStarred
              ? "fill-amber-400 text-amber-400"
              : "text-gray-300 group-hover:text-amber-400"
          }
        />
      </button>

      {/* Not-important button */}
      <button
        onClick={handleNotImportant}
        disabled={isPending}
        title="Not important"
        className="p-1 rounded hover:bg-gray-100 disabled:opacity-40 transition-colors group"
      >
        <X
          size={12}
          strokeWidth={2}
          className="text-gray-300 group-hover:text-gray-500"
        />
      </button>
    </div>
  );
}
