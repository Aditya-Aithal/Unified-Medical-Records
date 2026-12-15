import React, { useState, useEffect, useCallback } from 'react';
import { getAuditLog } from '../api/client';
import { parseAuditDetail } from '../utils/auditDetail';
import { CWIcon, Chip } from '../components/ChartwellUI';

export default function AuditLog() {
  const [logs, setLogs] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  const [userIdFilter, setUserIdFilter] = useState('');
  const [resourceTypeFilter, setResourceTypeFilter] = useState('all');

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

  const getActionTone = (action) => {
    switch (action) {
      case 'create':
      case 'read':
        return 'ok';
      case 'update':
        return 'ink';
      case 'login':
        return 'muted';
      case 'denied':
      case 'login_failed':
        return 'signal';
      default:
        return 'muted';
    }
  };

  return (
    <main className="mx-auto max-w-[1440px] px-6 sm:px-10 py-8 flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4 pb-6 border-b border-rule">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">
            Compliance Ledger
          </span>
          <h1 className="font-serif text-[34px] leading-tight text-ink mt-1">Audit Log</h1>
          <p className="inline-flex items-center gap-2 text-[13px] text-ink-2 mt-1">
            <CWIcon name="lock" className="w-3.5 h-3.5 text-ink-3" />
            <span>Append-only · entries cannot be edited or deleted</span>
          </p>
        </div>

        <span className="font-mono text-[12px] text-ink-3 tnum">
          {total} {total === 1 ? 'entry' : 'entries'}
        </span>
      </header>

      {/* Filters Bar */}
      <form
        onSubmit={handleFilterSubmit}
        className="bg-paper-2 border border-rule p-4 flex flex-wrap items-center justify-between gap-4"
      >
        <div className="flex flex-wrap items-center gap-4 flex-1">
          <label className="flex items-center gap-2.5">
            <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
              User ID:
            </span>
            <input
              type="text"
              value={userIdFilter}
              onChange={(e) => setUserIdFilter(e.target.value)}
              placeholder="Filter by UUID..."
              className="bg-paper border border-rule px-3 py-1.5 font-mono text-[12px] text-ink placeholder:text-ink-3 focus:outline-none focus:border-ink"
            />
          </label>

          <label className="flex items-center gap-2.5">
            <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
              Resource Type:
            </span>
            <select
              value={resourceTypeFilter}
              onChange={(e) => {
                setResourceTypeFilter(e.target.value);
                setOffset(0);
              }}
              className="bg-paper border border-rule px-3 py-1.5 text-[12px] font-mono text-ink focus:outline-none focus:border-ink cursor-pointer"
            >
              <option value="all">all</option>
              <option value="patient">patient</option>
              <option value="document">document</option>
              <option value="lab">lab</option>
              <option value="medication">medication</option>
              <option value="diagnosis">diagnosis</option>
              <option value="summary">summary</option>
              <option value="review">review</option>
              <option value="review_queue">review_queue</option>
              <option value="alerts">alerts</option>
              <option value="auth">auth</option>
              <option value="user">user</option>
              <option value="hospital">hospital</option>
              <option value="access_request">access_request</option>
            </select>
          </label>
        </div>

        <button
          type="submit"
          className="px-4 py-1.5 bg-ink text-paper text-[12px] font-medium hover:bg-ink-2 transition-colors cursor-pointer"
        >
          Filter
        </button>
      </form>

      {errorMsg && (
        <div role="alert" className="border-l-2 border-signal bg-signal-soft px-4 py-3 text-[13px] text-signal">
          {errorMsg}
        </div>
      )}

      <section className="bg-paper-2 border border-rule overflow-hidden">
        {loading ? (
          <div className="p-10 text-center font-mono text-[13px] text-ink-3">
            Loading audit events...
          </div>
        ) : logs.length === 0 ? (
          <div className="p-10 text-center text-[13px] text-ink-2">
            No audit events matched the selected filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-rule text-[10px] font-mono uppercase tracking-[0.12em] text-ink-3">
                  <th scope="col" className="px-4 py-3">Timestamp</th>
                  <th scope="col" className="px-4 py-3">User ID</th>
                  <th scope="col" className="px-4 py-3">Action</th>
                  <th scope="col" className="px-4 py-3">Resource Type</th>
                  <th scope="col" className="px-4 py-3">Resource ID</th>
                  <th scope="col" className="px-4 py-3">Detail</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((entry) => {
                  const { changes, rawText } = parseAuditDetail(entry.detail);
                  return (
                    <tr key={entry.id} className="rowx border-t border-rule align-top">
                      <td className="px-4 py-3 font-mono text-[11px] text-ink-2 tnum whitespace-nowrap">
                        {entry.timestamp ? new Date(entry.timestamp).toLocaleString() : '—'}
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-ink-3 whitespace-nowrap">
                        {entry.user_id ? `${entry.user_id.slice(0, 8)}...` : 'System'}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <Chip tone={getActionTone(entry.action)}>{entry.action}</Chip>
                      </td>
                      <td className="px-4 py-3 font-mono text-[12px] text-ink whitespace-nowrap">
                        {entry.resource_type || '—'}
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-ink-3 whitespace-nowrap">
                        {entry.resource_id ? `${entry.resource_id.slice(0, 8)}...` : '—'}
                      </td>
                      <td className="px-4 py-3 text-[12px] text-ink-2">
                        {changes.length > 0 ? (
                          <div className="flex flex-wrap gap-1.5">
                            {changes.map((c, idx) => (
                              <span
                                key={idx}
                                className="inline-flex items-center gap-1 px-2 py-0.5 bg-paper border border-rule font-mono text-[11px] text-ink"
                              >
                                <span className="font-semibold">{c.field}:</span>
                                <span className="text-ink-3 line-through">{c.oldVal}</span>
                                <span aria-hidden="true">→</span>
                                <span className="font-semibold text-ok">{c.newVal}</span>
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="font-mono text-[11px] break-all">
                            {rawText || '—'}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {total > limit && (
          <div className="px-4 py-3 bg-paper border-t border-rule flex items-center justify-between">
            <span className="font-mono text-[11px] text-ink-3 tnum">
              Showing {offset + 1} – {Math.min(offset + limit, total)} of {total} (Page {currentPage} of {totalPages})
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - limit))}
                className="px-3 py-1 border border-rule bg-paper-2 font-mono text-[11px] text-ink hover:border-ink disabled:opacity-40 cursor-pointer"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={offset + limit >= total}
                onClick={() => setOffset(offset + limit)}
                className="px-3 py-1 border border-rule bg-paper-2 font-mono text-[11px] text-ink hover:border-ink disabled:opacity-40 cursor-pointer"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </section>
    </main>
  );
}
