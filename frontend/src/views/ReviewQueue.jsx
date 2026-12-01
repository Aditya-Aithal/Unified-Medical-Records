import React, { useState, useEffect, useCallback, useRef } from 'react';
import { Link } from 'react-router-dom';
import { getReviewQueue, reviewItem, getPageImageBlob, getDocument } from '../api/client';
import ItemHistory from '../components/ItemHistory';

export default function ReviewQueue() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [threshold, setThreshold] = useState(0.80);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  // Selected item
  const [selectedIndex, setSelectedIndex] = useState(0);
  const selectedItem = items[selectedIndex] || null;

  // Document & Page image
  const [imageUrl, setImageUrl] = useState(null);
  const [imageLoading, setImageLoading] = useState(false);
  const [imageError, setImageError] = useState('');
  const [docDetails, setDocDetails] = useState(null);
  const [currentPage, setCurrentPage] = useState(1);

  // Editable form state for current item
  const [editFields, setEditFields] = useState({});
  const [savingAction, setSavingAction] = useState(false);
  const [actionSuccessMsg, setActionSuccessMsg] = useState('');

  // Bounding box displayed dimensions
  const imageContainerRef = useRef(null);

  // Fetch Queue Items
  const fetchQueue = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await getReviewQueue({ threshold });
      const queueItems = data?.items || [];
      setItems(queueItems);
      setTotal(data?.total || queueItems.length);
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

  // When selected item changes, update editable fields & fetch doc metadata & page image
  useEffect(() => {
    if (!selectedItem) {
      setImageUrl(null);
      setDocDetails(null);
      setEditFields({});
      return;
    }

    const d = selectedItem.data || {};
    const page = d.source_page || 1;
    setCurrentPage(page);

    // Initialize edit fields
    if (selectedItem.item_type === 'lab') {
      setEditFields({
        test_name: d.test_name || '',
        value: d.value !== undefined ? String(d.value) : '',
        unit: d.unit || '',
        ref_low: d.ref_low !== undefined && d.ref_low !== null ? String(d.ref_low) : '',
        ref_high: d.ref_high !== undefined && d.ref_high !== null ? String(d.ref_high) : '',
      });
    } else if (selectedItem.item_type === 'medication') {
      setEditFields({
        name: d.name || '',
        dose: d.dose || '',
        frequency: d.frequency || '',
        duration: d.duration || '',
      });
    } else {
      setEditFields({
        text: d.text || '',
        icd10_code: d.icd10_code || '',
      });
    }

    // Fetch document details to get page_count and filename
    getDocument(selectedItem.document_id)
      .then((doc) => setDocDetails(doc))
      .catch(() => setDocDetails(null));

    // Fetch page image blob with Authorization header
    let isMounted = true;
    let createdBlobUrl = null;
    setImageLoading(true);
    setImageError('');

    getPageImageBlob(selectedItem.document_id, page)
      .then((blob) => {
        if (isMounted) {
          createdBlobUrl = URL.createObjectURL(blob);
          setImageUrl(createdBlobUrl);
        }
      })
      .catch((err) => {
        if (isMounted) {
          setImageError(err.message || 'Could not load page image');
        }
      })
      .finally(() => {
        if (isMounted) setImageLoading(false);
      });

    return () => {
      isMounted = false;
      if (createdBlobUrl) {
        URL.revokeObjectURL(createdBlobUrl);
      }
    };
  }, [selectedItem]);

  // Load a specific page of the document
  const loadPageImage = (page) => {
    if (!selectedItem) return;
    setCurrentPage(page);
    setImageLoading(true);
    setImageError('');
    getPageImageBlob(selectedItem.document_id, page)
      .then((blob) => {
        if (imageUrl) URL.revokeObjectURL(imageUrl);
        const url = URL.createObjectURL(blob);
        setImageUrl(url);
      })
      .catch((err) => setImageError(err.message || 'Could not load page image'))
      .finally(() => setImageLoading(false));
  };

  // Perform review action: confirm | edit | reject
  const handleReview = async (action) => {
    if (!selectedItem) return;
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
            ref_low: editFields.ref_low ? parseFloat(editFields.ref_low) : null,
            ref_high: editFields.ref_high ? parseFloat(editFields.ref_high) : null,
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

      // Remove from current list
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
  };

  // Compute bounding box style: [x0, y0, x1, y1] normalized 0..1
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

  return (
    <main className="w-full max-w-6xl px-page-margin py-gutter-xl flex flex-col gap-gutter-lg">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-gutter-md">
        <div>
          <h1 className="font-headline text-headline-lg font-bold text-light-on-surface">Review queue</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">
            Unreviewed extracted items below the confidence threshold.
          </p>
        </div>

        {/* Confidence Threshold Slider */}
        <div className="bg-light-surface border border-light-outline-variant rounded-md px-gutter-md py-2 flex items-center gap-gutter-sm shadow-sm">
          <span className="font-label text-label-md text-light-on-surface font-medium">Threshold:</span>
          <input
            type="range"
            min="0.50"
            max="0.95"
            step="0.05"
            value={threshold}
            onChange={(e) => setThreshold(parseFloat(e.target.value))}
            className="w-32 accent-light-primary"
          />
          <span className="font-mono text-mono-md text-light-on-surface font-bold tabular-nums">
            {threshold.toFixed(2)}
          </span>
        </div>
      </div>

      {/* Global Error Banner */}
      {errorMsg && (
        <div className="rounded border border-light-error bg-light-error-container p-gutter-md text-light-on-error-container font-label text-label-md">
          {errorMsg}
        </div>
      )}

      {/* Action Success Toast */}
      {actionSuccessMsg && (
        <div className="rounded bg-success-container text-on-success-container px-gutter-md py-gutter-xs font-label text-label-md">
          {actionSuccessMsg}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-md">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-24 bg-light-surface-container rounded animate-pulse" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <section className="bg-light-surface border border-light-outline-variant rounded-md p-gutter-xl flex flex-col items-center text-center gap-gutter-md shadow-sm">
          <span className="material-symbols-outlined text-[44px] text-success" aria-hidden="true">
            task_alt
          </span>
          <div className="flex flex-col gap-1 max-w-md">
            <h2 className="font-headline text-headline-md font-semibold text-light-on-surface">
              All low-confidence items reviewed
            </h2>
            <p className="font-body text-body-md text-light-on-surface-variant">
              There are no unreviewed extractions below the threshold ({threshold.toFixed(2)}) remaining.
            </p>
          </div>
          <Link
            to="/patients"
            className="px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-md hover:bg-light-on-primary-container transition-colors shadow-sm"
          >
            Return to Patients
          </Link>
        </section>
      ) : (
        <div className="flex flex-col gap-gutter-lg">
          {/* Queue Item Selector Cards */}
          <section
            aria-label="Unreviewed queue items"
            className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-4 gap-gutter-sm max-h-48 overflow-y-auto"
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
                  className={`text-left rounded-md p-gutter-sm flex flex-col justify-between gap-1 transition-all ${
                    isSelected
                      ? 'bg-light-primary-container/40 border-2 border-light-primary shadow-sm'
                      : 'bg-light-surface border border-light-outline-variant hover:border-light-primary'
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-headline text-body-md font-semibold text-light-on-surface truncate">
                      {label || it.item_type}
                    </span>
                    <span className="px-1.5 py-0.5 rounded-full bg-low-container text-on-low-container font-mono text-mono-sm font-bold tabular-nums">
                      {it.confidence.toFixed(2)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-body-sm text-light-on-surface-variant">
                    <span className="capitalize">{it.item_type}</span>
                    <span>Page {d.source_page || 1}</span>
                  </div>
                </button>
              );
            })}
          </section>

          {/* Side-by-Side Review Section */}
          <section className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg items-start">
            {/* Left Pane: Source Page Image + Bounding Box Overlay */}
            <div className="lg:col-span-7 bg-light-surface border border-light-outline-variant rounded-md overflow-hidden flex flex-col shadow-sm">
              <header className="px-gutter-md py-gutter-sm bg-light-surface-container-low border-b border-light-outline-variant flex items-center justify-between gap-gutter-md">
                <span className="font-mono text-mono-sm text-light-on-surface truncate max-w-xs" title={docDetails?.filename}>
                  {docDetails?.filename || 'Document Page'}
                </span>
                <div className="flex items-center gap-gutter-sm">
                  <button
                    type="button"
                    disabled={currentPage <= 1 || imageLoading}
                    onClick={() => loadPageImage(currentPage - 1)}
                    className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface border border-light-outline-variant text-light-on-surface-variant hover:bg-light-surface-container-low disabled:opacity-40"
                    title="Previous page"
                  >
                    <span className="material-symbols-outlined text-[18px]">chevron_left</span>
                  </button>
                  <span className="font-mono text-mono-sm text-light-on-surface tabular-nums">
                    Page {currentPage} of {docDetails?.page_count || '—'}
                  </span>
                  <button
                    type="button"
                    disabled={
                      (docDetails?.page_count && currentPage >= docDetails.page_count) ||
                      imageLoading
                    }
                    onClick={() => loadPageImage(currentPage + 1)}
                    className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface border border-light-outline-variant text-light-on-surface-variant hover:bg-light-surface-container-low disabled:opacity-40"
                    title="Next page"
                  >
                    <span className="material-symbols-outlined text-[18px]">chevron_right</span>
                  </button>
                </div>
              </header>

              <div className="p-gutter-md bg-light-surface-container-low flex items-center justify-center min-h-[400px]">
                {imageLoading ? (
                  <div className="flex flex-col items-center gap-2 text-light-on-surface-variant">
                    <span className="material-symbols-outlined text-[32px] animate-spin">
                      progress_activity
                    </span>
                    <span className="font-body text-body-sm">Decrypting & rendering page...</span>
                  </div>
                ) : imageError ? (
                  <div className="p-gutter-lg text-center text-high font-body text-body-sm">
                    {imageError}
                  </div>
                ) : imageUrl ? (
                  <div
                    ref={imageContainerRef}
                    className="relative max-w-full border border-light-outline-variant rounded overflow-hidden shadow-sm bg-white"
                  >
                    <img
                      src={imageUrl}
                      alt={`Document page ${currentPage}`}
                      className="w-full h-auto block select-none"
                    />

                    {/* Bounding Box Overlay if coordinates exist and page matches */}
                    {bboxStyle && (
                      <div
                        className="absolute border-2 border-high bg-high/20 rounded-sm pointer-events-none transition-all duration-150 animate-pulse"
                        style={bboxStyle}
                      >
                        <span className="absolute -top-6 left-0 px-1.5 py-0.5 rounded bg-high text-on-high font-mono text-mono-sm whitespace-nowrap shadow-sm">
                          {selectedItem.item_type}: {(selectedItem.confidence * 100).toFixed(0)}%
                        </span>
                      </div>
                    )}
                  </div>
                ) : null}
              </div>
            </div>

            {/* Right Pane: Item Details & Action Buttons */}
            <div className="lg:col-span-5 bg-light-surface border border-light-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-lg shadow-sm">
              <header className="flex items-center justify-between gap-gutter-md pb-gutter-md border-b border-light-outline-variant">
                <div className="flex flex-col">
                  <span className="font-label text-label-md text-light-on-surface-variant uppercase tracking-wider font-semibold">
                    {selectedItem.item_type} Review
                  </span>
                  <h2 className="font-headline text-headline-md font-bold text-light-on-surface">
                    {selectedItem.item_type === 'lab'
                      ? editFields.test_name
                      : selectedItem.item_type === 'medication'
                      ? editFields.name
                      : 'Diagnosis'}
                  </h2>
                </div>
                <div className="flex items-center gap-gutter-xs">
                  <span className="font-label text-label-md text-light-on-surface-variant">Confidence:</span>
                  <span className="px-gutter-sm py-0.5 rounded-full bg-low-container text-on-low-container font-mono text-mono-md font-bold tabular-nums">
                    {selectedItem.confidence.toFixed(2)}
                  </span>
                </div>
              </header>

              {/* Dynamic Edit Form based on item type */}
              <form className="flex flex-col gap-gutter-md" onSubmit={(e) => e.preventDefault()}>
                {selectedItem.item_type === 'lab' && (
                  <>
                    <label className="flex flex-col gap-gutter-xs">
                      <span className="font-label text-label-md text-light-on-surface font-medium">Test name</span>
                      <input
                        type="text"
                        value={editFields.test_name}
                        onChange={(e) => setEditFields({ ...editFields, test_name: e.target.value })}
                        className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                      />
                    </label>

                    <div className="grid grid-cols-2 gap-gutter-md">
                      <label className="flex flex-col gap-gutter-xs">
                        <span className="font-label text-label-md text-light-on-surface font-medium">Value</span>
                        <input
                          type="number"
                          step="any"
                          value={editFields.value}
                          onChange={(e) => setEditFields({ ...editFields, value: e.target.value })}
                          className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-mono text-mono-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                        />
                      </label>
                      <label className="flex flex-col gap-gutter-xs">
                        <span className="font-label text-label-md text-light-on-surface font-medium">Unit</span>
                        <input
                          type="text"
                          value={editFields.unit}
                          onChange={(e) => setEditFields({ ...editFields, unit: e.target.value })}
                          className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-mono text-mono-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                        />
                      </label>
                    </div>

                    <div className="grid grid-cols-2 gap-gutter-md">
                      <label className="flex flex-col gap-gutter-xs">
                        <span className="font-label text-label-md text-light-on-surface font-medium">Ref low</span>
                        <input
                          type="number"
                          step="any"
                          value={editFields.ref_low}
                          onChange={(e) => setEditFields({ ...editFields, ref_low: e.target.value })}
                          className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-mono text-mono-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                        />
                      </label>
                      <label className="flex flex-col gap-gutter-xs">
                        <span className="font-label text-label-md text-light-on-surface font-medium">Ref high</span>
                        <input
                          type="number"
                          step="any"
                          value={editFields.ref_high}
                          onChange={(e) => setEditFields({ ...editFields, ref_high: e.target.value })}
                          className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-mono text-mono-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                        />
                      </label>
                    </div>
                  </>
                )}

                {selectedItem.item_type === 'medication' && (
                  <>
                    <label className="flex flex-col gap-gutter-xs">
                      <span className="font-label text-label-md text-light-on-surface font-medium">Medication name</span>
                      <input
                        type="text"
                        value={editFields.name}
                        onChange={(e) => setEditFields({ ...editFields, name: e.target.value })}
                        className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface"
                      />
                    </label>

                    <div className="grid grid-cols-2 gap-gutter-md">
                      <label className="flex flex-col gap-gutter-xs">
                        <span className="font-label text-label-md text-light-on-surface font-medium">Dose</span>
                        <input
                          type="text"
                          value={editFields.dose}
                          onChange={(e) => setEditFields({ ...editFields, dose: e.target.value })}
                          placeholder="e.g. 500 mg"
                          className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-mono text-mono-md text-light-on-surface"
                        />
                      </label>
                      <label className="flex flex-col gap-gutter-xs">
                        <span className="font-label text-label-md text-light-on-surface font-medium">Frequency</span>
                        <input
                          type="text"
                          value={editFields.frequency}
                          onChange={(e) => setEditFields({ ...editFields, frequency: e.target.value })}
                          placeholder="e.g. twice daily"
                          className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface"
                        />
                      </label>
                    </div>

                    <label className="flex flex-col gap-gutter-xs">
                      <span className="font-label text-label-md text-light-on-surface font-medium">Duration</span>
                      <input
                        type="text"
                        value={editFields.duration}
                        onChange={(e) => setEditFields({ ...editFields, duration: e.target.value })}
                        placeholder="e.g. 7 days"
                        className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface"
                      />
                    </label>
                  </>
                )}

                {selectedItem.item_type === 'diagnosis' && (
                  <>
                    <label className="flex flex-col gap-gutter-xs">
                      <span className="font-label text-label-md text-light-on-surface font-medium">Diagnosis description</span>
                      <textarea
                        rows={3}
                        value={editFields.text}
                        onChange={(e) => setEditFields({ ...editFields, text: e.target.value })}
                        className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface"
                      />
                    </label>

                    <label className="flex flex-col gap-gutter-xs">
                      <span className="font-label text-label-md text-light-on-surface font-medium">ICD-10 Code</span>
                      <input
                        type="text"
                        value={editFields.icd10_code}
                        onChange={(e) => setEditFields({ ...editFields, icd10_code: e.target.value })}
                        placeholder="e.g. E11.9"
                        className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-mono text-mono-md text-light-on-surface"
                      />
                    </label>
                  </>
                )}

                {/* Actions Bar */}
                <div className="pt-gutter-md border-t border-light-outline-variant flex flex-wrap items-center gap-gutter-sm">
                  <button
                    type="button"
                    disabled={savingAction}
                    onClick={() => handleReview('confirm')}
                    className="flex-1 inline-flex items-center justify-center px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-lg hover:bg-light-on-primary-container disabled:opacity-50 transition-colors shadow-sm"
                  >
                    <span>Confirm</span>
                  </button>
                  <button
                    type="button"
                    disabled={savingAction}
                    onClick={() => handleReview('edit')}
                    className="flex-1 inline-flex items-center justify-center px-gutter-sm py-gutter-sm rounded bg-light-surface text-light-on-surface border border-light-outline-variant font-label text-label-lg hover:bg-light-surface-container-low disabled:opacity-50 transition-colors shadow-sm"
                  >
                    <span>Edit & Save</span>
                  </button>
                  <button
                    type="button"
                    disabled={savingAction}
                    onClick={() => handleReview('reject')}
                    className="inline-flex items-center justify-center px-gutter-md py-gutter-sm rounded bg-light-surface text-high border border-high font-label text-label-lg hover:bg-high-container hover:text-on-high-container disabled:opacity-50 transition-colors shadow-sm"
                  >
                    <span>Reject</span>
                  </button>
                </div>
              </form>

              <ItemHistory itemId={selectedItem.item_id} />
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
