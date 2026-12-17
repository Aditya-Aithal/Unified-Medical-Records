import React, { useCallback, useEffect, useState } from 'react';
import { askPlan, createPlan, getPlanImageBlob, getPlans, updatePlan } from '../api/client';
import AnnotatedImage from './AnnotatedImage';
import AskChat from './AskChat';
import { Chip, CWIcon } from './ChartwellUI';

const inputCls =
  'w-full bg-paper border border-rule px-3 py-2 text-[14px] text-ink placeholder:text-ink-3 focus:outline-none focus:border-ink';
const labelCls = 'font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3';
const btnPrimary =
  'inline-flex items-center gap-2 border-2 border-signal bg-signal text-paper-2 px-4 py-2 font-semibold text-[14px] hover:bg-signal-ink disabled:opacity-50';
const btnGhost =
  'inline-flex items-center gap-2 border-2 border-ink px-4 py-2 font-semibold text-[14px] hover:bg-paper-3 disabled:opacity-50';

const TOOLS = [
  { key: 'rect', label: 'Rectangle' },
  { key: 'ellipse', label: 'Circle' },
  { key: 'arrow', label: 'Arrow' },
];

/** Loads the encrypted scan as a blob URL and revokes it on change/unmount. */
function useImageUrl(planId) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    if (!planId) return undefined;
    let revoked = false;
    let objectUrl = '';
    getPlanImageBlob(planId)
      .then((blob) => {
        if (revoked) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => setUrl(''));
    return () => {
      revoked = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [planId]);
  return url;
}

function PlanViewer({ plan, canEdit, onEdit, onTogglePublish, busy }) {
  const url = useImageUrl(plan.plan_id);
  const [hover, setHover] = useState(null);
  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] fadein">
      <div>
        <div className="flex flex-wrap items-center gap-3 mb-3">
          <h2 className="font-serif text-[34px] leading-[1.05]">{plan.procedure_name}</h2>
          <Chip kind={plan.status === 'published' ? 'ok' : 'mute'}>{plan.status}</Chip>
        </div>
        {url ? (
          <AnnotatedImage src={url} annotations={plan.annotations} selectedId={hover} onSelect={setHover} />
        ) : (
          <p className="font-mono text-[12px] text-ink-3">Loading scan…</p>
        )}
        {canEdit && (
          <div className="flex gap-3 mt-4">
            <button type="button" className={btnGhost} onClick={onEdit}>
              <CWIcon name="edit" className="w-4 h-4" /> Edit
            </button>
            <button type="button" className={btnPrimary} disabled={busy} onClick={onTogglePublish}>
              {plan.status === 'published' ? 'Unpublish' : 'Publish to patient'}
            </button>
          </div>
        )}
      </div>
      <div className="space-y-6">
        <section>
          <h3 className={labelCls}>Procedure explained</h3>
          <p className="mt-2 text-[15px] whitespace-pre-wrap">{plan.description || 'No explanation added.'}</p>
          <p className="mt-2 font-mono text-[11px] text-ink-3">
            By {plan.author || 'unknown'} · {new Date(plan.updated_at).toLocaleDateString()}
          </p>
        </section>
        {plan.annotations.length > 0 && (
          <section>
            <h3 className={labelCls}>Marked on the scan</h3>
            <ol className="mt-2 space-y-1.5">
              {plan.annotations.map((a, i) => (
                <li key={a.id}>
                  <button
                    type="button"
                    onClick={() => setHover(a.id === hover ? null : a.id)}
                    className={`w-full text-left flex gap-3 px-2 py-1.5 border ${a.id === hover ? 'border-ink bg-paper-3' : 'border-transparent hover:border-rule'}`}
                  >
                    <span className="font-mono font-bold text-signal">{i + 1}</span>
                    <span className="text-[14px]">{a.label || '(no label)'}</span>
                  </button>
                </li>
              ))}
            </ol>
          </section>
        )}
        {plan.status === 'published' ? (
          <AskChat
            label="Ask about this plan"
            subtitle="Answers start from what your doctor wrote above. General information is labelled."
            starters={['What will happen during this procedure?', 'What do the marked areas mean?']}
            ask={(q, history) => askPlan(plan.plan_id, q, history)}
          />
        ) : (
          <p className="font-mono text-[12px] text-ink-3">Publish this plan to let the patient view it and ask questions.</p>
        )}
      </div>
    </div>
  );
}

