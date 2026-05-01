/**
 * Axios HTTP client — shared across all API modules.
 *
 * Key configuration:
 * - baseURL: "/api/v1" — Vite's proxy forwards this to the backend
 * - withCredentials: true — sends the httpOnly session cookie with every request
 * - 401 interceptor: redirects to /login if the session expires
 */

import axios from "axios";

const apiClient = axios.create({
  baseURL: "/api/v1",
  withCredentials: true, // Required for httpOnly cookie authentication
  headers: {
    "Content-Type": "application/json",
  },
});

// Response interceptor: auto-redirect to login on 401 (session expired)
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Only redirect if we're not already on the login page
      if (window.location.pathname !== "/login") {
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

export default apiClient;
