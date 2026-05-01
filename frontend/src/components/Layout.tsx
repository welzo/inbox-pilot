/**
 * Layout — shared shell for all authenticated pages.
 *
 * Provides:
 * - Top navigation bar
 * - Sync button with real-time progress bar + ETA
 * - <Outlet /> for page content
 */

import { useEffect, useRef, useState, useCallback } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { RefreshCw, Mail, Star, ChevronDown } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { useSyncStream, useSyncStatus } from "../hooks/useSenders";
import type { SyncProgress } from "../types";

// ── Progress bar helpers ──────────────────────────────────────────────────────

function phaseLabel(p: SyncProgress): string {
  switch (p.phase) {
    case "fetching_ids":  return "Fetching email list…";
    case "fetching":      return `Downloading metadata… (${p.done ?? 0} / ${p.total ?? "?"})`;
    case "saving":        return `Saving to database… (${p.done ?? 0} / ${p.total ?? "?"})`;
    case "reconciling":   return "Reconciling recent labels…";
    case "scoring":       return p.done != null
      ? `Scoring importance… (${p.done} / ${p.total ?? "?"})`
      : "Scoring importance…";
    case "finishing":     return "Updating sender stats…";
    case "done": {
      const modeLabel = p.mode === "incremental" ? "incremental sync"
                      : p.mode === "load_more"   ? "load more"
                      : "initial sync";
      return `Done (${modeLabel}) — ${p.messages_synced} new emails`;
    }
    case "error":         return `Error: ${p.message}`;
  }
}

/**
 * Map all phases to a single monotonically-increasing 0–100 value.
 *
 * Fetching metadata is the bottleneck (network I/O), so it gets the lion's
 * share of the bar (5→88%).  Everything after that is fast local work.
 *
 * Budget:  fetching_ids 0-5 | fetching 5-88 | saving 88-94 |
 *          scoring 94-97   | finishing 97-99 | done 100
 */
function progressPct(p: SyncProgress): number {
  switch (p.phase) {
    case "fetching_ids": return 3;
    case "fetching": {
      const done = p.done ?? 0;
      const total = p.total ?? 1;
      return Math.round(5 + (done / total) * 83); // 5-88
    }
    case "saving": {
      const done = p.done ?? 0;
      const total = p.total ?? 1;
      return Math.round(88 + (done / total) * 6); // 88-94
    }
    case "scoring": {
      const done = p.done ?? 0;
      const total = p.total ?? 1;
      return Math.round(94 + (done / total) * 5); // 94-99
    }
    case "finishing": return 98;
    case "done":      return 100;
    case "error":     return 100;
  }
}

// ── ETA tracker ───────────────────────────────────────────────────────────────

function useEta(progress: SyncProgress | null): string {
  // Track when we first saw each phase so we can compute rate
  const startRef = useRef<{ phase: string; time: number; done: number } | null>(null);
  const [eta, setEta] = useState("");

  useEffect(() => {
    if (!progress) { setEta(""); return; }

    const { phase, done, total } = progress;

    if (phase !== "fetching" && phase !== "saving" && phase !== "scoring") {
      setEta("");
      startRef.current = null;
      return;
    }

    if (done == null || total == null || total === 0) return;

    const now = Date.now();

    // Reset tracker when phase changes
    if (!startRef.current || startRef.current.phase !== phase) {
      startRef.current = { phase, time: now, done };
      setEta("");
      return;
    }

    const elapsed = (now - startRef.current.time) / 1000; // seconds
    const processed = done - startRef.current.done;
    if (processed <= 0 || elapsed < 1) return;

    const rate = processed / elapsed; // items per second
    const remaining = total - done;
    const secs = Math.round(remaining / rate);

    if (secs < 5)  { setEta(""); return; }
    if (secs < 60) { setEta(`~${secs}s left`); return; }
    setEta(`~${Math.ceil(secs / 60)}m left`);
  }, [progress]);

  return eta;
}

// ── Component ─────────────────────────────────────────────────────────────────

const SYNC_LIMITS = [500, 1000, 2000, 3000] as const;
type SyncLimit = typeof SYNC_LIMITS[number];

