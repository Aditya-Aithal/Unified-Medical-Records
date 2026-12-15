import React, { useState, useEffect, useCallback } from 'react';
import { getItemHistory } from '../api/client';
import { parseAuditDetail } from '../utils/auditDetail';
import { CWIcon, Chip } from './ChartwellUI';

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
    <div className="pt-2 border-t border-rule mt-2">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        className="inline-flex items-center gap-1.5 font-mono text-[12px] uppercase tracking-[.08em] text-ink-2 hover:text-signal-ink transition-colors"
      >
        <CWIcon name="clock" className="w-3.5 h-3.5" />
        <span>Edit history</span>
      </button>

      {expanded && (
        <div className="mt-3 border border-rule-2 bg-paper p-3.5 space-y-2 fadein">
          {loading ? (
            <p className="font-mono text-[12px] text-ink-3">Loading history...</p>
          ) : errorMsg ? (
            <p className="font-mono text-[12px] text-signal-ink">{errorMsg}</p>
          ) : entries.length === 0 ? (
            <p className="font-mono text-[12px] text-ink-3">
              No edits or status changes recorded for this item.
            </p>
          ) : (
            <ul className="list-none space-y-3">
              {entries.map((entry, idx) => {
                const { changes, rawText } = parseAuditDetail(entry.detail);
                const isLast = idx === entries.length - 1;
                return (
                  <li key={entry.id} className="relative pl-5">
                    <span className="absolute left-0 top-1.5 w-2.5 h-2.5 bg-signal" />
                    {!isLast && (
                      <span className="absolute left-[4px] top-4 -bottom-3 w-px bg-rule-2" />
                    )}
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-[11px] text-ink-2 flex items-center gap-2">
                        <span title={entry.user_id || ''}>
                          User: {entry.user_id ? entry.user_id.slice(0, 8) : 'System'}
                        </span>
                        <Chip kind="ink">{entry.action || 'update'}</Chip>
                      </span>
                      <span className="font-mono text-[11px] text-ink-3 tnum">
                        {entry.timestamp ? new Date(entry.timestamp).toLocaleString() : '—'}
                      </span>
                    </div>
                    {changes.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5 mt-1.5">
                        {changes.map((c, cIdx) => (
                          <span
                            key={cIdx}
                            className="inline-flex items-center gap-1.5 px-2 py-0.5 border border-rule-2 bg-paper-2 font-mono text-[12px]"
                          >
                            <span className="text-ink-3">{c.field}</span>
                            <s className="text-ink-3">{c.oldVal}</s>
                            <span aria-hidden="true">→</span>
                            <b className="text-ink">{c.newVal}</b>
                          </span>
                        ))}
                      </div>
                    ) : (
                      <p className="font-mono text-[12px] text-ink-2 mt-1">
                        {rawText || 'Updated'}
                      </p>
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
