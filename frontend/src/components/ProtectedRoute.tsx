/**
 * ProtectedRoute — wraps routes that require authentication.
 *
 * If the user is not authenticated, redirects to /login.
 * Shows a loading spinner while checking auth status.
 *
 * Usage (in App.tsx):
 *   <Route element={<ProtectedRoute />}>
 *     <Route path="/" element={<SenderListPage />} />
 *   </Route>
 */

import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";

export default function ProtectedRoute() {
  const { isAuthenticated, isLoading } = useAuth();

  // Show loading while checking auth
  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-screen">
        <div className="text-gray-500">Loading...</div>
      </div>
    );
  }

  // Not authenticated → redirect to login
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  // Authenticated → render child routes
  return <Outlet />;
}
