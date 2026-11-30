import React from 'react';
import PatientPage from './PatientPage';
import { useAuth } from '../context/AuthContext';

export default function PatientView() {
  const { user } = useAuth();
  return <PatientPage forcedPatientId={user?.patient_id} readOnly={true} />;
}
