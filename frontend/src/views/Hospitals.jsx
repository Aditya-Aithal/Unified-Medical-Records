import React, { useState, useEffect, useCallback } from 'react';
import { getHospitals, createHospital } from '../api/client';

export default function Hospitals() {
  const [hospitals, setHospitals] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  const [name, setName] = useState('');
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState('');
  const [createSuccess, setCreateSuccess] = useState('');

  const fetchHospitals = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await getHospitals({ limit: 100 });
      setHospitals(data?.items || []);
      setTotal(data?.total || 0);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load hospitals.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHospitals();
  }, [fetchHospitals]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!name.trim()) {
      setCreateError('Hospital name is required.');
      return;
    }
    setCreating(true);
    setCreateError('');
    setCreateSuccess('');
    try {
      const created = await createHospital({ name: name.trim() });
      setCreateSuccess(`Hospital "${created.name}" created.`);
      setName('');
      fetchHospitals();
    } catch (err) {
      setCreateError(err.message || 'Failed to create hospital.');
    } finally {
      setCreating(false);
    }
  };

  return (
    <main className="w-full max-w-5xl px-page-margin py-gutter-xl flex flex-col gap-gutter-xl">
      <div>
        <h1 className="font-headline text-headline-lg font-bold text-light-on-surface">Hospitals</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">
          Manage participating hospitals sharing this ClarityChart deployment.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-xl items-start">
        <section className="lg:col-span-5 bg-light-surface border border-light-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-md shadow-sm">
          <h2 className="font-headline text-headline-md font-semibold text-light-on-surface">
            Add Hospital
          </h2>

          {createError && (
            <div className="rounded border border-light-error bg-light-error-container px-gutter-md py-gutter-sm text-light-on-error-container font-label text-label-md">
              {createError}
            </div>
          )}

          {createSuccess && (
            <div className="rounded bg-success-container text-on-success-container px-gutter-md py-gutter-sm font-label text-label-md">
              {createSuccess}
            </div>
          )}

          <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
            <label className="flex flex-col gap-gutter-xs">
              <span className="font-label text-label-md text-light-on-surface font-medium">
                Hospital name *
              </span>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. St. Jude Medical Center"
                className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
              />
            </label>

            <button
              type="submit"
              disabled={creating}
              className="w-full inline-flex items-center justify-center px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-lg hover:bg-light-on-primary-container disabled:opacity-50 transition-colors shadow-sm"
            >
              {creating ? 'Creating...' : 'Create Hospital'}
            </button>
          </form>
        </section>

        <section className="lg:col-span-7 bg-light-surface border border-light-outline-variant rounded-md overflow-hidden shadow-sm">
          <header className="px-gutter-lg py-gutter-md border-b border-light-outline-variant bg-light-surface-container-low flex items-center justify-between">
            <h2 className="font-headline text-title-md font-semibold text-light-on-surface">
              Registered Hospitals
            </h2>
            <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
              {total} total
            </span>
          </header>

          {errorMsg && (
            <div className="p-gutter-md text-light-on-error-container bg-light-error-container font-label text-label-md">
              {errorMsg}
            </div>
          )}

          {loading ? (
            <div className="p-gutter-lg flex flex-col gap-2">
              {[1, 2].map((i) => (
                <div key={i} className="h-10 rounded bg-light-surface-container animate-pulse" />
              ))}
            </div>
          ) : hospitals.length === 0 ? (
            <div className="p-gutter-xl text-center text-light-on-surface-variant font-body text-body-md">
              No hospitals registered yet.
            </div>
          ) : (
            <table className="w-full text-left border-collapse">
              <thead className="bg-light-surface-container-low border-b border-light-outline-variant">
                <tr>
                  <th className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                    Name
                  </th>
                  <th className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                    Hospital ID
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-light-outline-variant">
                {hospitals.map((h) => (
                  <tr key={h.hospital_id} className="hover:bg-light-surface-container-low/50">
                    <td className="px-gutter-md py-gutter-md font-headline text-title-md font-semibold text-light-on-surface">
                      {h.name}
                    </td>
                    <td className="px-gutter-md py-gutter-md font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                      {h.hospital_id}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </main>
  );
}