function PlanEditor({ patientId, plan, onSaved, onCancel }) {
  const editing = Boolean(plan);
  const existingUrl = useImageUrl(editing ? plan.plan_id : null);
  const [file, setFile] = useState(null);
  const [localUrl, setLocalUrl] = useState('');
  const [name, setName] = useState(plan?.procedure_name || '');
  const [description, setDescription] = useState(plan?.description || '');
  const [annotations, setAnnotations] = useState(plan?.annotations || []);
  const [tool, setTool] = useState('rect');
  const [selectedId, setSelectedId] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!file) return undefined;
    const u = URL.createObjectURL(file);
    setLocalUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);

  const imageUrl = editing ? existingUrl : localUrl;
  const setLabel = (id, label) => setAnnotations((list) => list.map((a) => (a.id === id ? { ...a, label } : a)));

  const save = async (publish) => {
    setError('');
    if (!name.trim()) return setError('Give the procedure a name.');
    if (!editing && !file) return setError('Choose a scan image first.');
    setSaving(true);
    try {
      const saved = editing
        ? await updatePlan(plan.plan_id, {
            procedure_name: name,
            description,
            annotations,
            status: publish ? 'published' : plan.status,
          })
        : await createPlan(patientId, { procedure_name: name, description, annotations, publish, file });
      onSaved(saved);
    } catch (err) {
      setError(err.message || 'Could not save plan.');
      setSaving(false);
    }
  };

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] fadein">
      <div>
        {!editing && !file ? (
          <label className="block border-2 border-dashed border-ink px-8 py-16 text-center cursor-pointer hover:bg-paper-2">
            <CWIcon name="upload" className="w-8 h-8 mx-auto" />
            <span className="block font-serif text-[28px] mt-3">Choose a scan</span>
            <span className="block text-ink-2">X-ray, CT or MRI image · PNG or JPG · up to 20 MB</span>
            <input
              type="file"
              accept=".png,.jpg,.jpeg"
              className="sr-only"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </label>
        ) : (
          <>
            <div role="toolbar" aria-label="Annotation tools" className="flex flex-wrap items-center gap-2 mb-3">
              <span className={labelCls}>Draw</span>
              {TOOLS.map((t) => (
                <button
                  key={t.key}
                  type="button"
                  aria-pressed={tool === t.key}
                  onClick={() => setTool(t.key)}
                  className={`border-2 px-3 py-1 text-[13px] font-semibold ${tool === t.key ? 'border-ink bg-ink text-paper-2' : 'border-ink hover:bg-paper-3'}`}
                >
                  {t.label}
                </button>
              ))}
              <span className="text-[12px] text-ink-3">Drag on the image to mark an area.</span>
            </div>
            {imageUrl ? (
              <AnnotatedImage
                src={imageUrl}
                annotations={annotations}
                tool={tool}
                selectedId={selectedId}
                onSelect={setSelectedId}
                onDraw={(a) => {
                  setAnnotations((list) => [...list, a]);
                  setSelectedId(a.id);
                }}
              />
            ) : (
              <p className="font-mono text-[12px] text-ink-3">Loading scan…</p>
            )}
          </>
        )}
      </div>

      <div className="space-y-4">
        <label className="flex flex-col gap-1.5">
          <span className={labelCls}>Procedure name *</span>
          <input
            value={name}
            maxLength={256}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Laparoscopic pyelolithotomy"
            className={inputCls}
          />
        </label>
        <label className="flex flex-col gap-1.5">
          <span className={labelCls}>Explain the procedure (the patient will read this)</span>
          <textarea
            rows={6}
            maxLength={5000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="What will be done, why, and what the patient can expect."
            className={inputCls}
          />
        </label>

        <div>
          <h3 className={labelCls}>Marked areas ({annotations.length})</h3>
          {annotations.length === 0 && <p className="text-[13px] text-ink-3 mt-1">None yet.</p>}
          <ol className="mt-2 space-y-2">
            {annotations.map((a, i) => (
              <li key={a.id} className={`flex items-center gap-2 border px-2 py-1.5 ${a.id === selectedId ? 'border-ink' : 'border-rule'}`}>
                <span className="font-mono font-bold text-signal w-5">{i + 1}</span>
                <span className="font-mono text-[10px] uppercase text-ink-3 w-14">{a.type}</span>
                <input
                  value={a.label}
                  maxLength={200}
                  autoFocus={a.id === selectedId && !a.label}
                  onFocus={() => setSelectedId(a.id)}
                  onChange={(e) => setLabel(a.id, e.target.value)}
                  placeholder="Label, e.g. Stone, 12 mm"
                  aria-label={`Label for mark ${i + 1}`}
                  className="flex-1 bg-transparent text-[14px] focus:outline-none"
                />
                <button
                  type="button"
                  aria-label={`Remove mark ${i + 1}`}
                  onClick={() => setAnnotations((list) => list.filter((x) => x.id !== a.id))}
                  className="text-ink-3 hover:text-signal"
                >
                  <CWIcon name="close" className="w-4 h-4" />
                </button>
              </li>
            ))}
          </ol>
        </div>

        {error && (
          <p role="alert" className="border-l-4 border-signal bg-signal-wash px-3 py-2 text-signal-ink font-mono text-[12px]">
            {error}
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          <button type="button" className={btnPrimary} disabled={saving} onClick={() => save(true)}>
            {editing && plan.status === 'published' ? 'Save changes' : 'Save & publish'}
          </button>
          {!(editing && plan.status === 'published') && (
            <button type="button" className={btnGhost} disabled={saving} onClick={() => save(false)}>
              Save as draft
            </button>
          )}
          <button type="button" className={btnGhost} disabled={saving} onClick={onCancel}>
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}

export default function SurgicalPlans({ patientId, canEdit }) {
  const [plans, setPlans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedId, setSelectedId] = useState(null);
  const [mode, setMode] = useState('view'); // 'view' | 'create' | 'edit'
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    async (selectId) => {
      setLoading(true);
      try {
        const data = await getPlans(patientId);
        const items = data?.items || [];
        setPlans(items);
        setSelectedId((cur) => selectId || (items.some((p) => p.plan_id === cur) ? cur : items[0]?.plan_id || null));
        setError('');
      } catch (err) {
        setError(err.message || 'Unable to load plans.');
      } finally {
        setLoading(false);
      }
    },
    [patientId]
  );

  useEffect(() => {
    load();
  }, [load]);

  const selected = plans.find((p) => p.plan_id === selectedId) || null;

  const togglePublish = async () => {
    setBusy(true);
    try {
      await updatePlan(selected.plan_id, { status: selected.status === 'published' ? 'draft' : 'published' });
      await load(selected.plan_id);
    } catch (err) {
      setError(err.message || 'Could not update plan.');
    } finally {
      setBusy(false);
    }
  };

  if (mode === 'create' || (mode === 'edit' && selected)) {
    return (
      <PlanEditor
        key={mode + (selected?.plan_id || '')}
        patientId={patientId}
        plan={mode === 'edit' ? selected : null}
        onCancel={() => setMode('view')}
        onSaved={(saved) => {
          setMode('view');
          load(saved.plan_id);
        }}
      />
    );
  }

  return (
    <div className="fadein">
      <div className="flex flex-wrap items-center justify-between gap-4 mb-5">
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Plans">
          {plans.map((p) => (
            <button
              key={p.plan_id}
              role="tab"
              aria-selected={p.plan_id === selectedId}
              type="button"
              onClick={() => setSelectedId(p.plan_id)}
              className={`border-2 px-3 py-1.5 text-[14px] font-semibold ${p.plan_id === selectedId ? 'border-ink bg-ink text-paper-2' : 'border-rule hover:border-ink'}`}
            >
              {p.procedure_name}
              {p.status === 'draft' && <span className="ml-2 font-mono text-[10px] uppercase opacity-70">draft</span>}
            </button>
          ))}
        </div>
        {canEdit && (
          <button type="button" className={btnPrimary} onClick={() => setMode('create')}>
            <CWIcon name="plus" className="w-4 h-4" /> New surgical plan
          </button>
        )}
      </div>

      {error && (
        <p role="alert" className="mb-4 border-l-4 border-signal bg-signal-wash px-3 py-2 text-signal-ink font-mono text-[12px]">
          {error}
        </p>
      )}
      {loading && !selected && <p className="font-mono text-[12px] text-ink-3">Loading plans…</p>}
      {!loading && plans.length === 0 && !error && (
        <p className="text-ink-2 py-10">
          {canEdit ? 'No surgical plans yet. Upload a scan, mark it up and explain the procedure.' : 'Your care team has not shared any surgical plans yet.'}
        </p>
      )}
      {selected && (
        <PlanViewer
          key={selected.plan_id + selected.updated_at}
          plan={selected}
          canEdit={canEdit}
          busy={busy}
          onEdit={() => setMode('edit')}
          onTogglePublish={togglePublish}
        />
      )}
    </div>
  );
}
