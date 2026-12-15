import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export default function ProtectedRoute({ children, allowedRoles }) {
  const { user, token, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-paper text-ink">
        <div className="flex flex-col items-center gap-2">
          <div className="w-5 h-5 border-2 border-ink border-t-transparent rounded-full animate-spin" />
          <span className="font-mono text-[12px] uppercase tracking-[0.12em] text-ink-3">
            Loading session...
          </span>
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
