/**
 * Hooks for the sender list and sync operations.
 *
 * useSenders       — paginated sender list
 * useSyncStream    — streams sync progress via SSE; accepts mode + maxResults
 * useSyncStatus    — fetches sync state (has_synced, oldest_synced_at, etc.)
 */

import { useState, useCallback, useRef } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchSenders } from "../api/senders";
import type { SyncMode, SyncProgress, SyncStatus } from "../types";

export function useSenders(params: {
  page: number;
  page_size?: number;
  search?: string;
}) {
  return useQuery({
    queryKey: ["senders", params],
    queryFn: () => fetchSenders(params),
    staleTime: 30_000,
  });
}

export function useSyncStatus() {
  return useQuery<SyncStatus>({
    queryKey: ["sync-status"],
    queryFn: async () => {
      const res = await fetch("/api/v1/sync/status", { credentials: "include" });
      if (!res.ok) throw new Error("Failed to fetch sync status");
      return res.json();
    },
    staleTime: 60_000,
  });
}

/**
 * Streams a Gmail sync via SSE.
 *
 * start(mode, maxResults):
 *   mode="auto"      → initial (first run) or incremental (subsequent)
 *   mode="load_more" → fetch older emails before oldest_synced_at
 *   maxResults       → used for initial sync and load_more; ignored for incremental
 */
export function useSyncStream() {
  const queryClient = useQueryClient();
  const [progress, setProgress] = useState<SyncProgress | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const start = useCallback(
    async (mode: SyncMode = "auto", maxResults: number = 1000) => {
      if (isRunning) return;

      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setIsRunning(true);
      setProgress({ phase: "fetching_ids" });

      try {
        const url = `/api/v1/sync/stream?mode=${mode}&max_results=${maxResults}`;
        const response = await fetch(url, {
          credentials: "include",
          signal: controller.signal,
        });

        if (!response.ok || !response.body) {
          throw new Error(`Sync failed: ${response.status}`);
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() ?? "";

          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            try {
              const event: SyncProgress = JSON.parse(line.slice(6));
              setProgress(event);
              if (event.phase === "done") {
                // Refresh sender list and sync status after any successful sync
                queryClient.invalidateQueries({ queryKey: ["senders"] });
                queryClient.invalidateQueries({ queryKey: ["sync-status"] });
              }
            } catch {
              // malformed event — skip
            }
          }
        }
      } catch (err: unknown) {
        if (err instanceof Error && err.name !== "AbortError") {
          setProgress({ phase: "error", message: String(err) });
        }
      } finally {
        setIsRunning(false);
      }
    },
    [isRunning, queryClient]
  );

  return { progress, isRunning, start };
}
