import React, { useState, useEffect } from 'react';
import { createUser, getPatients } from '../api/client';

export default function Users() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState('doctor');
  const [patientId, setPatientId] = useState('');

  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Fetch patients for patient selection dropdown if role is patient
  useEffect(() => {
    getPatients({ limit: 100 })
      .then((data) => setPatients(data?.items || []))
      .catch(() => setPatients([]));
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!username.trim() || !password.trim()) {
      setErrorMsg('Username and password are required.');
      return;
    }
    if (role === 'patient' && !patientId) {
      setErrorMsg('Patient ID is required when role is patient.');
      return;
    }

    setLoading(true);
    setErrorMsg('');
    setSuccessMsg('');

    try {
      const payload = {
        username: username.trim(),
        password: password.trim(),
        role,
        patient_id: role === 'patient' ? patientId : null,
      };
      await createUser(payload);
      setSuccessMsg(`User "${username.trim()}" (${role}) created successfully.`);
      setUsername('');
      setPassword('');
      setPatientId('');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to create user.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="w-full max-w-5xl px-page-margin py-gutter-xl flex flex-col gap-gutter-xl">
      <div>
        <h1 className="font-headline text-headline-lg font-bold text-light-on-surface">User Management</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">
          Create admin, doctor, or patient accounts.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-xl items-start">
        {/* Create User Card */}
        <section className="lg:col-span-6 bg-light-surface border border-light-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-md shadow-sm">
          <h2 className="font-headline text-headline-md font-semibold text-light-on-surface">
            Create User Account
          </h2>

          {errorMsg && (
            <div className="rounded border border-light-error bg-light-error-container px-gutter-md py-gutter-sm text-light-on-error-container font-label text-label-md">
              {errorMsg}
            </div>
          )}

          {successMsg && (
            <div className="rounded bg-success-container text-on-success-container px-gutter-md py-gutter-sm font-label text-label-md">
              {successMsg}
            </div>
          )}

          <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
            <label className="flex flex-col gap-gutter-xs">
              <span className="font-label text-label-md text-light-on-surface font-medium">Username *</span>
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. dr.alex.kim"
                className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
              />
            </label>

            <label className="flex flex-col gap-gutter-xs">
              <span className="font-label text-label-md text-light-on-surface font-medium">Password *</span>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
                className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
              />
            </label>

            <label className="flex flex-col gap-gutter-xs">
              <span className="font-label text-label-md text-light-on-surface font-medium">Role *</span>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary capitalize"
              >
                <option value="doctor">doctor</option>
                <option value="admin">admin</option>
                <option value="patient">patient</option>
              </select>
            </label>

            {role === 'patient' && (
              <label className="flex flex-col gap-gutter-xs">
                <span className="font-label text-label-md text-light-on-surface font-medium">
                  Associated Patient * (required for patient role)
                </span>
                <select
                  required
                  value={patientId}
                  onChange={(e) => setPatientId(e.target.value)}
                  className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                >
                  <option value="">Select a patient...</option>
                  {patients.map((p) => (
                    <option key={p.patient_id} value={p.patient_id}>
                      {p.full_name} ({p.date_of_birth}) {p.external_id ? `[${p.external_id}]` : ''}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <button
              type="submit"
              disabled={loading}
              className="mt-gutter-xs w-full inline-flex items-center justify-center gap-gutter-sm px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-lg hover:bg-light-on-primary-container disabled:opacity-50 transition-colors shadow-sm"
            >
              {loading ? 'Creating...' : 'Create User'}
            </button>
          </form>
        </section>

        {/* Info Card */}
        <section className="lg:col-span-6 bg-light-surface-container-low border border-light-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-md">
          <div className="flex items-center gap-gutter-xs text-light-primary">
            <span className="material-symbols-outlined text-[20px]">admin_panel_settings</span>
            <h3 className="font-headline text-title-md font-semibold text-light-on-surface">
              Role Capabilities
            </h3>
          </div>
          <ul className="flex flex-col gap-gutter-sm text-body-sm text-light-on-surface-variant divide-y divide-light-outline-variant/50">
            <li className="pt-gutter-xs">
              <strong className="text-light-on-surface">Admin:</strong> Full system access, patient directory, clinical review queue, user account management, and immutable audit logs.
            </li>
            <li className="pt-gutter-xs">
              <strong className="text-light-on-surface">Doctor:</strong> Patient directory, document ingestion, review queue, AI summary generation, and longitudinal trend analysis.
            </li>
            <li className="pt-gutter-xs">
              <strong className="text-light-on-surface">Patient:</strong> Read-only access strictly restricted to their own linked medical record and lab trends.
            </li>
          </ul>
        </section>
      </div>
    </main>
  );
}
