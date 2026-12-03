import React, { useState, useEffect, useCallback } from 'react';
import { getAuditLog } from '../api/client';
import { parseAuditDetail } from '../utils/auditDetail';

export default function AuditLog() {
  const [logs, setLogs] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  // Filters
  const [userIdFilter, setUserIdFilter] = useState('');
  const [resourceTypeFilter, setResourceTypeFilter] = useState('all');

  // Pagination
  const [offset, setOffset] = useState(0);
  const limit = 25;

  const fetchLogs = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await getAuditLog({
        user_id: userIdFilter.trim() || undefined,
        resource_type: resourceTypeFilter !== 'all' ? resourceTypeFilter : undefined,
        limit,
        offset,
      });
      setLogs(data?.items || []);
      setTotal(data?.total || 0);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load audit logs.');
    } finally {
      setLoading(false);
    }
  }, [userIdFilter, resourceTypeFilter, offset]);

  useEffect(() => {
    fetchLogs();
  }, [fetchLogs]);

  const handleFilterSubmit = (e) => {
    e.preventDefault();
    setOffset(0);
    fetchLogs();
  };

  const totalPages = Math.ceil(total / limit) || 1;
  const currentPage = Math.floor(offset / limit) + 1;

  const getActionBadgeColor = (action) => {
    switch (action) {
      case 'create':
      case 'read':
        return 'bg-success-container text-on-success-container';
      case 'update':
        return 'bg-light-primary-container text-light-on-primary-container';
      case 'login':
        return 'bg-light-secondary-container text-light-on-secondary-container';
      case 'denied':
      case 'login_failed':
        return 'bg-high-container text-on-high-container font-bold';
      default:
        return 'bg-light-surface-container text-light-on-surface';
    }
  };

  return (
    <main className="w-full max-w-6xl px-page-margin py-gutter-xl flex flex-col gap-gutter-lg">
      <div>
        <h1 className="font-headline text-headline-lg font-bold text-light-on-surface">Audit Log</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">
          Immutable, tamper-evident record of authentication and clinical data access events.
        </p>
      </div>

      {/* Filters Bar */}
      <form
        onSubmit={handleFilterSubmit}
        className="bg-light-surface border border-light-outline-variant rounded-md p-gutter-md flex flex-wrap items-center justify-between gap-gutter-md shadow-sm"
      >
        <div className="flex flex-wrap items-center gap-gutter-md flex-1">
          <label className="flex items-center gap-gutter-sm">
            <span className="font-label text-label-md text-light-on-surface font-medium">User ID:</span>
            <input
              type="text"
              value={userIdFilter}
              onChange={(e) => setUserIdFilter(e.target.value)}
              placeholder="Filter by UUID..."
              className="rounded border border-light-outline-variant bg-light-surface px-gutter-sm py-1 font-mono text-mono-sm text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
            />
          </label>

          <label className="flex items-center gap-gutter-sm">
            <span className="font-label text-label-md text-light-on-surface font-medium">Resource Type:</span>
            <select
              value={resourceTypeFilter}
              onChange={(e) => {
                setResourceTypeFilter(e.target.value);
                setOffset(0);
              }}
              className="rounded border border-light-outline-variant bg-light-surface px-gutter-sm py-1 font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
            >
              <option value="all">All Resources</option>
              <option value="patient">patient</option>
              <option value="document">document</option>
              <option value="lab">lab</option>
              <option value="medication">medication</option>
              <option value="diagnosis">diagnosis</option>
              <option value="timeline">timeline</option>
              <option value="review">review</option>
              <option value="review_queue">review_queue</option>
              <option value="summary">summary</option>
              <option value="user">user</option>
              <option value="hospital">hospital</option>
              <option value="access_request">access_request</option>
              <option value="auth">auth</option>
              <option value="audit_log">audit_log</option>
            </select>
          </label>

          <button
            type="submit"
            className="px-gutter-md py-1 rounded bg-light-surface-container-low text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container font-label text-label-md transition-colors"
          >
            Apply Filters
          </button>
        </div>

        <div className="font-label text-label-md text-light-on-surface-variant tabular-nums">
          Total: <span className="font-semibold text-light-on-surface">{total}</span> event{total === 1 ? '' : 's'}
        </div>
      </form>

      {/* Error Message */}
      {errorMsg && (
        <div className="rounded border border-light-error bg-light-error-container p-gutter-md text-light-on-error-container font-label text-label-md">
          {errorMsg}
        </div>
      )}

      {/* Audit Log Table */}
      <div className="w-full bg-light-surface border border-light-outline-variant rounded-md overflow-hidden shadow-sm">
        {loading ? (
          <div className="p-gutter-xl flex flex-col gap-gutter-sm">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="h-10 bg-light-surface-container animate-pulse rounded" />
            ))}
          </div>
        ) : logs.length === 0 ? (
          <div className="p-gutter-xl text-center text-light-on-surface-variant font-body text-body-md">
            No audit records match the current filters.
          </div>
        ) : (
          <table className="w-full text-left border-collapse">
            <thead className="bg-light-surface-container-low border-b border-light-outline-variant">
              <tr>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                  Timestamp (UTC)
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                  User ID
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                  Action
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                  Resource Type
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                  Resource ID
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                  Detail
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-light-outline-variant">
              {logs.map((entry) => (
                <tr key={entry.id} className="hover:bg-light-surface-container-low/40">
                  <td className="px-gutter-md py-gutter-sm font-mono text-mono-sm text-light-on-surface tabular-nums">
                    {entry.timestamp ? new Date(entry.timestamp).toLocaleString() : '—'}
                  </td>
                  <td className="px-gutter-md py-gutter-sm font-mono text-mono-sm text-light-on-surface-variant">
                    {entry.user_id ? `${entry.user_id.slice(0, 8)}...` : 'System'}
                  </td>
                  <td className="px-gutter-md py-gutter-sm">
                    <span
                      className={`px-2 py-0.5 rounded-full font-label text-xs uppercase tracking-wider ${getActionBadgeColor(
                        entry.action
                      )}`}
                    >
                      {entry.action}
                    </span>
                  </td>
                  <td className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface capitalize">
                    {entry.resource_type || '—'}
                  </td>
                  <td className="px-gutter-md py-gutter-sm font-mono text-mono-sm text-light-on-surface-variant">
                    {entry.resource_id ? `${entry.resource_id.slice(0, 8)}...` : '—'}
                  </td>
                  <td className="px-gutter-md py-gutter-sm font-body text-body-sm text-light-on-surface-variant">
                    {(() => {
                      const { changes, rawText } = parseAuditDetail(entry.detail);
                      if (changes.length > 0) {
                        return (
                          <div className="flex flex-wrap gap-1">
                            {changes.map((c, idx) => (
                              <span
                                key={idx}
                                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-light-surface-container-low border border-light-outline-variant font-mono text-mono-sm text-light-on-surface"
                              >
                                <span className="font-semibold text-light-primary">{c.field}:</span>
                                <span className="text-light-on-surface-variant line-through">{c.oldVal}</span>
                                <span aria-hidden="true">→</span>
                                <span className="font-semibold">{c.newVal}</span>
                              </span>
                            ))}
                          </div>
                        );
                      }
                      return rawText || '—';
                    })()}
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
