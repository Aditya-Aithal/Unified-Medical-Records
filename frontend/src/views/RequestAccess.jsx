import React, { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { createAccessRequest, getMyAccessRequests } from '../api/client';
import { CWIcon, StatusChip } from '../components/ChartwellUI';

export default function RequestAccess() {
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  const [fullName, setFullName] = useState('');
  const [dateOfBirth, setDateOfBirth] = useState('');
  const [externalId, setExternalId] = useState('');
  const [reason, setReason] = useState('');
  const [proofFile, setProofFile] = useState(null);
  const [dragActive, setDragActive] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [submitMsg, setSubmitMsg] = useState('');
  const [submitError, setSubmitError] = useState('');

  const loadRequests = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await getMyAccessRequests();
      setRequests(data?.items || []);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load outgoing requests.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!fullName.trim() || !dateOfBirth || !reason.trim()) return;
    setSubmitting(true);
    setSubmitMsg('');
    setSubmitError('');

    try {
      const res = await createAccessRequest({
        full_name: fullName.trim(),
        date_of_birth: dateOfBirth,
        external_id: externalId.trim() || undefined,
        reason: reason.trim(),
        file: proofFile || undefined,
      });
      setSubmitMsg(`Request submitted (ID: ${res.request_id}, status: ${res.status}).`);
      setFullName('');
      setDateOfBirth('');
      setExternalId('');
      setReason('');
      setProofFile(null);
      await loadRequests();
    } catch (err) {
      setSubmitError(err.message || 'Failed to submit access request.');
    } finally {
      setSubmitting(false);
    }
  };

  const filteredRequests =
    statusFilter === 'all' ? requests : requests.filter((r) => r.status === statusFilter);

  const inputCls =
    'w-full bg-paper border border-rule px-3 py-2 text-[14px] text-ink placeholder:text-ink-3 focus:outline-none focus:border-ink';

  return (
    <main className="mx-auto max-w-[1440px] px-6 sm:px-10 py-8 flex flex-col gap-8">
      <header className="pb-6 border-b border-rule">
        <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">
          Cross-Hospital Consultation
        </span>
        <h1 className="font-serif text-[34px] leading-tight text-ink mt-1">Request access</h1>
        <p className="text-[13px] text-ink-2 mt-1 max-w-2xl">
          Request temporary read-only access to a patient record held by another hospital. Unmatched requests remain pending without exposing external hospital directories.
        </p>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-[430px_1fr] gap-8 items-start">
        {/* Left: New Request Form */}
        <section className="bg-paper-2 border-2 border-ink p-6 shadow-hard">
          <div className="pb-4 border-b border-rule">
            <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">
              Outbound Request
            </span>
            <h2 className="font-serif text-[24px] text-ink mt-0.5">
              New cross-hospital request
            </h2>
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-4 mt-5">
            {submitError && (
              <div role="alert" className="border-l-2 border-signal bg-signal-soft px-3.5 py-2.5 text-[13px] text-signal">
                {submitError}
              </div>
            )}
            {submitMsg && (
              <div
                role="status"
                className="border-l-2 border-ok bg-success-container text-on-success-container px-3.5 py-2.5 text-[13px] font-mono"
              >
                {submitMsg}
              </div>
            )}

            <label className="flex flex-col gap-1.5">
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                Patient full name *
              </span>
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Test Patient 01"
                className={inputCls}
              />
            </label>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="flex flex-col gap-1.5">
                <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                  Date of birth *
                </span>
                <input
                  type="date"
                  required
                  value={dateOfBirth}
                  onChange={(e) => setDateOfBirth(e.target.value)}
                  className={`${inputCls} font-mono`}
                />
              </label>

              <label className="flex flex-col gap-1.5">
                <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                  External ID (optional)
                </span>
                <input
                  type="text"
                  value={externalId}
                  onChange={(e) => setExternalId(e.target.value)}
                  placeholder="e.g. SYN-001"
                  className={`${inputCls} font-mono`}
                />
              </label>
            </div>

            <label className="flex flex-col gap-1.5">
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                Clinical reason *
              </span>
              <textarea
                required
                rows={3}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="State clinical reason for consult or referral"
                className={inputCls}
              />
            </label>

            <div className="flex flex-col gap-1.5">
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                Supporting proof document (optional, PDF/PNG/JPG)
              </span>
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragActive(false);
                  const dropped = e.dataTransfer?.files?.[0];
                  if (dropped) setProofFile(dropped);
                }}
                className={`border border-dashed p-4 transition-colors ${
                  dragActive ? 'border-ink bg-paper' : 'border-rule-strong bg-paper/60'
                }`}
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <CWIcon name="upload" className="w-4 h-4 text-ink-2 shrink-0" />
                    <span className="text-[12px] text-ink-2 truncate">
                      {proofFile ? proofFile.name : 'Choose PDF, PNG, or JPG referral proof'}
                    </span>
                  </div>
                  {proofFile && (
                    <button
                      type="button"
                      onClick={() => setProofFile(null)}
                      className="font-mono text-[11px] text-signal hover:underline shrink-0 cursor-pointer"
                    >
                      Remove
                    </button>
                  )}
                </div>
                <input
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg"
                  onChange={(e) => setProofFile(e.target.files?.[0] || null)}
                  className="mt-3 block w-full text-[12px] font-mono text-ink-2 file:mr-3 file:py-1.5 file:px-3 file:border file:border-ink file:bg-paper-2 file:text-ink file:font-mono file:text-[11px] file:uppercase file:tracking-wider file:cursor-pointer"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="mt-2 inline-flex items-center justify-center gap-2 px-4 py-3 bg-ink text-paper text-[13px] font-medium hover:bg-ink-2 disabled:opacity-50 transition-colors cursor-pointer"
            >
              {submitting ? 'Submitting...' : 'Submit Access Request'}
            </button>
          </form>
        </section>

        {/* Right: Outgoing Requests List */}
        <section className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-rule">
            <div className="flex items-baseline gap-2.5">
              <h2 className="font-serif text-[26px] text-ink">Outgoing requests</h2>
              <span className="font-mono text-[12px] text-ink-3 tnum">({requests.length})</span>
            </div>

            <div className="inline-flex border border-rule bg-paper-2 p-0.5">
              {['all', 'pending', 'approved', 'denied', 'expired'].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStatusFilter(st)}
                  className={`px-2.5 py-1 font-mono text-[11px] uppercase tracking-wider transition-colors cursor-pointer ${
                    statusFilter === st
                      ? 'bg-ink text-paper'
                      : 'text-ink-2 hover:text-ink'
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
          </div>

          {errorMsg && (
            <div className="border-l-2 border-signal bg-signal-soft px-4 py-3 text-[13px] text-signal">
              {errorMsg}
            </div>
          )}

          {loading ? (
            <div className="p-8 bg-paper-2 border border-rule text-center text-[13px] font-mono text-ink-3">
              Loading outgoing requests...
            </div>
          ) : filteredRequests.length === 0 ? (
            <div className="p-10 bg-paper-2 border border-rule text-center text-[13px] text-ink-2">
              No {statusFilter === 'all' ? '' : `${statusFilter} `}outgoing access requests from your hospital yet.
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              {filteredRequests.map((req) => (
                <article
                  key={req.request_id}
                  className="bg-paper-2 border border-rule p-5 flex flex-wrap items-center justify-between gap-4 hover:border-ink transition-colors"
                >
                  <div className="flex flex-col gap-1.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <StatusChip status={req.status} />
                      <span className="font-mono text-[11px] text-ink-3">
                        ID: {req.request_id.slice(0, 8)}...
                      </span>
                      {req.created_at && (
                        <span className="font-mono text-[11px] text-ink-3">
                          {new Date(req.created_at).toLocaleString()}
                        </span>
                      )}
                    </div>
                    <p className="text-[14px] text-ink">{req.reason}</p>
                    {req.expires_at && (
                      <p className="font-mono text-[11px] text-ink-2">
                        Expires: {new Date(req.expires_at).toLocaleString()}
                      </p>
                    )}
                  </div>

                  {req.status === 'approved' && req.patient_id && (
                    <Link
                      to={`/patients/${req.patient_id}`}
                      className="inline-flex items-center gap-1.5 px-4 py-2 bg-ink text-paper text-[12px] font-medium hover:bg-ink-2 transition-colors shrink-0"
                    >
                      <span>Open Record</span>
                      <CWIcon name="chevronRight" className="w-3.5 h-3.5" />
                    </Link>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
