/**
 * Authentication hook — checks if the user is logged in.
 *
 * Calls GET /auth/me on mount. If the session cookie is valid,
 * returns the user data. If not, the 401 interceptor redirects to /login.
 */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import apiClient from "../api/client";
import type { User } from "../types";

export function useAuth() {
  const queryClient = useQueryClient();

  const { data: user, isLoading } = useQuery<User>({
    queryKey: ["auth", "me"],
    queryFn: async () => {
      const { data } = await apiClient.get("/auth/me");
      return data;
    },
    retry: false, // Don't retry on 401 — let the interceptor handle it
    staleTime: 5 * 60 * 1000, // Consider auth fresh for 5 minutes
  });

  const logout = async () => {
    await apiClient.post("/auth/logout");
    queryClient.clear();
    window.location.href = "/login";
  };

  // Force-refresh the user object (e.g. after granting body access consent)
  const refreshUser = async () => {
    await queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
  };

  return {
    user: user ?? null,
    isLoading,
    isAuthenticated: !!user,
    logout,
    refreshUser,
  };
}
