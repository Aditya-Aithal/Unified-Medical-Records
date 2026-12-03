import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export default function ProtectedRoute({ children, allowedRoles }) {
  const { user, token, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-light-background">
        <div className="flex flex-col items-center gap-gutter-sm">
          <span className="material-symbols-outlined text-[32px] text-light-primary animate-spin">
            progress_activity
          </span>
          <span className="font-body text-body-md text-light-on-surface-variant">Loading session...</span>
        </div>
      </div>
    );
  }

  if (!token || !user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // If role is patient and trying to access general clinician routes, redirect to my-record
  if (user.role === 'patient' && location.pathname !== '/my-record' && location.pathname !== '/access-requests') {
    return <Navigate to="/my-record" replace />;
  }

  // Check role permissions if specified
  if (allowedRoles && !allowedRoles.includes(user.role)) {
    if (user.role === 'patient') {
      return <Navigate to="/my-record" replace />;
    }
    return <Navigate to="/patients" replace />;
  }

  return children;
}
