/**
 * BodyAccessConsentDialog — shown before the app reads a full email body.
 *
 * Explains exactly what will be accessed and why, then lets the user
 * confirm or cancel.  On confirm, consent is saved server-side so future
 * syncs can use body content for better importance scoring.
 */

import { useState } from "react";
import { ShieldCheck, X } from "lucide-react";

interface Props {
  onConfirm: () => Promise<void>;
  onCancel: () => void;
}

export default function BodyAccessConsentDialog({ onConfirm, onCancel }: Props) {
  const [loading, setLoading] = useState(false);

  const handleConfirm = async () => {
    setLoading(true);
    try {
      await onConfirm();
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6">
        {/* Header */}
        <div className="flex items-start justify-between mb-4">
          <div className="flex items-center gap-2">
            <ShieldCheck size={20} className="text-blue-500 shrink-0 mt-0.5" />
            <h2 className="text-base font-semibold text-gray-900">
              Allow email body access?
            </h2>
          </div>
          <button onClick={onCancel} className="text-gray-400 hover:text-gray-600">
            <X size={18} />
          </button>
        </div>

        {/* Explanation */}
        <div className="text-sm text-gray-600 space-y-3 mb-6">
          <p>
            To find the unsubscribe link, we need to read the <strong>full
            content</strong> of the most recent email from this sender.
          </p>
          <p>
            If you confirm, this also enables <strong>richer importance
            scoring</strong> for future syncs — email bodies are read temporarily
            during sync and are never stored in our database.
          </p>
          <div className="bg-gray-50 rounded-lg p-3 text-xs text-gray-500 space-y-1">
            <p>✓ Body content is only read, never stored</p>
            <p>✓ Only used for unsubscribe detection &amp; importance scoring</p>
            <p>✓ You can revoke this permission any time</p>
          </div>
        </div>

        {/* Actions */}
        <div className="flex gap-2 justify-end">
          <button
            onClick={onCancel}
            className="px-4 py-2 text-sm text-gray-600 border border-gray-300 rounded-md hover:bg-gray-50"
          >
            Cancel
          </button>
          <button
            onClick={handleConfirm}
            disabled={loading}
            className="px-4 py-2 text-sm bg-blue-600 text-white rounded-md hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? "Saving…" : "Allow access"}
          </button>
        </div>
      </div>
    </div>
  );
}
