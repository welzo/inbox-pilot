/**
 * Root application component.
 *
 * Sets up:
 * 1. TanStack Query provider (for server-state caching)
 * 2. React Router (for page navigation)
 * 3. Route definitions with protected routes
 */

import { BrowserRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import Layout from "./components/Layout";
import ProtectedRoute from "./components/ProtectedRoute";
import LoginPage from "./pages/LoginPage";
import SenderListPage from "./pages/SenderListPage";
import SenderDetailPage from "./pages/SenderDetailPage";
import ImportantEmailsPage from "./pages/ImportantEmailsPage";

// Create a single QueryClient instance for the entire app.
// retry: 1 avoids aggressive retries on transient failures.
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          {/* Public route — no auth required */}
          <Route path="/login" element={<LoginPage />} />

          {/* Protected routes — require authentication */}
          <Route element={<ProtectedRoute />}>
            <Route element={<Layout />}>
              <Route path="/" element={<SenderListPage />} />
              <Route path="/senders/:senderId" element={<SenderDetailPage />} />
              <Route path="/important" element={<ImportantEmailsPage />} />
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
