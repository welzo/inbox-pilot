/**
 * BiasButtons — ↑/↓ controls for adjusting sender importance bias.
 *
 * Each click shifts the sender's bias by ±0.05 (clamped server-side to ±0.3).
 * Shows current bias as a faint indicator when non-zero.
 */

import { ChevronUp, ChevronDown } from "lucide-react";
import { useAdjustBias } from "../hooks/useSenderEmails";

interface BiasButtonsProps {
  senderId: string;
  /** Current bias value — used to show visual hint when non-zero */
  bias?: number;
  /** Extra class for the wrapper div */
  className?: string;
}

export default function BiasButtons({ senderId, bias = 0, className = "" }: BiasButtonsProps) {
  const { mutate, isPending } = useAdjustBias(senderId);

  const handleClick = (e: React.MouseEvent, direction: "up" | "down") => {
    e.stopPropagation(); // don't trigger row click / Gmail open
    mutate(direction);
  };

  const biasColour =
    bias > 0 ? "text-green-500" :
    bias < 0 ? "text-red-400" :
               "text-gray-300";

  return (
    <div
      className={`flex flex-col items-center gap-0 ${className}`}
      title={bias !== 0 ? `Sender bias: ${bias > 0 ? "+" : ""}${Math.round(bias * 100)}%` : "Adjust importance"}
    >
      <button
        onClick={(e) => handleClick(e, "up")}
        disabled={isPending || bias >= 0.3}
        className={`p-0.5 rounded hover:bg-gray-100 disabled:opacity-30 transition-colors ${biasColour}`}
        aria-label="More important"
      >
        <ChevronUp size={14} strokeWidth={2.5} />
      </button>
      <button
        onClick={(e) => handleClick(e, "down")}
        disabled={isPending || bias <= -0.3}
        className={`p-0.5 rounded hover:bg-gray-100 disabled:opacity-30 transition-colors ${biasColour}`}
        aria-label="Less important"
      >
        <ChevronDown size={14} strokeWidth={2.5} />
      </button>
    </div>
  );
}
