import React, { useEffect, useRef, useState } from 'react';

const inputCls =
  'w-full bg-paper border border-rule px-3 py-2 text-[14px] text-ink placeholder:text-ink-3 focus:outline-none focus:border-ink';

/**
 * Patient chat box. `ask(question, history)` must resolve to {answer, disclaimer}.
 * `label` is both the visible heading and the section's aria-label (the Playwright demos select on it).
 */
export default function AskChat({ label, subtitle, starters = [], ask }) {
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [disclaimer, setDisclaimer] = useState('');
  const listRef = useRef(null);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, busy, error]);

  const send = async (text) => {
    const q = text.trim();
    if (!q || busy) return;
    setBusy(true);
    setError('');
    setQuestion('');
    const history = messages.slice(-6).map((m) => ({ role: m.role, text: m.text }));
    setMessages((m) => [...m, { role: 'user', text: q }]);
    try {
      const res = await ask(q, history);
      setDisclaimer(res.disclaimer);
      setMessages((m) => [...m, { role: 'assistant', text: res.answer }]);
    } catch (err) {
      setError(err.message || 'Could not get an answer.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-label={label} className="border-2 border-ink">
      <div className="px-4 py-3 border-b-2 border-ink bg-paper-2">
        <h3 className="font-serif text-[22px] leading-tight">{label}</h3>
        {subtitle && <p className="text-[13px] text-ink-2">{subtitle}</p>}
      </div>
      <div ref={listRef} className="px-4 py-3 space-y-3 max-h-[320px] overflow-y-auto" aria-live="polite">
        {messages.length === 0 && (
          <div className="flex flex-wrap gap-2">
            {starters.map((s) => (
              <button key={s} type="button" onClick={() => send(s)} className="border border-rule px-3 py-1.5 text-[13px] hover:border-ink">
                {s}
              </button>
            ))}
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={m.role === 'user' ? 'text-right' : ''}>
            <span
              className={`inline-block max-w-[90%] px-3 py-2 text-[14px] text-left whitespace-pre-wrap ${
                m.role === 'user' ? 'bg-ink text-paper-2' : 'bg-paper-3 text-ink'
              }`}
            >
              {m.text}
            </span>
          </div>
        ))}
        {busy && <p className="font-mono text-[12px] text-ink-3">Thinking…</p>}
        {error && (
          <p role="alert" className="border-l-4 border-signal bg-signal-wash px-3 py-2 text-signal-ink font-mono text-[12px]">
            {error}
          </p>
        )}
      </div>
      <form
        className="flex gap-2 px-4 pb-3"
        onSubmit={(e) => {
          e.preventDefault();
          send(question);
        }}
      >
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={500}
          placeholder="Type your question…"
          aria-label="Your question"
          className={inputCls}
        />
        <button
          type="submit"
          disabled={busy || !question.trim()}
          className="inline-flex items-center gap-2 border-2 border-signal bg-signal text-paper-2 px-4 py-2 font-semibold text-[14px] hover:bg-signal-ink disabled:opacity-50"
        >
          Ask
        </button>
      </form>
      {disclaimer && <p className="px-4 pb-3 font-mono text-[11px] text-ink-3">{disclaimer}</p>}
    </section>
  );
}
