/**
 * UndoSnackbar — fixed-bottom notification bar shown after bulk actions.
 *
 * Features:
 * - Shows a message (e.g., "Marked 42 emails as read")
 * - "Undo" button that reverses the action
 * - 30-second countdown timer
 * - Auto-dismisses when the timer reaches 0
 *
 * Props:
 *   message:    what happened (e.g., "Deleted 156 emails")
 *   undoToken:  token from the bulk action response
 *   onUndo:     callback to trigger the undo
 *   onDismiss:  callback to hide the snackbar
 */

import { useEffect, useState } from "react";
import { Undo2 } from "lucide-react";

interface UndoSnackbarProps {
  message: string;
  undoToken: string;
  onUndo: (token: string) => void;
  onDismiss: () => void;
}

export default function UndoSnackbar({
  message,
  undoToken,
  onUndo,
  onDismiss,
}: UndoSnackbarProps) {
  // Countdown from 30 seconds
  const [secondsLeft, setSecondsLeft] = useState(30);

  useEffect(() => {
    // Tick down every second
    const interval = setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          clearInterval(interval);
          onDismiss(); // Auto-dismiss when time runs out
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(interval);
  }, [onDismiss]);

  const handleUndo = () => {
    onUndo(undoToken);
    onDismiss();
  };

  return (
    <div className="fixed bottom-4 left-1/2 -translate-x-1/2 z-50">
      <div className="flex items-center gap-4 px-4 py-3 bg-gray-800 text-white rounded-lg shadow-lg">
        {/* Message */}
        <span className="text-sm">{message}</span>

        {/* Countdown */}
        <span className="text-xs text-gray-400">{secondsLeft}s</span>

        {/* Undo button */}
        <button
          onClick={handleUndo}
          className="flex items-center gap-1 px-3 py-1 text-sm font-medium text-blue-400 hover:text-blue-300 bg-gray-700 rounded"
        >
          <Undo2 size={14} />
          Undo
        </button>

        {/* Dismiss button */}
        <button
          onClick={onDismiss}
          className="text-gray-400 hover:text-gray-300 text-sm"
        >
          Dismiss
        </button>
      </div>
    </div>
  );
}
