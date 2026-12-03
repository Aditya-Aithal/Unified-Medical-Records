import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import Layout from './components/Layout';
import ProtectedRoute from './components/ProtectedRoute';
import Login from './views/Login';
import PatientList from './views/PatientList';
import PatientPage from './views/PatientPage';
import PatientView from './views/PatientView';
import ReviewQueue from './views/ReviewQueue';
import Users from './views/Users';
import AuditLog from './views/AuditLog';
import Hospitals from './views/Hospitals';
import RequestAccess from './views/RequestAccess';
import AccessRequests from './views/AccessRequests';

function RootRedirect() {
  const { user, token } = useAuth();
  if (!token || !user) {
    return <Navigate to="/login" replace />;
  }
  if (user.role === 'patient') {
    return <Navigate to="/my-record" replace />;
  }
  return <Navigate to="/patients" replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          {/* Public login */}
          <Route path="/login" element={<Login />} />

          {/* Protected routes within application layout */}
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<RootRedirect />} />

            {/* Clinician & Admin routes */}
            <Route
              path="patients"
              element={
                <ProtectedRoute allowedRoles={['admin', 'hospital_admin', 'doctor']}>
                  <PatientList />
                </ProtectedRoute>
              }
            />
            <Route
              path="patients/:patientId"
              element={
                <ProtectedRoute allowedRoles={['admin', 'hospital_admin', 'doctor']}>
                  <PatientPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="review-queue"
              element={
                <ProtectedRoute allowedRoles={['admin', 'hospital_admin', 'doctor']}>
                  <ReviewQueue />
                </ProtectedRoute>
              }
            />

            {/* Patient role route */}
            <Route
              path="my-record"
              element={
                <ProtectedRoute allowedRoles={['patient', 'doctor', 'hospital_admin', 'admin']}>
                  <PatientView />
                </ProtectedRoute>
              }
            />

            {/* Admin only routes */}
            <Route
              path="hospitals"
              element={
                <ProtectedRoute allowedRoles={['admin']}>
                  <Hospitals />
                </ProtectedRoute>
              }
            />

            {/* System admin & Hospital admin routes */}
            <Route
              path="users"
              element={
                <ProtectedRoute allowedRoles={['admin', 'hospital_admin']}>
                  <Users />
                </ProtectedRoute>
              }
            />
            <Route
              path="audit-log"
              element={
                <ProtectedRoute allowedRoles={['admin', 'hospital_admin']}>
                  <AuditLog />
                </ProtectedRoute>
              }
            />

            {/* Cross-hospital access requests */}
            <Route
              path="request-access"
              element={
                <ProtectedRoute allowedRoles={['doctor', 'hospital_admin']}>
                  <RequestAccess />
                </ProtectedRoute>
              }
            />
            <Route
              path="access-requests"
              element={
                <ProtectedRoute allowedRoles={['patient', 'hospital_admin', 'admin']}>
                  <AccessRequests />
                </ProtectedRoute>
              }
            />
          </Route>

          {/* Catch-all */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
