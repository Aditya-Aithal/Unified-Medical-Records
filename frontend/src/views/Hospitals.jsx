import React, { useState, useEffect, useCallback } from 'react';
import { getHospitals, createHospital, getPatients } from '../api/client';
import { CWIcon } from '../components/ChartwellUI';

export default function Hospitals() {
  const [hospitals, setHospitals] = useState([]);
  const [patientCounts, setPatientCounts] = useState({});
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  const [newName, setNewName] = useState('');
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState('');
  const [createSuccess, setCreateSuccess] = useState('');

  const fetchHospitals = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const [hospRes, patRes] = await Promise.allSettled([
        getHospitals({ limit: 100 }),
        getPatients({ limit: 200 }),
      ]);
      if (hospRes.status === 'fulfilled') {
        setHospitals(hospRes.value?.items || []);
      } else {
        throw hospRes.reason;
      }

      if (patRes.status === 'fulfilled') {
        const counts = {};
        (patRes.value?.items || []).forEach((p) => {
          if (p.hospital_id) {
            counts[p.hospital_id] = (counts[p.hospital_id] || 0) + 1;
          }
        });
        setPatientCounts(counts);
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load hospitals.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHospitals();
  }, [fetchHospitals]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setCreating(true);
    setCreateError('');
    setCreateSuccess('');
    try {
      const created = await createHospital({ name: newName.trim() });
      setCreateSuccess(`Hospital "${created.name}" created.`);
      setNewName('');
      await fetchHospitals();
    } catch (err) {
      setCreateError(err.message || 'Failed to create hospital.');
    } finally {
      setCreating(false);
    }
  };

  return (
    <main className="mx-auto max-w-[1440px] px-6 sm:px-10 py-8 flex flex-col gap-8">
      <header className="pb-6 border-b border-rule">
        <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">
          Multi-Tenant Directory
        </span>
        <h1 className="font-serif text-[34px] leading-tight text-ink mt-1">Hospitals</h1>
        <p className="text-[13px] text-ink-2 mt-1">
          Manage participating hospitals in this deployment. Each hospital sees only its own patients unless cross-hospital access is approved.
        </p>
      </header>

      {errorMsg && (
        <div role="alert" className="border-l-2 border-signal bg-signal-soft px-4 py-3 text-[13px] text-signal">
          {errorMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        {/* Left: Registered Hospitals Table */}
        <section className="lg:col-span-7 bg-paper-2 border border-rule">
          <div className="px-6 py-4 border-b border-rule flex items-center justify-between">
            <h2 className="font-serif text-[24px] text-ink">Registered Hospitals</h2>
            <span className="font-mono text-[12px] text-ink-3 tnum">
              {hospitals.length} total
            </span>
          </div>

          {loading ? (
            <div className="p-8 text-center font-mono text-[13px] text-ink-3">
              Loading hospitals...
            </div>
          ) : hospitals.length === 0 ? (
            <div className="p-8 text-center text-[13px] text-ink-2">
              No hospitals registered yet.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-rule text-[10px] font-mono uppercase tracking-[0.12em] text-ink-3">
                    <th scope="col" className="px-6 py-3">Hospital Name</th>
                    <th scope="col" className="px-6 py-3">Hospital ID</th>
                    <th scope="col" className="px-6 py-3 text-right">Patients</th>
                  </tr>
                </thead>
                <tbody>
                  {hospitals.map((h) => (
                    <tr key={h.hospital_id} className="rowx border-t border-rule">
                      <td className="px-6 py-3.5 text-[14px] font-medium text-ink">
                        <div className="flex items-center gap-2.5">
                          <CWIcon name="hospital" className="w-4 h-4 text-ink-2 shrink-0" />
                          <span>{h.name}</span>
                        </div>
                      </td>
                      <td className="px-6 py-3.5 font-mono text-[11px] text-ink-3">
                        {h.hospital_id}
                      </td>
                      <td className="px-6 py-3.5 text-right font-mono text-[12px] text-ink-2 tnum">
                        {patientCounts[h.hospital_id] ?? 0}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Right: Create Hospital Card */}
        <section className="lg:col-span-5 bg-paper-2 border-2 border-ink p-6 shadow-hard">
          <div className="pb-4 border-b border-rule">
            <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">
              System Administration
            </span>
            <h2 className="font-serif text-[24px] text-ink mt-0.5">Add Hospital</h2>
          </div>

          <form onSubmit={handleCreate} className="flex flex-col gap-4 mt-5">
            {createError && (
              <div role="alert" className="border-l-2 border-signal bg-signal-soft px-3.5 py-2.5 text-[13px] text-signal">
                {createError}
              </div>
            )}
            {createSuccess && (
              <div
                role="status"
                className="border-l-2 border-ok bg-success-container text-on-success-container px-3.5 py-2.5 text-[13px] font-mono"
              >
                {createSuccess}
              </div>
            )}

            <label className="flex flex-col gap-1.5">
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                Hospital name *
              </span>
              <input
                type="text"
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. St. Jude Medical Center"
                className="w-full bg-paper border border-rule px-3 py-2 text-[14px] text-ink placeholder:text-ink-3 focus:outline-none focus:border-ink"
              />
            </label>

            <button
              type="submit"
              disabled={creating || !newName.trim()}
              className="mt-2 inline-flex items-center justify-center px-4 py-3 bg-ink text-paper text-[13px] font-medium hover:bg-ink-2 disabled:opacity-50 transition-colors cursor-pointer"
            >
              {creating ? 'Creating...' : 'Create Hospital'}
            </button>
          </form>
        </section>
      </div>
    </main>
  );
}
