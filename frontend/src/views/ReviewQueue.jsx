import React, { useState, useEffect, useCallback, useRef } from 'react';
import { Link } from 'react-router-dom';
import { getReviewQueue, reviewItem, getPageImageBlob, getDocument } from '../api/client';
import ItemHistory from '../components/ItemHistory';
import { CWIcon, Chip, ConfidenceMeter } from '../components/ChartwellUI';

export default function ReviewQueue() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [threshold, setThreshold] = useState(0.8);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  const [selectedIndex, setSelectedIndex] = useState(0);
  const selectedItem = items[selectedIndex] || null;

  const [imageUrl, setImageUrl] = useState(null);
  const [imageLoading, setImageLoading] = useState(false);
  const [imageError, setImageError] = useState('');
  const [docDetails, setDocDetails] = useState(null);
  const [currentPage, setCurrentPage] = useState(1);

  const [editFields, setEditFields] = useState({});
  const [initialFields, setInitialFields] = useState({});
  const [savingAction, setSavingAction] = useState(false);
  const [actionSuccessMsg, setActionSuccessMsg] = useState('');
  const [historyRefresh, setHistoryRefresh] = useState(0);

  const pageCacheRef = useRef({});
  const docCacheRef = useRef({});
  const firstInputRef = useRef(null);

  const fetchQueue = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await getReviewQueue({ threshold });
      const queueItems = data?.items || [];
      setItems(queueItems);
      setTotal(data?.total ?? queueItems.length);
      setSelectedIndex(0);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load review queue.');
    } finally {
      setLoading(false);
    }
  }, [threshold]);

  useEffect(() => {
    fetchQueue();
  }, [fetchQueue]);

  useEffect(() => {
    const cache = pageCacheRef.current;
    return () => {
      Object.values(cache).forEach((url) => {
        if (url) URL.revokeObjectURL(url);
      });
    };
  }, []);

  useEffect(() => {
    if (!selectedItem) {
      setImageUrl(null);
      setDocDetails(null);
      setEditFields({});
      setInitialFields({});
      return;
    }

    const d = selectedItem.data || {};
    const page = d.source_page || 1;
    const cacheKey = `${selectedItem.document_id}:${page}`;
    setCurrentPage(page);

    let nextFields;
    if (selectedItem.item_type === 'lab') {
      nextFields = {
        test_name: d.test_name || '',
        value: d.value !== undefined && d.value !== null ? String(d.value) : '',
        unit: d.unit || '',
        ref_low: d.ref_low !== undefined && d.ref_low !== null ? String(d.ref_low) : '',
        ref_high: d.ref_high !== undefined && d.ref_high !== null ? String(d.ref_high) : '',
      };
    } else if (selectedItem.item_type === 'medication') {
      nextFields = {
        name: d.name || '',
        dose: d.dose || '',
        frequency: d.frequency || '',
        duration: d.duration || '',
      };
    } else {
      nextFields = {
        text: d.text || '',
        icd10_code: d.icd10_code || '',
      };
    }
    setEditFields(nextFields);
    setInitialFields(nextFields);

    let isMounted = true;
    const cachedDoc = docCacheRef.current[selectedItem.document_id];
    if (cachedDoc) {
      setDocDetails(cachedDoc);
    } else {
      getDocument(selectedItem.document_id)
        .then((doc) => {
          docCacheRef.current[selectedItem.document_id] = doc;
          if (isMounted) setDocDetails(doc);
        })
        .catch(() => {
          if (isMounted) setDocDetails(null);
        });
    }

    const cachedPageUrl = pageCacheRef.current[cacheKey];
    if (cachedPageUrl) {
      setImageUrl(cachedPageUrl);
      setImageError('');
      setImageLoading(false);
    } else {
      setImageLoading(true);
      setImageError('');

      getPageImageBlob(selectedItem.document_id, page)
        .then((blob) => {
          const url = URL.createObjectURL(blob);
          pageCacheRef.current[cacheKey] = url;
          if (!isMounted) return;
          setImageUrl(url);
        })
        .catch((err) => {
          if (isMounted) {
            setImageError(err.message || 'Could not load page image');
          }
        })
        .finally(() => {
          if (isMounted) setImageLoading(false);
        });
    }

    return () => {
      isMounted = false;
    };
  }, [selectedItem]);

  const loadPageImage = (page) => {
    if (!selectedItem) return;
    const cacheKey = `${selectedItem.document_id}:${page}`;
    setCurrentPage(page);
    const cachedUrl = pageCacheRef.current[cacheKey];
    if (cachedUrl) {
      setImageUrl(cachedUrl);
      setImageError('');
      setImageLoading(false);
      return;
    }
    setImageLoading(true);
    setImageError('');
    getPageImageBlob(selectedItem.document_id, page)
      .then((blob) => {
        const url = URL.createObjectURL(blob);
        pageCacheRef.current[cacheKey] = url;
        setImageUrl(url);
      })
      .catch((err) => setImageError(err.message || 'Could not load page image'))
      .finally(() => setImageLoading(false));
  };

  const dirty = JSON.stringify(editFields) !== JSON.stringify(initialFields);

  const handleReview = useCallback(
    async (action) => {
      if (!selectedItem || savingAction) return;
      setSavingAction(true);
      setActionSuccessMsg('');
      setErrorMsg('');

      try {
        let dataPayload = null;
        if (action === 'edit') {
          if (selectedItem.item_type === 'lab') {
            dataPayload = {
              test_name: editFields.test_name,
              value: parseFloat(editFields.value),
              unit: editFields.unit,
              ref_low: editFields.ref_low !== '' ? parseFloat(editFields.ref_low) : null,
              ref_high: editFields.ref_high !== '' ? parseFloat(editFields.ref_high) : null,
            };
          } else if (selectedItem.item_type === 'medication') {
            dataPayload = {
              name: editFields.name,
              dose: editFields.dose || null,
              frequency: editFields.frequency || null,
              duration: editFields.duration || null,
            };
          } else {
            dataPayload = {
              text: editFields.text,
              icd10_code: editFields.icd10_code || null,
            };
          }
        }

        await reviewItem(selectedItem.item_id, action, dataPayload);
        setActionSuccessMsg(`Item successfully marked as ${action}ed.`);
        setHistoryRefresh((k) => k + 1);

        const updated = items.filter((it) => it.item_id !== selectedItem.item_id);
        setItems(updated);
        setTotal((prev) => Math.max(0, prev - 1));
        if (selectedIndex >= updated.length) {
          setSelectedIndex(Math.max(0, updated.length - 1));
        }
      } catch (err) {
        setErrorMsg(err.message || `Failed to ${action} item.`);
      } finally {
        setSavingAction(false);
      }
    },
    [selectedItem, savingAction, editFields, items, selectedIndex]
  );

  // Chartwell keyboard navigation
  useEffect(() => {
    const onKeyDown = (e) => {
      const tag = document.activeElement?.tagName;
      const inInput = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';

      if (e.key === 'Escape' && inInput) {
        document.activeElement.blur();
        return;
      }
      if (inInput || !selectedItem) return;

      if (e.key === 'j' || e.key === 'J' || e.key === 'ArrowDown') {
        e.preventDefault();
        setSelectedIndex((idx) => Math.min(items.length - 1, idx + 1));
      } else if (e.key === 'k' || e.key === 'K' || e.key === 'ArrowUp') {
        e.preventDefault();
        setSelectedIndex((idx) => Math.max(0, idx - 1));
      } else if (e.key === 'e' || e.key === 'E') {
        e.preventDefault();
        firstInputRef.current?.focus();
      } else if (e.key === 'Enter' && !dirty) {
        e.preventDefault();
        handleReview('confirm');
      } else if (e.key === 'Backspace' || e.key === 'Delete') {
        e.preventDefault();
        handleReview('reject');
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [items.length, selectedItem, dirty, handleReview]);

  const bbox = selectedItem?.data?.bbox;
  let bboxStyle = null;
  if (bbox && bbox.length === 4 && currentPage === (selectedItem.data.source_page || 1)) {
    const [x0, y0, x1, y1] = bbox;
    bboxStyle = {
      left: `${x0 * 100}%`,
      top: `${y0 * 100}%`,
      width: `${Math.max(0, (x1 - x0) * 100)}%`,
      height: `${Math.max(0, (y1 - y0) * 100)}%`,
    };
  }

  const isLowConf = selectedItem && selectedItem.confidence < threshold;
  const fieldCls =
    `w-full bg-paper border px-3 py-2 text-[14px] text-ink focus:outline-none focus:border-ink ${
      isLowConf ? 'border-warn/60 bg-warn-soft/30' : 'border-rule'
    }`;

  return (
    <main className="mx-auto max-w-[1440px] px-6 sm:px-10 py-8 flex flex-col gap-6">
      {/* Header & Controls */}
      <header className="flex flex-wrap items-end justify-between gap-4 pb-6 border-b border-rule">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">
            Extraction Verification
          </span>
          <h1 className="font-serif text-[34px] leading-tight text-ink mt-1">Review queue</h1>
          <p className="text-[13px] text-ink-2 mt-1">
            Unreviewed extracted items below the confidence threshold ({total} remaining).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-4">
          <div className="hidden xl:flex items-center gap-3 text-[11px] font-mono text-ink-3">
            <span><kbd className="px-1.5 py-0.5 bg-paper-2 border border-rule text-ink">J</kbd>/<kbd className="px-1.5 py-0.5 bg-paper-2 border border-rule text-ink">K</kbd> next/prev</span>
            <span><kbd className="px-1.5 py-0.5 bg-paper-2 border border-rule text-ink">E</kbd> edit</span>
            <span><kbd className="px-1.5 py-0.5 bg-paper-2 border border-rule text-ink">Enter</kbd> confirm</span>
            <span><kbd className="px-1.5 py-0.5 bg-paper-2 border border-rule text-ink">Del</kbd> reject</span>
          </div>

          <label className="flex items-center gap-2 bg-paper-2 border border-rule px-3 py-1.5 text-[12px] font-mono text-ink">
            <span className="text-ink-3 uppercase tracking-[0.08em] text-[10px]">Confidence below</span>
            <select
              value={threshold.toFixed(2)}
              onChange={(e) => setThreshold(parseFloat(e.target.value))}
              className="bg-transparent font-mono font-semibold text-ink focus:outline-none cursor-pointer"
            >
              <option value="0.60">0.60</option>
              <option value="0.70">0.70</option>
              <option value="0.80">0.80</option>
              <option value="0.90">0.90</option>
              <option value="0.95">0.95</option>
            </select>
          </label>
        </div>
      </header>

      {errorMsg && (
        <div role="alert" className="border-l-2 border-signal bg-signal-soft px-4 py-3 text-[13px] text-signal">
          {errorMsg}
        </div>
      )}

      {actionSuccessMsg && (
        <div
          role="status"
          className="border-l-2 border-ok bg-success-container text-on-success-container px-4 py-3 text-[13px] font-mono"
        >
          {actionSuccessMsg}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-24 bg-paper-2 border border-rule animate-pulse" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <section className="bg-paper-2 border border-rule p-12 flex flex-col items-center text-center gap-4">
          <div className="w-10 h-10 bg-ok-soft text-ok flex items-center justify-center">
            <CWIcon name="check" className="w-5 h-5" />
          </div>
          <div className="max-w-md">
            <h2 className="font-serif text-[26px] text-ink">
              All low-confidence items reviewed
            </h2>
            <p className="text-[13px] text-ink-2 mt-1">
              There are no unreviewed extractions below the threshold ({threshold.toFixed(2)}) remaining.
            </p>
          </div>
          <Link
            to="/patients"
            className="mt-2 px-4 py-2.5 bg-ink text-paper text-[13px] font-medium hover:bg-ink-2 transition-colors"
          >
            Return to Patients
          </Link>
        </section>
      ) : (
        <div className="flex flex-col gap-5">
          {/* Queue Item Selector Strip */}
          <section
            aria-label="Unreviewed queue items"
            className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 max-h-48 overflow-y-auto pr-1"
          >
            {items.map((it, idx) => {
              const isSelected = idx === selectedIndex;
              const d = it.data || {};
              const label =
                it.item_type === 'lab'
                  ? d.test_name
                  : it.item_type === 'medication'
                  ? d.name
                  : d.text;

              return (
                <button
                  key={it.item_id}
                  type="button"
                  onClick={() => setSelectedIndex(idx)}
                  className={`text-left p-3 flex flex-col justify-between gap-2 transition-colors border ${
                    isSelected
                      ? 'bg-paper-2 border-2 border-ink shadow-hard'
                      : 'bg-paper border-rule hover:border-ink'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <Chip tone={it.item_type === 'lab' ? 'ink' : it.item_type === 'medication' ? 'warn' : 'muted'}>
                      {it.item_type}
                    </Chip>
                    <ConfidenceMeter value={it.confidence} />
                  </div>
                  <p className="text-[13px] font-medium text-ink truncate">
                    {label || 'Unnamed item'}
                  </p>
                </button>
              );
            })}
          </section>

          {/* Split Verification Desk */}
          <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Left Pane: Source Document Page & Bounding Box */}
            <div className="lg:col-span-7 bg-paper-2 border border-rule flex flex-col">
              <header className="px-4 py-3 border-b border-rule flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                    Source Document Scan
                  </div>
                  <div className="text-[13px] font-medium text-ink truncate">
                    {docDetails?.filename || 'Document scan'}
                  </div>
                </div>
                {docDetails?.page_count > 1 && (
                  <div className="flex items-center gap-2 font-mono text-[11px] shrink-0">
                    <button
                      type="button"
                      disabled={currentPage <= 1}
                      onClick={() => loadPageImage(currentPage - 1)}
                      className="px-2 py-1 border border-rule bg-paper hover:border-ink disabled:opacity-40"
                    >
                      Prev
                    </button>
                    <span className="tnum text-ink-2">
                      Page {currentPage}/{docDetails.page_count}
                    </span>
                    <button
                      type="button"
                      disabled={currentPage >= docDetails.page_count}
                      onClick={() => loadPageImage(currentPage + 1)}
                      className="px-2 py-1 border border-rule bg-paper hover:border-ink disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                )}
              </header>

              <div className="relative p-4 bg-[#EAE6DC] flex items-center justify-center h-[460px] lg:h-[640px] overflow-hidden">
                {imageError ? (
                  <div className="p-6 text-center text-signal text-[13px]">
                    {imageError}
                  </div>
                ) : imageUrl ? (
                  <div className="relative inline-block max-w-full max-h-full border border-rule bg-white">
                    <img
                      src={imageUrl}
                      alt={`Document page ${currentPage}${docDetails?.filename ? ` of ${docDetails.filename}` : ''}`}
                      className={`block max-w-full max-h-[428px] lg:max-h-[608px] w-auto h-auto select-none transition-opacity duration-150 ${
                        imageLoading ? 'opacity-40' : 'opacity-100'
                      }`}
                    />
                    {bboxStyle && !imageLoading && (
                      <div
                        className="bbox absolute border-2 border-signal bg-signal/15 pointer-events-none"
                        style={bboxStyle}
                      >
                        <span className="absolute -top-5 left-0 px-1.5 py-0.5 bg-signal text-white font-mono text-[10px] uppercase tracking-wider whitespace-nowrap">
                          {selectedItem.item_type}: {(selectedItem.confidence * 100).toFixed(0)}%
                        </span>
                      </div>
                    )}
                  </div>
                ) : null}

                {imageLoading && (
                  <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                    <span className="px-3 py-1.5 bg-ink text-paper font-mono text-[11px] uppercase tracking-wider">
                      Decrypting &amp; rendering page...
                    </span>
                  </div>
                )}
              </div>
            </div>

            {/* Right Pane: Extracted Fields & Audit Actions */}
            <div className="lg:col-span-5 bg-paper-2 border-2 border-ink p-6 flex flex-col gap-5 shadow-hard">
              <header className="flex items-start justify-between gap-3 pb-4 border-b border-rule">
                <div className="min-w-0">
                  <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">
                    {selectedItem.item_type} Review
                  </span>
                  <h2 className="font-serif text-[26px] leading-tight text-ink mt-1 truncate">
                    {selectedItem.item_type === 'lab'
                      ? editFields.test_name || 'Lab result'
                      : selectedItem.item_type === 'medication'
                      ? editFields.name || 'Medication'
                      : 'Diagnosis'}
                  </h2>
                </div>
                <div className="flex flex-col items-end gap-1 shrink-0">
                  <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                    Confidence
                  </span>
                  <span className="px-2 py-0.5 bg-warn-soft text-warn font-mono text-[12px] font-semibold tnum">
                    {selectedItem.confidence.toFixed(2)}
                  </span>
                </div>
              </header>

              <form className="flex flex-col gap-4" onSubmit={(e) => e.preventDefault()}>
                {selectedItem.item_type === 'lab' && (
                  <>
                    <label className="flex flex-col gap-1.5">
                      <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                        Test name
                      </span>
                      <input
                        ref={firstInputRef}
                        type="text"
                        value={editFields.test_name || ''}
                        onChange={(e) => setEditFields({ ...editFields, test_name: e.target.value })}
                        className={fieldCls}
                      />
                    </label>

                    <div className="grid grid-cols-2 gap-3">
                      <label className="flex flex-col gap-1.5">
                        <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                          Value
                        </span>
                        <input
                          type="number"
                          step="any"
                          value={editFields.value || ''}
                          onChange={(e) => setEditFields({ ...editFields, value: e.target.value })}
                          className={`${fieldCls} font-mono tnum`}
                        />
                      </label>
                      <label className="flex flex-col gap-1.5">
                        <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                          Unit
                        </span>
                        <input
                          type="text"
                          value={editFields.unit || ''}
                          onChange={(e) => setEditFields({ ...editFields, unit: e.target.value })}
                          className={`${fieldCls} font-mono`}
                        />
                      </label>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <label className="flex flex-col gap-1.5">
                        <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                          Ref low
                        </span>
                        <input
                          type="number"
                          step="any"
                          value={editFields.ref_low || ''}
                          onChange={(e) => setEditFields({ ...editFields, ref_low: e.target.value })}
                          placeholder="Optional"
                          className={`${fieldCls} font-mono tnum`}
                        />
                      </label>
                      <label className="flex flex-col gap-1.5">
                        <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                          Ref high
                        </span>
                        <input
                          type="number"
                          step="any"
                          value={editFields.ref_high || ''}
                          onChange={(e) => setEditFields({ ...editFields, ref_high: e.target.value })}
                          placeholder="Optional"
                          className={`${fieldCls} font-mono tnum`}
                        />
                      </label>
                    </div>
                  </>
                )}

                {selectedItem.item_type === 'medication' && (
                  <>
                    <label className="flex flex-col gap-1.5">
                      <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                        Medication name
                      </span>
                      <input
                        ref={firstInputRef}
                        type="text"
                        value={editFields.name || ''}
                        onChange={(e) => setEditFields({ ...editFields, name: e.target.value })}
                        className={fieldCls}
                      />
                    </label>

                    <div className="grid grid-cols-2 gap-3">
                      <label className="flex flex-col gap-1.5">
                        <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                          Dose
                        </span>
                        <input
                          type="text"
                          value={editFields.dose || ''}
                          onChange={(e) => setEditFields({ ...editFields, dose: e.target.value })}
                          placeholder="e.g. 500 mg"
                          className={`${fieldCls} font-mono`}
                        />
                      </label>
                      <label className="flex flex-col gap-1.5">
                        <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                          Frequency
                        </span>
                        <input
                          type="text"
                          value={editFields.frequency || ''}
                          onChange={(e) => setEditFields({ ...editFields, frequency: e.target.value })}
                          placeholder="e.g. twice daily"
                          className={fieldCls}
                        />
                      </label>
                    </div>

                    <label className="flex flex-col gap-1.5">
                      <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                        Duration
                      </span>
                      <input
                        type="text"
                        value={editFields.duration || ''}
                        onChange={(e) => setEditFields({ ...editFields, duration: e.target.value })}
                        placeholder="e.g. 7 days"
                        className={fieldCls}
                      />
                    </label>
                  </>
                )}

                {selectedItem.item_type === 'diagnosis' && (
                  <>
                    <label className="flex flex-col gap-1.5">
                      <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                        Diagnosis description
                      </span>
                      <textarea
                        ref={firstInputRef}
                        rows={3}
                        value={editFields.text || ''}
                        onChange={(e) => setEditFields({ ...editFields, text: e.target.value })}
                        className={fieldCls}
                      />
                    </label>

                    <label className="flex flex-col gap-1.5">
                      <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-3">
                        ICD-10 Code
                      </span>
                      <input
                        type="text"
                        value={editFields.icd10_code || ''}
                        onChange={(e) => setEditFields({ ...editFields, icd10_code: e.target.value })}
                        placeholder="e.g. E11.9"
                        className={`${fieldCls} font-mono`}
                      />
                    </label>
                  </>
                )}

                <div className="pt-4 border-t border-rule flex flex-wrap items-center gap-2.5">
                  <button
                    type="button"
                    disabled={savingAction || dirty}
                    onClick={() => handleReview('confirm')}
                    className="flex-1 inline-flex items-center justify-center px-3 py-2.5 bg-ink text-paper text-[13px] font-medium hover:bg-ink-2 disabled:opacity-40 transition-colors cursor-pointer"
                  >
                    Confirm
                  </button>
                  <button
                    type="button"
                    disabled={savingAction}
                    onClick={() => handleReview('edit')}
                    className={`flex-1 inline-flex items-center justify-center px-3 py-2.5 border text-[13px] font-medium disabled:opacity-40 transition-colors cursor-pointer ${
                      dirty
                        ? 'bg-ink text-paper border-ink hover:bg-ink-2'
                        : 'bg-paper text-ink border-ink hover:bg-paper-2'
                    }`}
                  >
                    Edit &amp; Save
                  </button>
                  <button
                    type="button"
                    disabled={savingAction}
                    onClick={() => handleReview('reject')}
                    className="inline-flex items-center justify-center px-3 py-2.5 bg-paper text-signal border border-signal text-[13px] font-medium hover:bg-signal-soft disabled:opacity-40 transition-colors cursor-pointer"
                  >
                    Reject
                  </button>
                </div>
              </form>

              <ItemHistory itemId={selectedItem.item_id} refreshKey={historyRefresh} />
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
