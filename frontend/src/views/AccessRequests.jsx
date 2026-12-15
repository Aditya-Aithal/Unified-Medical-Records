import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  getIncomingAccessRequests,
  decideAccessRequest,
  getAccessRequestProofBlob,
} from '../api/client';
import { useAuth } from '../context/AuthContext';
import { CWIcon, Chip, StatusChip } from '../components/ChartwellUI';

function MatchBadge({ label, value }) {
  const tone =
    value === true ? 'ok' : value === false ? 'signal' : 'muted';
  const text =
    value === true ? 'Match' : value === false ? 'Mismatch' : 'Not provided';

  return (
    <div className="flex items-center justify-between gap-2 py-1.5 border-b border-rule last:border-b-0">
      <span className="text-[12px] text-ink-2">{label}</span>
      <Chip tone={tone}>{text}</Chip>
    </div>
  );
}

export default function AccessRequests() {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';

  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [actionMsg, setActionMsg] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  const [durations, setDurations] = useState({});
  const [decidingId, setDecidingId] = useState(null);
  const [proofUrls, setProofUrls] = useState({});
  const [proofLoading, setProofLoading] = useState({});
  const [proofErrors, setProofErrors] = useState({});
  const proofUrlsRef = useRef({});

  useEffect(() => {
    proofUrlsRef.current = proofUrls;
  }, [proofUrls]);

  useEffect(() => {
    return () => {
      Object.values(proofUrlsRef.current).forEach((u) => {
        if (u) URL.revokeObjectURL(u);
      });
    };
  }, []);

  const loadRequests = useCallback(async () => {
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
    loadRequests();
  }, [loadRequests]);

  const handleDecision = async (requestId, action) => {
    setDecidingId(requestId);
    setActionMsg('');
    setErrorMsg('');
    try {
      const durationHours = parseInt(durations[requestId] || '24', 10);
      await decideAccessRequest(
        requestId,
        action,
        action === 'approve' ? Math.min(168, Math.max(1, durationHours || 24)) : undefined
      );
      setActionMsg(
        action === 'approve'
          ? 'Request approved.'
          : 'Request denied.'
      );
      await loadRequests();
    } catch (err) {
      setErrorMsg(err.message || `Failed to ${action} request.`);
    } finally {
      setDecidingId(null);
    }
  };

  const handleViewProof = async (requestId) => {
    if (proofUrls[requestId]) {
      URL.revokeObjectURL(proofUrls[requestId]);
      setProofUrls((prev) => {
        const next = { ...prev };
        delete next[requestId];
        return next;
      });
      return;
    }

    setProofLoading((prev) => ({ ...prev, [requestId]: true }));
    setProofErrors((prev) => ({ ...prev, [requestId]: '' }));
    try {
      const blob = await getAccessRequestProofBlob(requestId);
      const url = URL.createObjectURL(blob);
      setProofUrls((prev) => ({ ...prev, [requestId]: url }));
    } catch (err) {
      setProofErrors((prev) => ({
        ...prev,
        [requestId]: err.message || 'No proof attached or unavailable.',
      }));
    } finally {
      setProofLoading((prev) => ({ ...prev, [requestId]: false }));
    }
  };

  const filteredRequests =
    statusFilter === 'all' ? requests : requests.filter((r) => r.status === statusFilter);

  return (
    <main className="mx-auto max-w-[1440px] px-6 sm:px-10 py-8 flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4 pb-6 border-b border-rule">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">
            Cross-Hospital Authorization
          </span>
          <h1 className="font-serif text-[34px] leading-tight text-ink mt-1">Access requests</h1>
          <p className="text-[13px] text-ink-2 mt-1">
            Review incoming requests for temporary read-only record access and grant or deny authorization.
          </p>
        </div>

        <div className="inline-flex border border-rule bg-paper-2 p-0.5">
          {['all', 'pending', 'approved', 'denied', 'expired'].map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`px-2.5 py-1 font-mono text-[11px] uppercase tracking-wider transition-colors cursor-pointer ${
                statusFilter === st ? 'bg-ink text-paper' : 'text-ink-2 hover:text-ink'
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </header>

      {errorMsg && (
        <div role="alert" className="border-l-2 border-signal bg-signal-soft px-4 py-3 text-[13px] text-signal">
          {errorMsg}
        </div>
      )}

      {actionMsg && (
        <div
          role="status"
          className="border-l-2 border-ok bg-success-container text-on-success-container px-4 py-3 text-[13px] font-mono"
        >
          {actionMsg}
        </div>
      )}

      {loading ? (
        <div className="p-10 bg-paper-2 border border-rule text-center font-mono text-[13px] text-ink-3">
          Loading access requests...
        </div>
      ) : filteredRequests.length === 0 ? (
        <section className="bg-paper-2 border border-rule p-12 flex flex-col items-center text-center gap-3">
          <CWIcon name="shield" className="w-7 h-7 text-ink-3" />
          <h2 className="font-serif text-[24px] text-ink">No incoming access requests</h2>
          <p className="text-[13px] text-ink-2 max-w-md">
            When a doctor at another hospital submits a matched request for access, it will appear here for review.
          </p>
        </section>
      ) : (
        <div className="flex flex-col gap-5">
          {filteredRequests.map((req) => {
            const ai = req.ai_check;
            const duration = durations[req.request_id] ?? '24';
            const hasProofOpen = Boolean(proofUrls[req.request_id]);
            const scorePct = ai ? Math.max(0, Math.min(100, Math.round(ai.score * 100))) : 0;

            return (
              <article
                key={req.request_id}
                className="bg-paper-2 border border-rule p-6 grid grid-cols-1 lg:grid-cols-12 gap-6"
              >
                {/* Left Column: Request details + Proof + Decision */}
                <div className="lg:col-span-7 flex flex-col gap-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-rule">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <StatusChip status={req.status} />
                      <span className="font-mono text-[12px] font-semibold text-ink">
                        {req.requesting_hospital}
                      </span>
                      <span className="text-[12px] text-ink-3 font-mono">
                        Requested by: {req.requested_by}
                      </span>
                    </div>
                    {req.created_at && (
                      <span className="font-mono text-[11px] text-ink-3">
                        {new Date(req.created_at).toLocaleString()}
                      </span>
                    )}
                  </div>

                  {req.patient_name && (
                    <div className="text-[13px] text-ink-2">
                      For patient:{' '}
                      <span className="font-medium text-ink">{req.patient_name}</span>
                    </div>
                  )}

                  <div>
                    <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                      Stated clinical reason
                    </span>
                    <p className="text-[14px] text-ink mt-1 leading-relaxed">{req.reason}</p>
                  </div>

                  {req.expires_at && (
                    <p className="font-mono text-[12px] text-ink-2">
                      Access expires: {new Date(req.expires_at).toLocaleString()}
                    </p>
                  )}

                  {/* Proof inspection button + inline decrypted image */}
                  <div className="flex flex-col gap-3">
                    <div className="flex flex-wrap items-center gap-3">
                      <button
                        type="button"
                        onClick={() => handleViewProof(req.request_id)}
                        disabled={proofLoading[req.request_id]}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-ink bg-paper text-[12px] font-medium text-ink hover:bg-paper-2 transition-colors cursor-pointer"
                      >
                        <CWIcon name="eye" className="w-3.5 h-3.5" />
                        <span>
                          {proofLoading[req.request_id]
                            ? 'Loading proof...'
                            : hasProofOpen
                            ? 'Hide proof'
                            : 'View proof'}
                        </span>
                      </button>
                      {proofErrors[req.request_id] && (
                        <span className="text-[12px] text-signal font-mono">
                          {proofErrors[req.request_id]}
                        </span>
                      )}
                    </div>

                    {hasProofOpen && (
                      <div className="border border-rule bg-white p-2 max-w-lg">
                        <img
                          src={proofUrls[req.request_id]}
                          alt="Supporting proof page 1"
                          className="w-full h-auto block"
                        />
                      </div>
                    )}
                  </div>

                  {/* Decision Controls for patient / hospital_admin on pending requests */}
                  {!isAdmin && req.status === 'pending' && (
                    <div className="pt-4 border-t border-rule flex flex-wrap items-center gap-3">
                      <label className="flex items-center gap-2 font-mono text-[12px] text-ink">
                        <span className="text-ink-3 uppercase text-[10px] tracking-wider">
                          Duration (hours):
                        </span>
                        <input
                          type="number"
                          min={1}
                          max={168}
                          value={duration}
                          onChange={(e) =>
                            setDurations((prev) => ({
                              ...prev,
                              [req.request_id]: e.target.value,
                            }))
                          }
                          className="w-16 px-2 py-1 border border-rule bg-paper font-mono text-[12px] text-ink tnum focus:outline-none focus:border-ink"
                        />
                      </label>

                      <div className="flex items-center gap-1">
                        {[
                          { hours: '24', label: '1 day' },
                          { hours: '72', label: '3 days' },
                          { hours: '168', label: '7 days' },
                        ].map((preset) => (
                          <button
                            key={preset.hours}
                            type="button"
                            onClick={() =>
                              setDurations((prev) => ({
                                ...prev,
                                [req.request_id]: preset.hours,
                              }))
                            }
                            className={`px-2 py-1 font-mono text-[11px] border cursor-pointer ${
                              String(duration) === preset.hours
                                ? 'bg-ink text-paper border-ink'
                                : 'bg-paper text-ink-2 border-rule hover:border-ink'
                            }`}
                          >
                            {preset.label}
                          </button>
                        ))}
                      </div>

                      <div className="flex items-center gap-2 ml-auto">
                        <button
                          type="button"
                          disabled={decidingId === req.request_id}
                          onClick={() => handleDecision(req.request_id, 'approve')}
                          className="px-4 py-2 bg-ink text-paper text-[12px] font-medium hover:bg-ink-2 disabled:opacity-50 transition-colors cursor-pointer"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          disabled={decidingId === req.request_id}
                          onClick={() => handleDecision(req.request_id, 'deny')}
                          className="px-4 py-2 border border-signal text-signal bg-paper text-[12px] font-medium hover:bg-signal-soft disabled:opacity-50 transition-colors cursor-pointer"
                        >
                          Deny
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                {/* Right Column: Advisory AI Document Check */}
                <div className="lg:col-span-5 bg-paper border border-rule p-5 flex flex-col gap-3">
                  <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-rule">
                    <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                      AI document check
                    </span>
                    <Chip tone="warn">Advisory, not proof</Chip>
                  </div>

                  <p className="font-mono text-[11px] text-ink-3">
                    AI document check: advisory, not proof
                  </p>

                  {ai ? (
                    <>
                      <div className="flex flex-col gap-1.5">
                        <div className="flex items-center justify-between font-mono text-[12px]">
                          <span className="text-ink-2">Automated field comparison</span>
                          <span className="font-semibold text-ink tnum">
                            Score: {(ai.score ?? 0).toFixed(2)}
                          </span>
                        </div>
                        <div className="h-1.5 w-full bg-paper-2 border border-rule overflow-hidden">
                          <div
                            className={`h-full ${
                              ai.score >= 0.7 ? 'bg-ok' : ai.score >= 0.4 ? 'bg-warn' : 'bg-signal'
                            }`}
                            style={{ width: `${scorePct}%` }}
                          />
                        </div>
                      </div>

                      <div className="mt-1">
                        <MatchBadge label="Name" value={ai.name_match} />
                        <MatchBadge label="Date of birth" value={ai.dob_match} />
                        <MatchBadge label="External ID" value={ai.id_match} />
                      </div>

                      {ai.notes && (
                        <p className="mt-1 text-[12px] text-ink-2 leading-relaxed border-t border-rule pt-2.5">
                          {ai.notes}
                        </p>
                      )}
                    </>
                  ) : (
                    <p className="text-[12px] text-ink-3">
                      No supporting proof document was attached to this request.
                    </p>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </main>
  );
}
