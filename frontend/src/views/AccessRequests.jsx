import React, { useState, useEffect, useCallback } from 'react';
import {
  decideAccessRequest,
  getAccessRequestProofBlob,
  getIncomingAccessRequests,
} from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function AccessRequests() {
  const { isAdmin } = useAuth();
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [actionMsg, setActionMsg] = useState('');

  const [durations, setDurations] = useState({});
  const [decidingId, setDecidingId] = useState(null);

  const [proofUrls, setProofUrls] = useState({});
  const [proofLoadingId, setProofLoadingId] = useState(null);

  const loadIncoming = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await getIncomingAccessRequests();
      setRequests(data?.items || []);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load incoming access requests.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadIncoming();
  }, [loadIncoming]);

  useEffect(() => {
    return () => {
      Object.values(proofUrls).forEach((url) => URL.revokeObjectURL(url));
    };
  }, [proofUrls]);

  const handleDecision = async (requestId, action) => {
    setDecidingId(requestId);
    setErrorMsg('');
    setActionMsg('');
    try {
      const hours = durations[requestId] || 24;
      const res = await decideAccessRequest(requestId, action, hours);
      setActionMsg(`Request ${res.status}.`);
      await loadIncoming();
    } catch (err) {
      setErrorMsg(err.message || `Failed to ${action} request.`);
    } finally {
      setDecidingId(null);
    }
  };

  const handleToggleProof = async (requestId) => {
    if (proofUrls[requestId]) {
      URL.revokeObjectURL(proofUrls[requestId]);
      setProofUrls((prev) => {
        const next = { ...prev };
        delete next[requestId];
        return next;
      });
      return;
    }
    setProofLoadingId(requestId);
    setErrorMsg('');
    try {
      const blob = await getAccessRequestProofBlob(requestId);
      const url = URL.createObjectURL(blob);
      setProofUrls((prev) => ({ ...prev, [requestId]: url }));
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load proof document.');
    } finally {
      setProofLoadingId(null);
    }
  };

  const statusBadgeClass = (status) => {
    switch (status) {
      case 'approved':
        return 'bg-success-container text-on-success-container';
      case 'denied':
        return 'bg-high-container text-on-high-container';
      case 'expired':
        return 'bg-light-surface-container text-light-on-surface-variant';
      default:
        return 'bg-low-container text-on-low-container';
    }
  };

  const matchPill = (val) => {
    if (val === null || val === undefined) {
      return (
        <span className="px-2 py-0.5 rounded bg-light-surface-container text-light-on-surface-variant font-mono text-xs">
          N/A
        </span>
      );
    }
    return val ? (
      <span className="px-2 py-0.5 rounded bg-success-container text-on-success-container font-mono text-xs font-semibold">
        Match
      </span>
    ) : (
      <span className="px-2 py-0.5 rounded bg-high-container text-on-high-container font-mono text-xs font-semibold">
        Mismatch
      </span>
    );
  };

  return (
    <main className="w-full max-w-5xl px-page-margin py-gutter-xl flex flex-col gap-gutter-xl">
      <div>
        <h1 className="font-headline text-headline-lg font-bold text-light-on-surface">
          Access requests
        </h1>
        <p className="font-body text-body-md text-light-on-surface-variant">
          Review cross-hospital requests for temporary read-only record access.
        </p>
      </div>

      {errorMsg && (
        <div className="rounded border border-light-error bg-light-error-container px-gutter-md py-gutter-sm text-light-on-error-container font-label text-label-md">
          {errorMsg}
        </div>
      )}

      {actionMsg && (
        <div className="rounded bg-success-container text-on-success-container px-gutter-md py-gutter-sm font-label text-label-md">
          {actionMsg}
        </div>
      )}

      {loading ? (
        <div className="flex flex-col gap-gutter-md">
          {[1, 2].map((i) => (
            <div key={i} className="h-32 rounded bg-light-surface-container animate-pulse" />
          ))}
        </div>
      ) : requests.length === 0 ? (
        <div className="bg-light-surface border border-light-outline-variant rounded-md p-gutter-xl text-center text-light-on-surface-variant font-body text-body-md shadow-sm">
          No incoming access requests at this time.
        </div>
      ) : (
        <div className="flex flex-col gap-gutter-lg">
          {requests.map((req) => (
            <article
              key={req.request_id}
              className="bg-light-surface border border-light-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-md shadow-sm"
            >
              <div className="flex flex-wrap items-start justify-between gap-gutter-md border-b border-light-outline-variant pb-gutter-sm">
                <div className="flex flex-col gap-1">
                  <div className="flex flex-wrap items-center gap-gutter-sm">
                    <h2 className="font-headline text-headline-md font-semibold text-light-on-surface">
                      {req.requesting_hospital}
                    </h2>
                    <span className="font-mono text-mono-sm text-light-on-surface-variant">
                      Requested by: {req.requested_by}
                    </span>
                  </div>
                  {req.patient_name && (
                    <span className="font-label text-label-md text-light-on-surface-variant">
                      Patient: <strong className="text-light-on-surface">{req.patient_name}</strong>
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-gutter-sm">
                  <span
                    className={`px-2.5 py-0.5 rounded-full font-label text-xs uppercase font-bold ${statusBadgeClass(
                      req.status
                    )}`}
                  >
                    {req.status}
                  </span>
                </div>
              </div>

              <div className="flex flex-col gap-1">
                <span className="font-label text-label-md text-light-on-surface font-medium">Reason:</span>
                <p className="font-body text-body-md text-light-on-surface">{req.reason}</p>
                <div className="flex flex-wrap gap-gutter-md font-mono text-mono-sm text-light-on-surface-variant mt-1">
                  <span>Submitted: {req.created_at ? new Date(req.created_at).toLocaleString() : '—'}</span>
                  {req.expires_at && (
                    <span>Expires: {new Date(req.expires_at).toLocaleString()}</span>
                  )}
                </div>
              </div>

              {req.ai_check && (
                <section className="rounded border border-light-outline-variant bg-light-surface-container-low p-gutter-md flex flex-col gap-gutter-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-headline text-title-md font-semibold text-light-on-surface">
                      AI document check: advisory, not proof
                    </span>
                    <span className="font-mono text-mono-md font-bold text-light-primary tabular-nums">
                      Score: {Number(req.ai_check.score).toFixed(2)}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-gutter-md text-body-sm">
                    <span className="flex items-center gap-1.5">
                      <span className="text-light-on-surface-variant">Name:</span>
                      {matchPill(req.ai_check.name_match)}
                    </span>
                    <span className="flex items-center gap-1.5">
                      <span className="text-light-on-surface-variant">Date of birth:</span>
                      {matchPill(req.ai_check.dob_match)}
                    </span>
                    <span className="flex items-center gap-1.5">
                      <span className="text-light-on-surface-variant">External ID:</span>
                      {matchPill(req.ai_check.id_match)}
                    </span>
                  </div>
                  {req.ai_check.notes && (
                    <p className="font-body text-body-sm text-light-on-surface-variant">
                      {req.ai_check.notes}
                    </p>
                  )}
                </section>
              )}

              <div className="flex flex-wrap items-center justify-between gap-gutter-md pt-gutter-xs">
                <div>
                  {req.has_proof && (
                    <button
                      type="button"
                      disabled={proofLoadingId === req.request_id}
                      onClick={() => handleToggleProof(req.request_id)}
                      className="inline-flex items-center gap-1 px-gutter-md py-1.5 rounded border border-light-outline-variant bg-light-surface text-light-on-surface font-label text-label-md hover:bg-light-surface-container-low transition-colors"
                    >
                      <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                        description
                      </span>
                      <span>
                        {proofLoadingId === req.request_id
                          ? 'Loading proof...'
                          : proofUrls[req.request_id]
                          ? 'Hide proof'
                          : 'View proof'}
                      </span>
                    </button>
                  )}
                </div>

                {!isAdmin && req.status === 'pending' && (
                  <div className="flex flex-wrap items-center gap-gutter-sm">
                    <label className="flex items-center gap-1.5 font-label text-label-md text-light-on-surface-variant">
                      <span>Duration (hours):</span>
                      <select
                        value={durations[req.request_id] || 24}
                        onChange={(e) =>
                          setDurations((prev) => ({
                            ...prev,
                            [req.request_id]: Number(e.target.value),
                          }))
                        }
                        className="rounded border border-light-outline-variant bg-light-surface px-2 py-1 font-mono text-mono-sm text-light-on-surface"
                      >
                        <option value={1}>1</option>
                        <option value={6}>6</option>
                        <option value={24}>24</option>
                        <option value={72}>72</option>
                        <option value={168}>168</option>
                      </select>
                    </label>
                    <button
                      type="button"
                      disabled={decidingId === req.request_id}
                      onClick={() => handleDecision(req.request_id, 'approve')}
                      className="px-gutter-md py-1.5 rounded bg-light-primary text-light-on-primary font-label text-label-md hover:bg-light-on-primary-container disabled:opacity-50 transition-colors"
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      disabled={decidingId === req.request_id}
                      onClick={() => handleDecision(req.request_id, 'deny')}
                      className="px-gutter-md py-1.5 rounded border border-high text-high bg-light-surface font-label text-label-md hover:bg-high-container hover:text-on-high-container disabled:opacity-50 transition-colors"
                    >
                      Deny
                    </button>
                  </div>
                )}
              </div>

              {proofUrls[req.request_id] && (
                <div className="border border-light-outline-variant rounded overflow-hidden bg-light-surface-container-low p-2">
                  <img
                    src={proofUrls[req.request_id]}
                    alt="Supporting proof page 1"
                    className="max-h-96 mx-auto object-contain rounded"
                  />
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </main>
  );
}
