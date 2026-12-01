import React, { useState, useEffect, useCallback } from 'react';
import { getItemHistory } from '../api/client';
import { parseAuditDetail } from '../utils/auditDetail';

export default function ItemHistory({ itemId, refreshKey = 0 }) {
  const [expanded, setExpanded] = useState(false);
  const [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [loadedItemId, setLoadedItemId] = useState(null);

  const loadHistory = useCallback(async () => {
    if (!itemId) return;
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await getItemHistory(itemId);
      setEntries(res?.items || []);
      setLoadedItemId(itemId);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load edit history.');
    } finally {
      setLoading(false);
    }
  }, [itemId]);

  useEffect(() => {
    // Reset state when switching items
    setExpanded(false);
    setEntries([]);
    setLoadedItemId(null);
    setErrorMsg('');
  }, [itemId]);

  useEffect(() => {
    if (expanded && (loadedItemId !== itemId || refreshKey > 0)) {
      loadHistory();
    }
  }, [expanded, itemId, loadedItemId, refreshKey, loadHistory]);

  return (
    <div className="pt-gutter-xs border-t border-light-outline-variant/60 mt-gutter-xs">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        className="inline-flex items-center gap-1 font-label text-label-md text-light-primary hover:underline focus-visible:outline-none"
      >
        <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
          {expanded ? 'expand_less' : 'history'}
        </span>
        <span>Edit history</span>
      </button>

      {expanded && (
        <div className="mt-gutter-sm rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-sm flex flex-col gap-gutter-xs">
          {loading ? (
            <p className="font-body text-body-sm text-light-on-surface-variant">Loading history...</p>
          ) : errorMsg ? (
            <p className="font-body text-body-sm text-high">{errorMsg}</p>
          ) : entries.length === 0 ? (
            <p className="font-body text-body-sm text-light-on-surface-variant">
              No edits or status changes recorded for this item.
            </p>
          ) : (
            <ul className="flex flex-col divide-y divide-light-outline-variant/60">
              {entries.map((entry) => {
                const { changes, rawText } = parseAuditDetail(entry.detail);
                return (
                  <li key={entry.id} className="py-1.5 first:pt-0 last:pb-0 flex flex-col gap-1">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-body-sm">
                      <span className="font-mono text-mono-sm text-light-on-surface" title={entry.user_id || ''}>
                        User: {entry.user_id || 'System'}
                      </span>
                      <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                        {entry.timestamp ? new Date(entry.timestamp).toLocaleString() : '—'}
                      </span>
                    </div>
                    {changes.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {changes.map((c, idx) => (
                          <span
                            key={idx}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-light-surface border border-light-outline-variant font-mono text-mono-sm text-light-on-surface"
                          >
                            <span className="font-semibold text-light-primary">{c.field}:</span>
                            <span className="text-light-on-surface-variant line-through">{c.oldVal}</span>
                            <span aria-hidden="true">→</span>
                            <span className="font-semibold">{c.newVal}</span>
                          </span>
                        ))}
                      </div>
                    ) : (
                      <span className="font-body text-body-sm text-light-on-surface-variant">
                        {rawText || 'Updated'}
                      </span>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
