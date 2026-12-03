import React, { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { createAccessRequest, getMyAccessRequests } from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function RequestAccess() {
  const { isDoctor } = useAuth();

  const [fullName, setFullName] = useState('');
  const [dateOfBirth, setDateOfBirth] = useState('');
  const [externalId, setExternalId] = useState('');
  const [reason, setReason] = useState('');
  const [proofFile, setProofFile] = useState(null);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [submitSuccess, setSubmitSuccess] = useState('');

  const [requests, setRequests] = useState([]);
  const [loadingList, setLoadingList] = useState(true);
  const [listError, setListError] = useState('');

  const loadOutgoing = useCallback(async () => {
    setLoadingList(true);
    setListError('');
    try {
      const data = await getMyAccessRequests();
      setRequests(data?.items || []);
    } catch (err) {
      setListError(err.message || 'Failed to load outgoing access requests.');
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    loadOutgoing();
  }, [loadOutgoing]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!fullName.trim() || !dateOfBirth || !reason.trim()) {
      setSubmitError('Full name, date of birth, and reason are required.');
      return;
    }
    setSubmitting(true);
    setSubmitError('');
    setSubmitSuccess('');
    try {
      const res = await createAccessRequest({
        full_name: fullName.trim(),
        date_of_birth: dateOfBirth,
        external_id: externalId.trim() || null,
        reason: reason.trim(),
        file: proofFile,
      });
      setSubmitSuccess(`Request submitted (ID: ${res.request_id}, status: ${res.status}).`);
      setFullName('');
      setDateOfBirth('');
      setExternalId('');
      setReason('');
      setProofFile(null);
      loadOutgoing();
    } catch (err) {
      setSubmitError(err.message || 'Failed to submit access request.');
    } finally {
      setSubmitting(false);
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

  return (
    <main className="w-full max-w-6xl px-page-margin py-gutter-xl flex flex-col gap-gutter-xl">
      <div>
        <h1 className="font-headline text-headline-lg font-bold text-light-on-surface">
          Request access
        </h1>
        <p className="font-body text-body-md text-light-on-surface-variant">
          Request time-limited read-only access to a patient record held at another hospital.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-xl items-start">
        {isDoctor && (
          <section className="lg:col-span-5 bg-light-surface border border-light-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-md shadow-sm">
            <h2 className="font-headline text-headline-md font-semibold text-light-on-surface">
              New cross-hospital request
            </h2>

            {submitError && (
              <div className="rounded border border-light-error bg-light-error-container px-gutter-md py-gutter-sm text-light-on-error-container font-label text-label-md">
                {submitError}
              </div>
            )}

            {submitSuccess && (
              <div className="rounded bg-success-container text-on-success-container px-gutter-md py-gutter-sm font-label text-label-md">
                {submitSuccess}
              </div>
            )}

            <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
              <label className="flex flex-col gap-gutter-xs">
                <span className="font-label text-label-md text-light-on-surface font-medium">
                  Patient full name *
                </span>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Test Patient 01"
                  className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                />
              </label>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-md">
                <label className="flex flex-col gap-gutter-xs">
                  <span className="font-label text-label-md text-light-on-surface font-medium">
                    Date of birth *
                  </span>
                  <input
                    type="date"
                    required
                    value={dateOfBirth}
                    onChange={(e) => setDateOfBirth(e.target.value)}
                    className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-mono text-mono-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                  />
                </label>

                <label className="flex flex-col gap-gutter-xs">
                  <span className="font-label text-label-md text-light-on-surface font-medium">
                    External ID (optional)
                  </span>
                  <input
                    type="text"
                    value={externalId}
                    onChange={(e) => setExternalId(e.target.value)}
                    placeholder="e.g. SYN-001"
                    className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-mono text-mono-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                  />
                </label>
              </div>

              <label className="flex flex-col gap-gutter-xs">
                <span className="font-label text-label-md text-light-on-surface font-medium">
                  Clinical reason *
                </span>
                <textarea
                  required
                  rows={3}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="State clinical reason for consult or referral"
                  className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                />
              </label>

              <label className="flex flex-col gap-gutter-xs">
                <span className="font-label text-label-md text-light-on-surface font-medium">
                  Supporting proof document (optional: PDF, PNG, JPG up to 20 MB)
                </span>
                <input
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg"
                  onChange={(e) => setProofFile(e.target.files?.[0] || null)}
                  className="w-full text-body-sm text-light-on-surface-variant file:mr-3 file:py-1.5 file:px-3 file:rounded file:border file:border-light-outline-variant file:bg-light-surface-container-low file:text-light-on-surface file:font-label"
                />
              </label>

              <button
                type="submit"
                disabled={submitting}
                className="w-full inline-flex items-center justify-center px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-lg hover:bg-light-on-primary-container disabled:opacity-50 transition-colors shadow-sm"
              >
                {submitting ? 'Submitting...' : 'Submit Access Request'}
              </button>
            </form>
          </section>
        )}

        <section
          className={`${
            isDoctor ? 'lg:col-span-7' : 'lg:col-span-12'
          } bg-light-surface border border-light-outline-variant rounded-md overflow-hidden shadow-sm`}
        >
          <header className="px-gutter-lg py-gutter-md border-b border-light-outline-variant bg-light-surface-container-low flex items-center justify-between">
            <h2 className="font-headline text-title-md font-semibold text-light-on-surface">
              Outgoing requests
            </h2>
            <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
              {requests.length} total
            </span>
          </header>

          {listError && (
            <div className="p-gutter-md text-light-on-error-container bg-light-error-container font-label text-label-md">
              {listError}
            </div>
          )}

          {loadingList ? (
            <div className="p-gutter-lg flex flex-col gap-2">
              {[1, 2].map((i) => (
                <div key={i} className="h-12 rounded bg-light-surface-container animate-pulse" />
              ))}
            </div>
          ) : requests.length === 0 ? (
            <div className="p-gutter-xl text-center text-light-on-surface-variant font-body text-body-md">
              No outgoing access requests submitted yet.
            </div>
          ) : (
            <div className="divide-y divide-light-outline-variant">
              {requests.map((req) => (
                <div key={req.request_id} className="p-gutter-md flex flex-wrap items-center justify-between gap-gutter-md">
                  <div className="flex flex-col gap-1">
                    <div className="flex items-center gap-gutter-sm">
                      <span className="font-headline text-title-md font-semibold text-light-on-surface">
                        {req.full_name}
                      </span>
                      <span className="font-mono text-mono-sm text-light-on-surface-variant">
                        DOB: {req.date_of_birth}
                      </span>
                    </div>
                    <p className="font-body text-body-sm text-light-on-surface-variant">{req.reason}</p>
                    <div className="flex flex-wrap items-center gap-gutter-md text-xs text-light-on-surface-variant font-mono">
                      <span>Requested: {req.created_at ? new Date(req.created_at).toLocaleString() : '—'}</span>
                      {req.expires_at && (
                        <span>Expires: {new Date(req.expires_at).toLocaleString()}</span>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-gutter-sm">
                    <span
                      className={`px-2 py-0.5 rounded-full font-label text-xs uppercase font-bold ${statusBadgeClass(
                        req.status
                      )}`}
                    >
                      {req.status}
                    </span>
                    {req.status === 'approved' && req.patient_id && (
                      <Link
                        to={`/patients/${req.patient_id}`}
                        className="px-gutter-sm py-1 rounded bg-light-primary text-light-on-primary font-label text-label-md hover:bg-light-on-primary-container transition-colors"
                      >
                        Open Record
                      </Link>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
