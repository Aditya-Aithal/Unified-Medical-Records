import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { getPatients, createPatient, getHospitals } from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function PatientList() {
  const navigate = useNavigate();
  const { isAdmin } = useAuth();

  const [patients, setPatients] = useState([]);
  const [total, setTotal] = useState(0);
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  // Pagination state
  const [offset, setOffset] = useState(0);
  const limit = 20;

  // Hospitals list for system admin patient registration
  const [hospitals, setHospitals] = useState([]);

  // New patient modal / form toggle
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
            setNewPatient((prev) => (prev.hospital_id ? prev : { ...prev, hospital_id: list[0].hospital_id }));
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
      setPatients(data?.items || []);
      setTotal(data?.total || 0);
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
      // Navigate straight to the newly created patient
      navigate(`/patients/${created.patient_id}`);
    } catch (err) {
      setCreateError(err.message || 'Failed to create patient.');
    } finally {
      setCreateLoading(false);
    }
  };

  const totalPages = Math.ceil(total / limit) || 1;
  const currentPage = Math.floor(offset / limit) + 1;

  return (
    <main className="w-full max-w-6xl px-page-margin py-gutter-xl flex flex-col gap-gutter-lg">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-gutter-md">
        <div>
          <h1 className="font-headline text-headline-lg font-bold text-light-on-surface">Patients</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">
            Select a patient to view extracted timelines, lab trends, and documents.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreateForm(!showCreateForm)}
          className="inline-flex items-center gap-gutter-xs px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-lg hover:bg-light-on-primary-container transition-colors shadow-sm"
        >
          <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
            {showCreateForm ? 'close' : 'person_add'}
          </span>
          <span>{showCreateForm ? 'Cancel' : 'New patient'}</span>
        </button>
      </div>

      {/* New Patient Form Card */}
      {showCreateForm && (
        <section
          className="bg-light-surface border border-light-primary rounded-md p-gutter-lg flex flex-col gap-gutter-md shadow-sm transition-all"
          aria-label="New patient form"
        >
          <header className="flex items-center justify-between border-b border-light-outline-variant pb-gutter-sm">
            <h2 className="font-headline text-headline-md font-semibold text-light-on-surface">
              Register New Patient
            </h2>
            <button
              type="button"
              onClick={() => setShowCreateForm(false)}
              className="font-label text-label-md text-light-on-surface-variant hover:text-light-on-surface"
            >
              Cancel
            </button>
          </header>

          {createError && (
            <div className="rounded border border-light-error bg-light-error-container px-gutter-md py-gutter-sm text-light-on-error-container font-label text-label-md">
              {createError}
            </div>
          )}

          <form onSubmit={handleCreateSubmit} className="grid grid-cols-1 md:grid-cols-4 gap-gutter-md items-end">
            <label className="flex flex-col gap-gutter-xs">
              <span className="font-label text-label-md text-light-on-surface font-medium">Full name *</span>
              <input
                type="text"
                required
                value={newPatient.full_name}
                onChange={(e) => setNewPatient({ ...newPatient, full_name: e.target.value })}
                placeholder="e.g. Arthur Pendelton"
                className="rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
              />
            </label>

            <label className="flex flex-col gap-gutter-xs">
              <span className="font-label text-label-md text-light-on-surface font-medium">Date of birth *</span>
              <input
                type="date"
                required
                value={newPatient.date_of_birth}
                onChange={(e) => setNewPatient({ ...newPatient, date_of_birth: e.target.value })}
                className="rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-mono text-mono-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
              />
            </label>

            <label className="flex flex-col gap-gutter-xs">
              <span className="font-label text-label-md text-light-on-surface font-medium">Biological sex *</span>
              <select
                value={newPatient.sex}
                onChange={(e) => setNewPatient({ ...newPatient, sex: e.target.value })}
                className="rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
              >
                <option value="female">female</option>
                <option value="male">male</option>
                <option value="other">other</option>
                <option value="unknown">unknown</option>
              </select>
            </label>

            <label className="flex flex-col gap-gutter-xs">
              <span className="font-label text-label-md text-light-on-surface font-medium">External ID (optional)</span>
              <input
                type="text"
                value={newPatient.external_id}
                onChange={(e) => setNewPatient({ ...newPatient, external_id: e.target.value })}
                placeholder="e.g. EXT-10492"
                className="rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-mono text-mono-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
              />
            </label>

            {isAdmin && (
              <label className="flex flex-col gap-gutter-xs md:col-span-2">
                <span className="font-label text-label-md text-light-on-surface font-medium">Hospital *</span>
                <select
                  required
                  value={newPatient.hospital_id}
                  onChange={(e) => setNewPatient({ ...newPatient, hospital_id: e.target.value })}
                  className="rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                >
                  <option value="">Select hospital...</option>
                  {hospitals.map((h) => (
                    <option key={h.hospital_id} value={h.hospital_id}>
                      {h.name}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <div className="md:col-span-4 flex justify-end gap-gutter-sm pt-gutter-xs">
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="px-gutter-md py-gutter-sm rounded border border-light-outline-variant text-light-on-surface-variant hover:bg-light-surface-container-low font-label text-label-md"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createLoading}
                className="px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-md hover:bg-light-on-primary-container disabled:opacity-50"
              >
                {createLoading ? 'Registering...' : 'Register Patient'}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* Search and Filters Bar */}
      <div className="bg-light-surface border border-light-outline-variant rounded-md p-gutter-md flex flex-wrap items-center justify-between gap-gutter-md shadow-sm">
        <form onSubmit={handleSearchSubmit} className="flex items-center gap-gutter-sm flex-1 max-w-md">
          <div className="relative flex items-center w-full">
            <span className="material-symbols-outlined text-[20px] text-light-on-surface-variant absolute left-3 pointer-events-none" aria-hidden="true">
              search
            </span>
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search patients by name..."
              className="w-full rounded border border-light-outline-variant bg-light-surface pl-10 pr-4 py-2 font-body text-body-md text-light-on-surface placeholder:text-light-outline focus:border-light-primary focus:ring-1 focus:ring-light-primary"
            />
          </div>
          <button
            type="submit"
            className="px-gutter-md py-2 rounded bg-light-surface-container-low text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container font-label text-label-md transition-colors"
          >
            Search
          </button>
        </form>

        <div className="font-label text-label-md text-light-on-surface-variant tabular-nums">
          Total: <span className="font-semibold text-light-on-surface">{total}</span> patient{total === 1 ? '' : 's'}
        </div>
      </div>

      {/* Error Banner */}
      {errorMsg && (
        <div className="rounded border border-light-error bg-light-error-container p-gutter-lg flex items-center justify-between gap-gutter-md" role="alert">
          <div className="flex items-center gap-gutter-sm">
            <span className="material-symbols-outlined text-[20px] text-light-on-error-container" aria-hidden="true">
              error
            </span>
            <span className="font-label text-label-md text-light-on-error-container">{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={fetchPatients}
            className="px-gutter-md py-1 rounded bg-light-surface text-light-error border border-light-error font-label text-label-md hover:bg-light-surface-container-low"
          >
            Retry
          </button>
        </div>
      )}

      {/* Patient Table / Cards */}
      <div className="bg-light-surface border border-light-outline-variant rounded-md overflow-hidden shadow-sm">
        {loading ? (
          <div className="p-gutter-xl flex flex-col gap-gutter-md">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="h-12 w-full rounded bg-light-surface-container animate-pulse" />
            ))}
          </div>
        ) : patients.length === 0 ? (
          <div className="p-gutter-xl flex flex-col items-center justify-center text-center gap-gutter-md">
            <span className="material-symbols-outlined text-[40px] text-light-on-surface-variant" aria-hidden="true">
              person_off
            </span>
            <div className="flex flex-col gap-1">
              <h3 className="font-headline text-headline-md text-light-on-surface">No patients found</h3>
              <p className="font-body text-body-md text-light-on-surface-variant">
                {searchQuery ? `No patient matches "${searchQuery}".` : 'Register a new patient to get started.'}
              </p>
            </div>
          </div>
        ) : (
          <table className="w-full text-left border-collapse">
            <thead className="bg-light-surface-container-low border-b border-light-outline-variant">
              <tr>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                  Patient name
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                  Date of birth
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                  Sex
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                  External ID
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant text-right">
                  Action
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-light-outline-variant">
              {patients.map((p) => (
                <tr
                  key={p.patient_id}
                  onClick={() => navigate(`/patients/${p.patient_id}`)}
                  className="hover:bg-light-surface-container-low/70 cursor-pointer transition-colors"
                >
                  <td className="px-gutter-md py-gutter-md">
                    <span className="font-headline text-title-md font-semibold text-light-on-surface">
                      {p.full_name}
                    </span>
                  </td>
                  <td className="px-gutter-md py-gutter-md font-mono text-mono-md text-light-on-surface tabular-nums">
                    {p.date_of_birth}
                  </td>
                  <td className="px-gutter-md py-gutter-md">
                    <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-light-surface-container text-light-on-surface font-label text-label-md capitalize">
                      {p.sex}
                    </span>
                  </td>
                  <td className="px-gutter-md py-gutter-md font-mono text-mono-md text-light-on-surface-variant tabular-nums">
                    {p.external_id || '—'}
                  </td>
                  <td className="px-gutter-md py-gutter-md text-right">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        navigate(`/patients/${p.patient_id}`);
                      }}
                      className="inline-flex items-center gap-1 px-gutter-md py-1.5 rounded border border-light-outline-variant bg-light-surface text-light-primary hover:bg-light-primary hover:text-light-on-primary font-label text-label-md transition-colors"
                    >
                      <span>Open</span>
                      <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                        chevron_right
                      </span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {/* Pagination Footer */}
        {total > limit && (
          <div className="px-gutter-md py-gutter-sm bg-light-surface-container-low border-t border-light-outline-variant flex items-center justify-between">
            <span className="font-body text-body-sm text-light-on-surface-variant tabular-nums">
              Showing {offset + 1} – {Math.min(offset + limit, total)} of {total}
            </span>
            <div className="flex items-center gap-gutter-xs">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - limit))}
                className="px-gutter-sm py-1 rounded border border-light-outline-variant bg-light-surface font-label text-label-md disabled:opacity-40"
              >
                Previous
              </button>
              <span className="font-mono text-mono-sm px-2 text-light-on-surface-variant">
                Page {currentPage} of {totalPages}
              </span>
              <button
                type="button"
                disabled={offset + limit >= total}
                onClick={() => setOffset(offset + limit)}
                className="px-gutter-sm py-1 rounded border border-light-outline-variant bg-light-surface font-label text-label-md disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
