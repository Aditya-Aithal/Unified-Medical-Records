import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  getPatients,
  createPatient,
  getHospitals,
  getDocuments,
  getAlerts,
  getReviewQueue,
} from '../api/client';
import { useAuth } from '../context/AuthContext';
import { CWIcon, Chip } from '../components/ChartwellUI';

export default function PatientList() {
  const navigate = useNavigate();
  const { user, isAdmin } = useAuth();

  const [patients, setPatients] = useState([]);
  const [total, setTotal] = useState(0);
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  // Real per-patient counts keyed by patient_id
  const [countsById, setCountsById] = useState({});
  const [hospitals, setHospitals] = useState([]);

  // Pagination state
  const [offset, setOffset] = useState(0);
  const limit = 20;

  // Slide-over drawer state
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [createLoading, setCreateLoading] = useState(false);
  const [createError, setCreateError] = useState('');
  const [newPatient, setNewPatient] = useState({
    full_name: '',
    date_of_birth: '1985-01-01',
    sex: 'female',
    external_id: '',
    hospital_id: '',
  });

  useEffect(() => {
    if (isAdmin) {
      getHospitals({ limit: 100 })
        .then((data) => {
          const list = data?.items || [];
          setHospitals(list);
          if (list.length > 0) {
            setNewPatient((prev) =>
              prev.hospital_id ? prev : { ...prev, hospital_id: list[0].hospital_id }
            );
          }
        })
        .catch(() => setHospitals([]));
    }
  }, [isAdmin]);

  const fetchPatients = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await getPatients({
        limit,
        offset,
        q: searchQuery.trim(),
      });
      const list = data?.items || [];
      setPatients(list);
      setTotal(data?.total || 0);

      // Compute real per-patient docs, alerts, and review counts from backend endpoints
      const entries = await Promise.all(
        list.map(async (p) => {
          const [docsRes, alertsRes, rqRes] = await Promise.allSettled([
            getDocuments(p.patient_id, { limit: 1 }),
            getAlerts(p.patient_id),
            getReviewQueue({ threshold: 0.8, patient_id: p.patient_id, limit: 1 }),
          ]);
          return [
            p.patient_id,
            {
              docs: docsRes.status === 'fulfilled' ? docsRes.value?.total ?? 0 : null,
              alerts:
                alertsRes.status === 'fulfilled'
                  ? (alertsRes.value?.items || []).length
                  : null,
              review: rqRes.status === 'fulfilled' ? rqRes.value?.total ?? 0 : null,
            },
          ];
        })
      );
      setCountsById(Object.fromEntries(entries));
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load patients.');
    } finally {
      setLoading(false);
    }
  }, [offset, searchQuery]);

  useEffect(() => {
    fetchPatients();
  }, [fetchPatients]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    setOffset(0);
    fetchPatients();
  };

  const handleCreateSubmit = async (e) => {
    e.preventDefault();
    if (!newPatient.full_name.trim()) {
      setCreateError('Please enter a full name.');
      return;
    }
    if (isAdmin && !newPatient.hospital_id) {
      setCreateError('Please select a hospital.');
      return;
    }
    setCreateLoading(true);
    setCreateError('');
    try {
      const payload = {
        full_name: newPatient.full_name.trim(),
        date_of_birth: newPatient.date_of_birth,
        sex: newPatient.sex,
        external_id: newPatient.external_id.trim() || null,
        ...(isAdmin ? { hospital_id: newPatient.hospital_id } : {}),
      };
      const created = await createPatient(payload);
      setShowCreateForm(false);
      setNewPatient({
        full_name: '',
        date_of_birth: '1985-01-01',
        sex: 'female',
        external_id: '',
        hospital_id: hospitals[0]?.hospital_id || '',
      });
      navigate(`/patients/${created.patient_id}`);
    } catch (err) {
      setCreateError(err.message || 'Failed to create patient.');
    } finally {
      setCreateLoading(false);
    }
  };

  const hospitalName = (hospId) => {
    const match = hospitals.find((h) => h.hospital_id === hospId);
    return match ? match.name : hospId?.slice(0, 8) || '—';
  };

  const totalAlertsOnPage = patients.reduce(
    (sum, p) => sum + (countsById[p.patient_id]?.alerts ?? 0),
    0
  );
  const totalPages = Math.ceil(total / limit) || 1;
  const currentPage = Math.floor(offset / limit) + 1;
  const fieldCls =
    'w-full border border-rule-2 bg-paper-2 px-3 py-2.5 rounded focus:border-signal focus:outline-none text-ink';

  return (
    <main className="flex-1 min-w-0 px-10 max-md:px-5 pt-5 pb-20">
      {/* Breadcrumb */}
      <nav aria-label="Breadcrumb" className="font-mono text-[12px] text-ink-3 flex gap-2 items-center h-7">
        <span className="text-ink" aria-current="page">
          Patients
        </span>
      </nav>

      {/* Editorial Header & Search Controls */}
      <div className="flex flex-wrap items-end justify-between gap-6 pt-3 pb-7 reveal" style={{ '--i': 0 }}>
        <div>
          <h1 className="font-serif text-[clamp(52px,5.5vw,84px)] leading-[.95]">Patients</h1>
          <p className="font-mono text-[13px] text-ink-3 mt-2 tnum">
            {total} on record ·{' '}
            <span className="text-signal-ink">{totalAlertsOnPage} open alerts</span> ·{' '}
            {isAdmin ? 'all hospitals' : user?.hospital_name || 'your hospital'}
          </p>
        </div>

        <div className="flex items-center gap-3 max-sm:w-full max-sm:flex-wrap">
          <form onSubmit={handleSearchSubmit} className="flex items-center gap-2 max-sm:w-full">
            <label className="relative block flex-1">
              <span className="sr-only">Search patients by name</span>
              <span className="absolute left-3 top-1/2 -translate-y-1/2 text-ink-3">
                <CWIcon name="search" className="w-4 h-4" />
              </span>
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search patients by name..."
                className="w-[300px] max-sm:w-full pl-10 pr-3 py-2.5 border border-rule-2 bg-paper-2 focus:border-signal focus:outline-none"
              />
            </label>
            <button
              type="submit"
              className="px-4 py-2.5 border border-ink font-mono text-[12px] uppercase tracking-[.08em] hover:bg-paper-3 transition-colors"
            >
              Search
            </button>
          </form>

          <button
            type="button"
            onClick={() => {
              setCreateError('');
              setShowCreateForm(true);
            }}
            className="inline-flex items-center justify-center gap-2 border-2 border-ink bg-ink text-paper rounded font-semibold text-[15px] leading-5 px-5 py-2.5 hover:bg-[#3A362C] hover:border-[#3A362C] active:translate-y-px transition-colors duration-150"
          >
            <CWIcon name="plus" className="w-4 h-4" />
            <span>New patient</span>
          </button>
        </div>
      </div>

      {/* Error Banner */}
      {errorMsg && (
        <div
          className="mb-6 flex items-center justify-between gap-4 border-l-4 border-signal bg-signal-wash px-4 py-3 text-signal-ink"
          role="alert"
        >
          <div className="flex items-center gap-2">
            <CWIcon name="alert" className="w-4 h-4" />
            <span className="text-[14px] font-medium">{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={fetchPatients}
            className="px-3 py-1 border border-signal text-[12px] font-mono uppercase hover:bg-paper-2"
          >
            Retry
          </button>
        </div>
      )}

      {/* Hairline Patient Table */}
      <div className="reveal" style={{ '--i': 1 }}>
        {loading ? (
          <div className="border-t-2 border-ink pt-4 space-y-3">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="sk h-14 w-full" />
            ))}
          </div>
        ) : patients.length === 0 ? (
          <div className="border-t-2 border-ink py-20 flex flex-col items-center text-center fadein">
            <CWIcon name="patients" className="w-10 h-10 text-ink-3" />
            <h3 className="font-serif text-[40px] leading-none mt-5">No patients found</h3>
            <p className="text-ink-2 mt-3 max-w-[420px]">
              {searchQuery
                ? `No patient matches "${searchQuery}".`
                : 'Register a new patient, then upload their scattered medical documents.'}
            </p>
            <div className="mt-6 flex gap-3">
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => {
                    setSearchQuery('');
                    setOffset(0);
                  }}
                  className="border-2 border-ink px-4 py-2 font-semibold hover:bg-paper-3"
                >
                  Clear filter
                </button>
              )}
              <button
                type="button"
                onClick={() => setShowCreateForm(true)}
                className="inline-flex items-center gap-2 border-2 border-signal bg-signal text-paper-2 px-5 py-2 font-semibold hover:bg-signal-ink"
              >
                <CWIcon name="plus" className="w-4 h-4" />
                New patient
              </button>
            </div>
          </div>
        ) : (
          <div className="border-t-2 border-ink overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="font-mono text-label uppercase text-ink-3">
                  <th className="py-3 pr-4 font-normal">Patient</th>
                  <th className="py-3 px-4 font-normal">Sex · DOB</th>
                  <th className="py-3 px-4 font-normal max-lg:hidden">Docs</th>
                  <th className="py-3 px-4 font-normal">Alerts</th>
                  <th className="py-3 px-4 font-normal">Review</th>
                  {isAdmin && <th className="py-3 px-4 font-normal max-lg:hidden">Hospital</th>}
                  <th className="py-3 pl-4 text-right font-normal">Action</th>
                </tr>
              </thead>
              <tbody>
                {patients.map((patient) => {
                  const counts = countsById[patient.patient_id] || {};
                  return (
                    <tr key={patient.patient_id} className="rowx border-t border-rule">
                      <td className="py-4 pr-4">
                        <button
                          type="button"
                          onClick={() => navigate(`/patients/${patient.patient_id}`)}
                          className="text-left font-semibold text-[17px] leading-6 hover:text-signal-ink transition-colors"
                        >
                          {patient.full_name}
                        </button>
                        <p className="font-mono text-[12px] text-ink-3">
                          {patient.external_id || 'no external ID'}
                        </p>
                      </td>
                      <td className="py-4 px-4 font-mono text-[13px] text-ink-2 capitalize tnum">
                        {patient.sex} · {patient.date_of_birth}
                      </td>
                      <td className="py-4 px-4 font-serif text-[30px] leading-none tnum max-lg:hidden">
                        {counts.docs ?? '—'}
                      </td>
                      <td className="py-4 px-4">
                        {counts.alerts === undefined || counts.alerts === null ? (
                          <span className="font-mono text-[12px] text-ink-3">—</span>
                        ) : counts.alerts > 0 ? (
                          <Chip kind="hi">
                            <CWIcon name="alert" className="w-3 h-3" />
                            {counts.alerts} alerts
                          </Chip>
                        ) : (
                          <span className="font-mono text-[12px] text-ok">clear</span>
                        )}
                      </td>
                      <td className="py-4 px-4">
                        {counts.review === undefined || counts.review === null ? (
                          <span className="font-mono text-[12px] text-ink-3">—</span>
                        ) : counts.review > 0 ? (
                          <Chip kind="wn">{counts.review} to review</Chip>
                        ) : (
                          <span className="font-mono text-[12px] text-ink-3">—</span>
                        )}
                      </td>
                      {isAdmin && (
                        <td className="py-4 px-4 text-[13px] text-ink-2 max-lg:hidden">
                          {hospitalName(patient.hospital_id)}
                        </td>
                      )}
                      <td className="py-4 pl-4 text-right">
                        <button
                          type="button"
                          onClick={() => navigate(`/patients/${patient.patient_id}`)}
                          className="inline-flex items-center gap-1.5 border-2 border-ink px-3 py-1.5 text-[14px] font-semibold leading-5 hover:bg-ink hover:text-paper transition-colors duration-150"
                        >
                          Open
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        {!loading && total > 0 && (
          <div className="border-t border-ink pt-4 mt-1 flex flex-wrap items-center justify-between gap-4">
            <span className="font-mono text-[12px] text-ink-3 tnum">
              Showing {offset + 1}–{Math.min(offset + limit, total)} of {total} (Page {currentPage} of {totalPages})
            </span>
            {totalPages > 1 && (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - limit))}
                  className="px-3 py-1.5 border border-ink font-mono text-[12px] uppercase tracking-[.08em] hover:bg-paper-3 disabled:border-rule disabled:text-[#8A8372] disabled:hover:bg-transparent"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={offset + limit >= total}
                  onClick={() => setOffset(offset + limit)}
                  className="px-3 py-1.5 border border-ink font-mono text-[12px] uppercase tracking-[.08em] hover:bg-paper-3 disabled:border-rule disabled:text-[#8A8372] disabled:hover:bg-transparent"
                >
                  Next
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Right Slide-Over Drawer: Register New Patient */}
      {showCreateForm && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div
            className="absolute inset-0 bg-ink/55 scrim-in"
            onClick={() => setShowCreateForm(false)}
          />
          <section
            aria-label="New patient form"
            role="dialog"
            aria-modal="true"
            className="drawer-in relative w-[480px] max-w-full h-full bg-paper border-l-2 border-ink shadow-drawer flex flex-col"
          >
            <div className="flex items-start justify-between p-8 border-b-2 border-ink">
              <div>
                <p className="font-mono text-label uppercase text-signal-ink">New record</p>
                <h2 className="font-serif text-[42px] leading-none mt-2">Create patient</h2>
              </div>
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                aria-label="Close"
                className="p-1 text-ink-3 hover:text-ink"
              >
                <CWIcon name="close" className="w-6 h-6" />
              </button>
            </div>

            <form onSubmit={handleCreateSubmit} className="flex-1 flex flex-col overflow-hidden">
              <div className="flex-1 overflow-auto p-8 space-y-6">
                {createError && (
                  <div
                    className="flex items-start gap-2 border-l-4 border-signal bg-signal-wash px-4 py-3 text-signal-ink text-[13px]"
                    role="alert"
                  >
                    <CWIcon name="alert" className="w-4 h-4 mt-0.5" />
                    <span>{createError}</span>
                  </div>
                )}

                {!isAdmin && (
                  <div className="flex items-start gap-3 border border-rule-2 bg-paper-3 px-4 py-3">
                    <CWIcon name="lock" className="w-5 h-5 mt-0.5 text-ink-2" />
                    <p className="text-[14px] leading-5 text-ink-2">
                      This patient will be added to{' '}
                      <b className="text-ink">{user?.hospital_name || 'your hospital'}</b>.
                    </p>
                  </div>
                )}

                <div>
                  <label className="font-mono text-label uppercase text-ink-3" htmlFor="np-name">
                    Full Name <span className="text-signal-ink">*</span>
                  </label>
                  <input
                    id="np-name"
                    type="text"
                    required
                    value={newPatient.full_name}
                    onChange={(e) => setNewPatient({ ...newPatient, full_name: e.target.value })}
                    placeholder="e.g. Arthur Pendelton"
                    className={`${fieldCls} mt-1.5`}
                  />
                </div>

                <div>
                  <label className="font-mono text-label uppercase text-ink-3" htmlFor="np-dob">
                    Date of Birth <span className="text-signal-ink">*</span>
                  </label>
                  <input
                    id="np-dob"
                    type="date"
                    required
                    value={newPatient.date_of_birth}
                    onChange={(e) => setNewPatient({ ...newPatient, date_of_birth: e.target.value })}
                    className={`${fieldCls} mt-1.5 font-mono`}
                  />
                </div>

                <div>
                  <label className="font-mono text-label uppercase text-ink-3" htmlFor="np-sex">
                    Sex
                  </label>
                  <select
                    id="np-sex"
                    value={newPatient.sex}
                    onChange={(e) => setNewPatient({ ...newPatient, sex: e.target.value })}
                    className={`${fieldCls} mt-1.5 capitalize`}
                  >
                    <option value="female">Female</option>
                    <option value="male">Male</option>
                    <option value="other">Other</option>
                    <option value="unknown">Unknown</option>
                  </select>
                </div>

                <div>
                  <label className="font-mono text-label uppercase text-ink-3" htmlFor="np-ext">
                    External ID <span className="normal-case tracking-normal text-ink-3">(optional)</span>
                  </label>
                  <input
                    id="np-ext"
                    type="text"
                    value={newPatient.external_id}
                    onChange={(e) => setNewPatient({ ...newPatient, external_id: e.target.value })}
                    placeholder="e.g. EXT-10492"
                    className={`${fieldCls} mt-1.5 font-mono`}
                  />
                  <p className="text-ink-3 text-[13px] mt-1.5">
                    Hospital MRN or identifier used to match cross-hospital records later.
                  </p>
                </div>

                {isAdmin && (
                  <div>
                    <label className="font-mono text-label uppercase text-ink-3" htmlFor="np-hosp">
                      Hospital <span className="text-signal-ink">*</span>
                    </label>
                    <select
                      id="np-hosp"
                      required
                      value={newPatient.hospital_id}
                      onChange={(e) => setNewPatient({ ...newPatient, hospital_id: e.target.value })}
                      className={`${fieldCls} mt-1.5`}
                    >
                      <option value="">Select hospital...</option>
                      {hospitals.map((h) => (
                        <option key={h.hospital_id} value={h.hospital_id}>
                          {h.name}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>

              <div className="p-8 border-t border-rule-2 flex items-center justify-between gap-3">
                <button
                  type="button"
                  onClick={() => setShowCreateForm(false)}
                  className="border-2 border-ink bg-transparent text-ink px-5 py-2.5 font-semibold hover:bg-paper-3"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createLoading}
                  className="border-2 border-signal bg-signal text-paper-2 px-5 py-2.5 font-semibold hover:bg-signal-ink disabled:opacity-50"
                >
                  {createLoading ? 'Registering...' : 'Register Patient'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </main>
  );
}
