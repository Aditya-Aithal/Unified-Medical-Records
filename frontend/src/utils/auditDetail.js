export function formatAuditValue(val) {
  if (val === null || val === undefined) return 'null';
  if (typeof val === 'object') return JSON.stringify(val);
  return String(val);
}

/**
 * Parse an audit log `detail` field into structured field-level changes when it
 * holds an update diff JSON string, or fall back to raw text.
 */
export function parseAuditDetail(detail) {
  if (!detail) {
    return { changes: [], rawText: null };
  }

  try {
    const parsed = JSON.parse(detail);

    // Format: { "<field>": { "old": ..., "new": ... }, ... }
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      const changes = [];
      for (const [field, diff] of Object.entries(parsed)) {
        if (diff && typeof diff === 'object' && ('old' in diff || 'new' in diff)) {
          changes.push({
            field,
            oldVal: formatAuditValue(diff.old),
            newVal: formatAuditValue(diff.new),
          });
        }
      }
      if (changes.length > 0) {
        return { changes, rawText: null };
      }
    }

    // Format fallback: [ { "field": ..., "old": ..., "new": ... } ]
    if (Array.isArray(parsed)) {
      const changes = parsed
        .filter((entry) => entry && typeof entry === 'object' && 'field' in entry)
        .map((entry) => ({
          field: String(entry.field),
          oldVal: formatAuditValue(entry.old),
          newVal: formatAuditValue(entry.new),
        }));
      if (changes.length > 0) {
        return { changes, rawText: null };
      }
    }
  } catch {
    // Plain non-JSON string
  }

  return { changes: [], rawText: String(detail) };
}
