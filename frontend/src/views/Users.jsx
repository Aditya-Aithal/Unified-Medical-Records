import React, { useState, useEffect } from 'react';
import { createUser, getHospitals, getPatients } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { CWIcon } from '../components/ChartwellUI';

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

  useEffect(() => {
    if (isHospitalAdmin && user?.hospital_id) {
      setHospitalId(user.hospital_id);
    } else if (isAdmin) {
      getHospitals({ limit: 100 })
        .then((data) => setHospitals(data?.items || []))
        .catch(() => setHospitals([]));
    }
  }, [isAdmin, isHospitalAdmin, user?.hospital_id]);

  useEffect(() => {
    getPatients({ limit: 200 })
      .then((data) => setPatients(data?.items || []))
      .catch(() => setPatients([]));
  }, []);

  const effectiveHospitalId = isHospitalAdmin
    ? user?.hospital_id || ''
    : role === 'admin'
    ? ''
    : hospitalId;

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

  const pwScore =
    password.length === 0
      ? 0
      : password.length >= 12 && /[0-9]/.test(password) && /[^A-Za-z0-9]/.test(password)
      ? 3
      : password.length >= 8
      ? 2
      : 1;

  const inputCls =
    'w-full bg-paper border border-rule px-3 py-2 text-[14px] text-ink placeholder:text-ink-3 focus:outline-none focus:border-ink';

  return (
    <main className="mx-auto max-w-[1440px] px-6 sm:px-10 py-8 flex flex-col gap-8">
      <header className="pb-6 border-b border-rule">
        <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">
          Access Control &amp; Provisioning
        </span>
        <h1 className="font-serif text-[34px] leading-tight text-ink mt-1">User Management</h1>
        <p className="text-[13px] text-ink-2 mt-1">
          Create and manage doctor, hospital administrator, and patient accounts with strict hospital scoping.
        </p>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        {/* Left: Create User Form */}
        <section className="lg:col-span-7 bg-paper-2 border-2 border-ink p-6 shadow-hard">
          <div className="pb-4 border-b border-rule">
            <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">
              New Credential
            </span>
            <h2 className="font-serif text-[26px] text-ink mt-0.5">Create New Account</h2>
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-4 mt-5">
            {errorMsg && (
              <div role="alert" className="border-l-2 border-signal bg-signal-soft px-3.5 py-2.5 text-[13px] text-signal">
                {errorMsg}
              </div>
            )}
            {successMsg && (
              <div
                role="status"
                className="border-l-2 border-ok bg-success-container text-on-success-container px-3.5 py-2.5 text-[13px] font-mono"
              >
                {successMsg}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="flex flex-col gap-1.5">
                <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                  Username *
                </span>
                <input
                  type="text"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="e.g. dr_siddiqui"
                  className={inputCls}
                />
              </label>

              <label className="flex flex-col gap-1.5">
                <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                  Role *
                </span>
                <select
                  value={role}
                  onChange={(e) => handleRoleChange(e.target.value)}
                  className={`${inputCls} cursor-pointer`}
                >
                  {roleOptions.map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="flex flex-col gap-1.5">
                <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                  Password *
                </span>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                  className={inputCls}
                />
              </label>
              <div className="grid grid-cols-3 gap-1 pt-0.5" aria-hidden="true">
                {[1, 2, 3].map((step) => (
                  <div
                    key={step}
                    className={`h-1 ${
                      pwScore >= step
                        ? pwScore === 3
                          ? 'bg-ok'
                          : pwScore === 2
                          ? 'bg-warn'
                          : 'bg-signal'
                        : 'bg-rule'
                    }`}
                  />
                ))}
              </div>
            </div>

            {role !== 'admin' && (
              <label className="flex flex-col gap-1.5">
                <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                  Hospital *
                </span>
                {isHospitalAdmin ? (
                  <input
                    type="text"
                    readOnly
                    value={user?.hospital_name || user?.hospital_id || ''}
                    className="w-full bg-paper-2 border border-rule px-3 py-2 text-[14px] text-ink-2 font-mono cursor-not-allowed"
                  />
                ) : (
                  <select
                    required
                    value={hospitalId}
                    onChange={(e) => {
                      setHospitalId(e.target.value);
                      setPatientId('');
                    }}
                    className={`${inputCls} cursor-pointer`}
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
              <label className="flex flex-col gap-1.5">
                <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                  Associated Patient * (required for patient role)
                </span>
                <select
                  required
                  value={patientId}
                  onChange={(e) => setPatientId(e.target.value)}
                  className={`${inputCls} cursor-pointer`}
                >
                  <option value="">Select a patient...</option>
                  {scopedPatients.map((p) => (
                    <option key={p.patient_id} value={p.patient_id}>
                      {p.full_name} ({p.external_id || p.patient_id.slice(0, 8)})
                    </option>
                  ))}
                </select>
              </label>
            )}

            <button
              type="submit"
              disabled={loading}
              className="mt-2 inline-flex items-center justify-center px-5 py-3 bg-ink text-paper text-[13px] font-medium hover:bg-ink-2 disabled:opacity-50 transition-colors cursor-pointer"
            >
              {loading ? 'Creating...' : 'Create User'}
            </button>
          </form>
        </section>

        {/* Right: Role Capabilities Reference */}
        <aside className="lg:col-span-5 bg-paper-2 border border-rule p-6 flex flex-col gap-5">
          <div className="pb-4 border-b border-rule flex items-center gap-2.5">
            <CWIcon name="shield" className="w-4 h-4 text-ink" />
            <h2 className="font-serif text-[24px] text-ink">Role Capabilities</h2>
          </div>

          <div className="flex flex-col divide-y divide-rule text-[13px]">
            <div className="pb-4">
              <div className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink font-semibold">
                doctor
              </div>
              <p className="text-ink-2 mt-1 leading-relaxed">
                Manage patients within their own hospital, upload &amp; inspect clinical documents, edit extractions in the review queue, view lab trends and alerts, and request temporary cross-hospital access.
              </p>
            </div>

            <div className="py-4">
              <div className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink font-semibold">
                hospital_admin
              </div>
              <p className="text-ink-2 mt-1 leading-relaxed">
                Scoped to a single hospital. Can create doctor and patient accounts for that hospital, inspect its audit log, and approve or deny incoming cross-hospital access requests.
              </p>
            </div>

            <div className="py-4">
              <div className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink font-semibold">
                patient
              </div>
              <p className="text-ink-2 mt-1 leading-relaxed">
                Strict read-only access to their own linked patient record, lab trends, alerts, and approved documents, plus approval authority over incoming cross-hospital requests for their record.
              </p>
            </div>

            <div className="pt-4">
              <div className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink font-semibold">
                admin
              </div>
              <p className="text-ink-2 mt-1 leading-relaxed">
                System-wide governance across all hospitals: register new hospitals, provision users of any role, and inspect the complete audit log.
              </p>
            </div>
          </div>
        </aside>
      </div>
    </main>
  );
}