export default function Layout() {
  const { user, logout } = useAuth();
  const { progress, isRunning, start } = useSyncStream();
  const { data: syncStatus } = useSyncStatus();
  const location = useLocation();
  const eta = useEta(progress);
  const [syncLimit, setSyncLimit] = useState<SyncLimit>(1000);

  const pct = progress ? progressPct(progress) : 0;
  const isDone = progress?.phase === "done";
  const isError = progress?.phase === "error";

  return (
    <div className="min-h-screen bg-gray-50">
      {/* ── Top Navigation ── */}
      <nav className="bg-white border-b border-gray-200 px-4 py-3">
        <div className="max-w-6xl mx-auto flex items-center justify-between">
          {/* Left */}
          <div className="flex items-center gap-6">
            <Link to="/" className="text-xl font-bold text-gray-900">
              Inbox Pilot
            </Link>
            <div className="flex items-center gap-4 text-sm">
              <Link
                to="/"
                className={`flex items-center gap-1 ${
                  location.pathname === "/"
                    ? "text-blue-600 font-medium"
                    : "text-gray-600 hover:text-gray-900"
                }`}
              >
                <Mail size={16} />
                Senders
              </Link>
              <Link
                to="/important"
                className={`flex items-center gap-1 ${
                  location.pathname === "/important"
                    ? "text-blue-600 font-medium"
                    : "text-gray-600 hover:text-gray-900"
                }`}
              >
                <Star size={16} />
                Important
              </Link>
            </div>
          </div>

          {/* Right */}
          <div className="flex items-center gap-4">
            {/* Sync controls */}
            <div className="flex items-center gap-2">
              {/* Count selector — applies to initial sync and load more */}
              <select
                value={syncLimit}
                onChange={(e) => setSyncLimit(Number(e.target.value) as SyncLimit)}
                disabled={isRunning}
                className="px-2 py-1.5 text-sm bg-white text-gray-700 border border-gray-300 rounded-md focus:outline-none disabled:opacity-50 cursor-pointer"
                title="Max emails for initial sync or load more"
              >
                {SYNC_LIMITS.map((n) => (
                  <option key={n} value={n}>{n.toLocaleString()}</option>
                ))}
              </select>

              {/* Sync button — auto mode */}
              <button
                onClick={() => start("auto", syncLimit)}
                disabled={isRunning}
                className="flex items-center gap-2 px-3 py-1.5 text-sm bg-blue-600 text-white rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
                title={syncStatus?.has_synced ? "Fetch new emails since last sync" : "Initial sync"}
              >
                <RefreshCw size={14} className={isRunning ? "animate-spin" : ""} />
                {isRunning
                  ? "Syncing…"
                  : syncStatus?.has_synced
                  ? "Sync"
                  : "Initial Sync"}
              </button>

              {/* Load More — only shown after first sync */}
              {syncStatus?.has_synced && (
                <button
                  onClick={() => start("load_more", syncLimit)}
                  disabled={isRunning}
                  className="flex items-center gap-1 px-3 py-1.5 text-sm text-gray-600 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
                  title="Fetch older emails"
                >
                  <ChevronDown size={14} />
                  Load More
                </button>
              )}
            </div>

            {isDone && (
              <span className="text-xs text-green-600">
                +{progress!.messages_synced ?? 0} emails
                {progress!.mode === "incremental" ? " (incremental)" : ""}
              </span>
            )}
            {isError && (
              <span className="text-xs text-red-600">Sync failed</span>
            )}

            {user && <span className="text-sm text-gray-600">{user.email}</span>}
            <button
              onClick={logout}
              className="text-sm text-gray-500 hover:text-gray-700"
            >
              Logout
            </button>
          </div>
        </div>

        {/* ── Progress bar (visible while syncing) ── */}
        {isRunning && progress && (
          <div className="max-w-6xl mx-auto mt-2">
            {/* Track */}
            <div className="h-1.5 bg-gray-100 rounded-full overflow-hidden">
              <div
                className="h-full bg-blue-500 rounded-full transition-all duration-500"
                style={{ width: `${pct ?? 0}%` }}
              />
            </div>

            {/* Label + ETA */}
            <div className="flex justify-between items-center mt-1">
              <span className="text-xs text-gray-500">{phaseLabel(progress)}</span>
              {eta && <span className="text-xs text-gray-400">{eta}</span>}
            </div>
          </div>
        )}
      </nav>

      {/* ── Page Content ── */}
      <main className="max-w-6xl mx-auto px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}
