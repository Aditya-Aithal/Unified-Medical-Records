import React, { useState, useEffect } from 'react';
import { createUser, getHospitals, getPatients } from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function Users() {
  const { user, isAdmin, isHospitalAdmin } = useAuth();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState('doctor');
  const [hospitalId, setHospitalId] = useState('');
  const [patientId, setPatientId] = useState('');

  const [hospitals, setHospitals] = useState([]);
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Lock hospitalId for hospital_admin; fetch hospitals list for system admin
  useEffect(() => {
    if (isHospitalAdmin && user?.hospital_id) {
      setHospitalId(user.hospital_id);
    } else if (isAdmin) {
      getHospitals({ limit: 100 })
        .then((data) => setHospitals(data?.items || []))
        .catch(() => setHospitals([]));
    }
  }, [isAdmin, isHospitalAdmin, user?.hospital_id]);

  // Fetch patients for patient selection dropdown if role is patient
  useEffect(() => {
    getPatients({ limit: 200 })
      .then((data) => setPatients(data?.items || []))
      .catch(() => setPatients([]));
  }, []);

  const effectiveHospitalId = isHospitalAdmin ? user?.hospital_id || '' : role === 'admin' ? '' : hospitalId;
  const scopedPatients = effectiveHospitalId
    ? patients.filter((p) => p.hospital_id === effectiveHospitalId)
    : patients;

  const handleRoleChange = (nextRole) => {
    setRole(nextRole);
    setPatientId('');
    if (nextRole === 'admin') {
      setHospitalId('');
    } else if (isHospitalAdmin && user?.hospital_id) {
      setHospitalId(user.hospital_id);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!username.trim() || !password.trim()) {
      setErrorMsg('Username and password are required.');
      return;
    }
    if (role !== 'admin' && !effectiveHospitalId) {
      setErrorMsg('Hospital is required unless role is admin.');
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
        hospital_id: role === 'admin' ? null : effectiveHospitalId,
        patient_id: role === 'patient' ? patientId : null,
      };
      await createUser(payload);
      setSuccessMsg(`User "${username.trim()}" (${role}) created successfully.`);
      setUsername('');
      setPassword('');
      setPatientId('');
      if (isAdmin && role !== 'admin') {
        setHospitalId('');
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to create user.');
    } finally {
      setLoading(false);
    }
  };

  const roleOptions = isAdmin
    ? ['doctor', 'hospital_admin', 'patient', 'admin']
    : ['doctor', 'patient'];

  return (
    <main className="w-full max-w-5xl px-page-margin py-gutter-xl flex flex-col gap-gutter-xl">
      <div>
        <h1 className="font-headline text-headline-lg font-bold text-light-on-surface">User Management</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">
          {isHospitalAdmin
            ? `Create doctor or patient accounts for ${user?.hospital_name || 'your hospital'}.`
            : 'Create admin, hospital admin, doctor, or patient accounts.'}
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
                onChange={(e) => handleRoleChange(e.target.value)}
                className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary capitalize"
              >
                {roleOptions.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </label>

            {role !== 'admin' && (
              <label className="flex flex-col gap-gutter-xs">
                <span className="font-label text-label-md text-light-on-surface font-medium">
                  Hospital *
                </span>
                {isHospitalAdmin ? (
                  <input
                    type="text"
                    readOnly
                    disabled
                    value={user?.hospital_name || user?.hospital_id || ''}
                    className="w-full rounded border border-light-outline-variant bg-light-surface-container-low px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface-variant cursor-not-allowed"
                  />
                ) : (
                  <select
                    required
                    value={hospitalId}
                    onChange={(e) => {
                      setHospitalId(e.target.value);
                      setPatientId('');
                    }}
                    className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                  >
                    <option value="">Select a hospital...</option>
                    {hospitals.map((h) => (
                      <option key={h.hospital_id} value={h.hospital_id}>
                        {h.name}
                      </option>
                    ))}
                  </select>
                )}
              </label>
            )}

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
                  {scopedPatients.map((p) => (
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
              <strong className="text-light-on-surface">System Admin:</strong> Full multi-hospital access, manage hospitals, create any account, view all patients and audit logs.
            </li>
            <li className="pt-gutter-xs">
              <strong className="text-light-on-surface">Hospital Admin:</strong> Manage doctors and patients within their own hospital, review clinical items, and view audit logs for their hospital.
            </li>
            <li className="pt-gutter-xs">
              <strong className="text-light-on-surface">Doctor:</strong> Access patients, document ingestion, review queue, AI summaries, and trends within their own hospital.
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
