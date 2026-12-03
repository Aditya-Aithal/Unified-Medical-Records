import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  getPatient,
  getAlerts,
  getSummary,
  generateSummary,
  getTimeline,
  getLabTests,
  getLabTrend,
  getDocuments,
  uploadDocument,
  getDocument,
} from '../api/client';
import TrendChart from '../components/TrendChart';
import ItemHistory from '../components/ItemHistory';

export default function PatientPage({ forcedPatientId = null, readOnly = false }) {
  const params = useParams();
  const navigate = useNavigate();
  const { user, isPatient } = useAuth();

  const patientId = forcedPatientId || params.patientId || user?.patient_id;

  // Patient metadata
  const [patient, setPatient] = useState(null);
  const [loadingPatient, setLoadingPatient] = useState(true);
  const [patientError, setPatientError] = useState('');

  const isExternalPatient = Boolean(
    patient && user?.hospital_id && patient.hospital_id !== user.hospital_id
  );
  const isReadOnly = readOnly || isPatient || isExternalPatient;

  // Alerts
  const [alerts, setAlerts] = useState([]);

  // AI Summary
  const [summary, setSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [generatingSummary, setGeneratingSummary] = useState(false);
  const [summaryError, setSummaryError] = useState('');

  // Active Tab
  const [activeTab, setActiveTab] = useState('timeline'); // 'timeline' | 'trends' | 'documents'

  // Timeline state
  const [timelineItems, setTimelineItems] = useState([]);
  const [timelineLoading, setTimelineLoading] = useState(false);
  const [typeFilter, setTypeFilter] = useState('all');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');

  // Lab trends state
  const [labTests, setLabTests] = useState([]);
  const [selectedKey, setSelectedKey] = useState('');
  const [trendData, setTrendData] = useState(null);
  const [trendLoading, setTrendLoading] = useState(false);

  // Documents state
  const [documents, setDocuments] = useState([]);
  const [docsLoading, setDocsLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadStatusMsg, setUploadStatusMsg] = useState('');
  const [uploadError, setUploadError] = useState('');
  const fileInputRef = useRef(null);

  // Highlighted item reference
  const [highlightedItemId, setHighlightedItemId] = useState(null);

  // 1. Fetch Patient Header & Alerts
  const loadPatientHeader = useCallback(async () => {
    if (!patientId) return;
    setLoadingPatient(true);
    setPatientError('');
    try {
      const p = await getPatient(patientId);
      setPatient(p);
    } catch (err) {
      setPatientError(err.message || 'Unable to load patient details.');
    } finally {
      setLoadingPatient(false);
    }

    try {
      const a = await getAlerts(patientId);
      setAlerts(a?.items || []);
    } catch {
      setAlerts([]);
    }
  }, [patientId]);

  // 2. Fetch Summary
  const loadSummary = useCallback(async () => {
    if (!patientId) return;
    setSummaryLoading(true);
    setSummaryError('');
    try {
      const s = await getSummary(patientId);
      setSummary(s);
    } catch (err) {
      if (err.status === 404) {
        setSummary(null); // Normal if no summary generated yet
      } else {
        setSummaryError(err.message || 'Failed to load summary.');
      }
    } finally {
      setSummaryLoading(false);
    }
  }, [patientId]);

  // 3. Fetch Timeline
  const loadTimeline = useCallback(async () => {
    if (!patientId) return;
    setTimelineLoading(true);
    try {
      const tl = await getTimeline(patientId, {
        item_type: typeFilter,
        from: fromDate || undefined,
        to: toDate || undefined,
        limit: 100,
      });
      setTimelineItems(tl?.items || []);
    } catch {
      setTimelineItems([]);
    } finally {
      setTimelineLoading(false);
    }
  }, [patientId, typeFilter, fromDate, toDate]);

  // 4. Fetch Lab Tests & Trend
  const loadLabTests = useCallback(async () => {
    if (!patientId) return;
    try {
      const data = await getLabTests(patientId);
      const items = data?.items || [];
      setLabTests(items);
      if (items.length > 0 && !selectedKey) {
        setSelectedKey(items[0].key);
      }
    } catch {
      setLabTests([]);
    }
  }, [patientId, selectedKey]);

  useEffect(() => {
    if (!selectedKey || !patientId) return;
    let isMounted = true;
    setTrendLoading(true);
    getLabTrend(patientId, selectedKey)
      .then((data) => {
        if (isMounted) setTrendData(data);
      })
      .catch(() => {
        if (isMounted) setTrendData(null);
      })
      .finally(() => {
        if (isMounted) setTrendLoading(false);
      });
    return () => {
      isMounted = false;
    };
  }, [patientId, selectedKey]);

  // 5. Fetch Documents
  const loadDocuments = useCallback(async () => {
    if (!patientId) return;
    setDocsLoading(true);
    try {
      const d = await getDocuments(patientId);
      setDocuments(d?.items || []);
    } catch {
      setDocuments([]);
    } finally {
      setDocsLoading(false);
    }
  }, [patientId]);

  // Initial load
  useEffect(() => {
    loadPatientHeader();
    loadSummary();
  }, [loadPatientHeader, loadSummary]);

  // Tab change load
  useEffect(() => {
    if (activeTab === 'timeline') {
      loadTimeline();
    } else if (activeTab === 'trends') {
      loadLabTests();
    } else if (activeTab === 'documents') {
      loadDocuments();
    }
  }, [activeTab, loadTimeline, loadLabTests, loadDocuments]);

  // Handle Generate Summary
  const handleGenerateSummary = async () => {
    setGeneratingSummary(true);
    setSummaryError('');
    try {
      const s = await generateSummary(patientId);
      setSummary(s);
    } catch (err) {
      setSummaryError(err.message || 'Failed to generate summary.');
    } finally {
      setGeneratingSummary(false);
    }
  };

  // Jump to timeline item from citation or alert
  const jumpToTimelineItem = (itemId) => {
    setActiveTab('timeline');
    setHighlightedItemId(itemId);
    setTimeout(() => {
      const el = document.getElementById(`item-${itemId}`);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }, 150);
  };

  // Upload Document & Poll
  const handleFileUpload = async (file) => {
    if (!file) return;
    setUploading(true);
    setUploadError('');
    setUploadStatusMsg('Encrypting & uploading document...');
    try {
      const res = await uploadDocument(patientId, file);
      const docId = res.document_id;
      setUploadStatusMsg('Document queued. Extracting structured records...');

      // Poll until status != 'processing'
      let attempts = 0;
      const maxAttempts = 40;
      const interval = setInterval(async () => {
        attempts += 1;
        try {
          const docStatus = await getDocument(docId);
          if (docStatus.status !== 'processing' || attempts >= maxAttempts) {
            clearInterval(interval);
            setUploading(false);
            if (docStatus.status === 'done') {
              setUploadStatusMsg(`Document processed successfully (${docStatus.doc_type || 'report'}).`);
              // Reload tabs
              loadDocuments();
              loadTimeline();
              loadPatientHeader();
            } else {
              setUploadError(docStatus.error || 'Document extraction failed.');
              setUploadStatusMsg('');
            }
          }
        } catch {
          clearInterval(interval);
          setUploading(false);
          setUploadError('Failed to poll document status.');
        }
      }, 1500);
    } catch (err) {
      setUploading(false);
      setUploadStatusMsg('');
      if (err.status === 409 && err.details?.existing_document_id) {
        setUploadError(`Duplicate document: Already uploaded as ID ${err.details.existing_document_id}.`);
      } else {
        setUploadError(err.message || 'Document upload failed.');
      }
    }
  };

  if (loadingPatient) {
    return (
      <main className="w-full max-w-6xl px-page-margin py-gutter-xl flex flex-col gap-gutter-lg">
        <div className="h-24 w-full rounded bg-light-surface-container animate-pulse" />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-lg">
          <div className="h-48 rounded bg-light-surface-container animate-pulse" />
          <div className="h-48 rounded bg-light-surface-container animate-pulse" />
        </div>
      </main>
    );
  }

  if (patientError || !patient) {
    return (
      <main className="w-full max-w-6xl px-page-margin py-gutter-xl flex flex-col gap-gutter-lg">
        <div className="rounded border border-light-error bg-light-error-container p-gutter-xl flex flex-col items-start gap-gutter-sm">
          <span className="material-symbols-outlined text-[28px] text-light-on-error-container" aria-hidden="true">
            error
          </span>
          <h2 className="font-headline text-headline-md font-bold text-light-on-error-container">
            Unable to load patient record
          </h2>
          <p className="font-body text-body-md text-light-on-error-container">
            {patientError || 'Patient does not exist or access was denied.'}
          </p>
          {!isReadOnly && (
            <Link
              to="/patients"
              className="mt-gutter-xs px-gutter-md py-1.5 rounded bg-light-surface text-light-on-surface border border-light-outline-variant font-label text-label-md"
            >
              Return to Patients
            </Link>
          )}
        </div>
      </main>
    );
  }

  return (
    <main className="w-full max-w-6xl px-page-margin py-gutter-xl flex flex-col gap-gutter-xl">
      {/* Top Utility Bar */}
      {!isReadOnly && (
        <div className="flex items-center justify-between">
          <Link
            to="/patients"
            className="inline-flex items-center gap-gutter-xs font-label text-label-md text-light-primary hover:underline"
          >
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              arrow_back
            </span>
            <span>Back to Patients</span>
          </Link>
        </div>
      )}

      {/* Patient Demographic Header */}
      <section className="bg-light-surface border border-light-outline-variant rounded-md p-gutter-lg flex flex-wrap items-center justify-between gap-gutter-lg shadow-sm">
        <div className="flex flex-col gap-gutter-xs">
          <div className="flex items-center gap-gutter-sm">
            <h1 className="font-headline text-headline-lg font-bold text-light-on-surface">
              {patient.full_name}
            </h1>
            {isReadOnly && (
              <span className="px-gutter-sm py-0.5 rounded-full bg-light-surface-container-low text-light-on-surface-variant font-label text-label-md border border-light-outline-variant">
                {isExternalPatient ? 'Cross-hospital read-only access' : 'Read-only patient view'}
              </span>
            )}
          </div>
          <dl className="flex flex-wrap items-center gap-x-gutter-lg gap-y-gutter-xs font-body text-body-md text-light-on-surface-variant">
            <div className="flex items-center gap-gutter-xs">
              <dt className="font-label text-label-md text-light-on-surface-variant font-medium">DOB:</dt>
              <dd className="font-mono text-mono-md text-light-on-surface tabular-nums">{patient.date_of_birth}</dd>
            </div>
            <div className="flex items-center gap-gutter-xs">
              <dt className="font-label text-label-md text-light-on-surface-variant font-medium">Sex:</dt>
              <dd className="text-light-on-surface capitalize">{patient.sex}</dd>
            </div>
            {patient.external_id && (
              <div className="flex items-center gap-gutter-xs">
                <dt className="font-label text-label-md text-light-on-surface-variant font-medium">External ID:</dt>
                <dd className="font-mono text-mono-md text-light-on-surface tabular-nums">{patient.external_id}</dd>
              </div>
            )}
          </dl>
        </div>
      </section>

      {/* Alerts + AI Summary Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg items-stretch">
        {/* Out-of-Range Lab Alerts */}
        <section className="lg:col-span-6 bg-light-surface border border-light-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-md h-full shadow-sm">
          <header className="flex items-center justify-between gap-gutter-md border-b border-light-outline-variant pb-gutter-xs">
            <div className="flex items-center gap-gutter-xs">
              <span className="material-symbols-outlined text-[20px] text-high" aria-hidden="true">
                notification_important
              </span>
              <h2 className="font-headline text-headline-md font-semibold text-light-on-surface">
                Lab Alerts
              </h2>
            </div>
            <span className="font-label text-label-md text-light-on-surface-variant tabular-nums">
              {alerts.length} flagged
            </span>
          </header>

          {alerts.length === 0 ? (
            <div className="py-gutter-lg text-center font-body text-body-md text-light-on-surface-variant">
              No out-of-range lab values detected.
            </div>
          ) : (
            <div className="flex flex-col divide-y divide-light-outline-variant overflow-y-auto max-h-64">
              {alerts.map((alert) => (
                <button
                  key={alert.item_id}
                  type="button"
                  onClick={() => jumpToTimelineItem(alert.item_id)}
                  className="py-gutter-sm px-gutter-xs rounded flex items-center justify-between gap-gutter-md text-left hover:bg-light-surface-container-low transition-colors group"
                >
                  <div className="flex flex-col gap-0.5">
                    <span className="font-headline text-title-md font-medium text-light-on-surface group-hover:text-light-primary">
                      {alert.test_name}
                    </span>
                    <span className="font-body text-body-sm text-light-on-surface-variant tabular-nums">
                      Ref: {alert.ref_low ?? '—'} – {alert.ref_high ?? '—'} {alert.unit} · {alert.collected_on || 'Undated'}
                    </span>
                  </div>
                  <div className="flex items-center gap-gutter-sm shrink-0">
                    <span className="font-mono text-mono-md font-bold text-light-on-surface tabular-nums">
                      {alert.value} {alert.unit}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded text-xs font-bold uppercase tracking-wider ${
                        alert.direction === 'high'
                          ? 'bg-high-container text-on-high-container'
                          : 'bg-low-container text-on-low-container'
                      }`}
                    >
                      {alert.direction}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>

        {/* AI Summary Card */}
        <section className="lg:col-span-6 bg-light-surface border border-light-outline-variant rounded-md p-gutter-lg flex flex-col justify-between gap-gutter-md h-full shadow-sm">
          <div className="flex flex-col gap-gutter-md">
            <header className="flex items-center justify-between gap-gutter-md border-b border-light-outline-variant pb-gutter-xs">
              <div className="flex items-center gap-gutter-xs">
                <span className="material-symbols-outlined text-[20px] text-light-primary" aria-hidden="true">
                  auto_awesome
                </span>
                <h2 className="font-headline text-headline-md font-semibold text-light-on-surface">
                  AI Summary
                </h2>
              </div>
              {!isReadOnly && (
                <button
                  type="button"
                  onClick={handleGenerateSummary}
                  disabled={generatingSummary}
                  className="inline-flex items-center gap-1 px-gutter-sm py-1 rounded bg-light-primary text-light-on-primary font-label text-label-md hover:bg-light-on-primary-container disabled:opacity-50 transition-colors"
                >
                  <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                    refresh
                  </span>
                  <span>{generatingSummary ? 'Synthesizing...' : 'Generate summary'}</span>
                </button>
              )}
            </header>

            {/* Mandatory Regulatory Disclaimer */}
            <div className="rounded bg-low-container text-on-low-container px-gutter-md py-gutter-xs flex items-center gap-gutter-sm text-body-sm">
              <span className="material-symbols-outlined text-[18px] shrink-0" aria-hidden="true">
                info
              </span>
              <p className="font-label text-label-md">
                AI-generated from stored records. Verify before clinical use.
              </p>
            </div>

            {summaryError && (
              <div className="rounded border border-light-error bg-light-error-container p-gutter-sm text-light-on-error-container font-label text-label-md">
                {summaryError}
              </div>
            )}

            {summaryLoading || generatingSummary ? (
              <div className="py-gutter-md flex flex-col gap-gutter-sm">
                <div className="h-4 w-full bg-light-surface-container animate-pulse rounded" />
                <div className="h-4 w-5/6 bg-light-surface-container animate-pulse rounded" />
              </div>
            ) : !summary || !summary.sentences || summary.sentences.length === 0 ? (
              <div className="py-gutter-lg text-center font-body text-body-md text-light-on-surface-variant">
                No summary generated yet.
              </div>
            ) : (
              <ul className="flex flex-col gap-gutter-sm font-body text-body-md text-light-on-surface overflow-y-auto max-h-56">
                {summary.sentences.map((sent, idx) => (
                  <li key={idx} className="leading-relaxed">
                    <span>{sent.text}</span>
                    {sent.cites && sent.cites.length > 0 && (
                      <span className="ml-1 inline-flex flex-wrap gap-1">
                        {sent.cites.map((cid) => (
                          <button
                            key={cid}
                            type="button"
                            onClick={() => jumpToTimelineItem(cid)}
                            className="inline-flex items-center px-1.5 py-0.5 rounded bg-light-primary-container text-light-on-primary-container font-mono text-mono-sm hover:underline"
                            title={`Jump to item ${cid}`}
                          >
                            [cite]
                          </button>
                        ))}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>

          {summary && (
            <div className="pt-gutter-xs border-t border-light-outline-variant flex items-center justify-between text-body-sm text-light-on-surface-variant font-mono">
              <span>Model: {summary.model}</span>
              <span>{summary.generated_at ? new Date(summary.generated_at).toLocaleDateString() : ''}</span>
            </div>
          )}
        </section>
      </div>

      {/* Tabs Navigation: Timeline | Lab trends | Documents */}
      <section className="flex flex-col gap-gutter-lg">
        <div role="tablist" aria-label="Patient record sections" className="flex items-center gap-gutter-xl border-b border-light-outline-variant">
          <button
            role="tab"
            aria-selected={activeTab === 'timeline'}
            onClick={() => setActiveTab('timeline')}
            className={`pb-gutter-sm border-b-2 font-label text-label-lg transition-colors flex items-center gap-2 ${
              activeTab === 'timeline'
                ? 'border-light-primary text-light-primary font-bold'
                : 'border-transparent text-light-on-surface-variant hover:text-light-on-surface'
            }`}
          >
            <span className="material-symbols-outlined text-[18px]">timeline</span>
            <span>Timeline</span>
          </button>

          <button
            role="tab"
            aria-selected={activeTab === 'trends'}
            onClick={() => setActiveTab('trends')}
            className={`pb-gutter-sm border-b-2 font-label text-label-lg transition-colors flex items-center gap-2 ${
              activeTab === 'trends'
                ? 'border-light-primary text-light-primary font-bold'
                : 'border-transparent text-light-on-surface-variant hover:text-light-on-surface'
            }`}
          >
            <span className="material-symbols-outlined text-[18px]">show_chart</span>
            <span>Lab trends</span>
          </button>

          <button
            role="tab"
            aria-selected={activeTab === 'documents'}
            onClick={() => setActiveTab('documents')}
            className={`pb-gutter-sm border-b-2 font-label text-label-lg transition-colors flex items-center gap-2 ${
              activeTab === 'documents'
                ? 'border-light-primary text-light-primary font-bold'
                : 'border-transparent text-light-on-surface-variant hover:text-light-on-surface'
            }`}
          >
            <span className="material-symbols-outlined text-[18px]">description</span>
            <span>Documents</span>
          </button>
        </div>

        {/* TAB 1: TIMELINE */}
        {activeTab === 'timeline' && (
          <div className="flex flex-col gap-gutter-lg">
            {/* Filters Bar */}
            <div className="bg-light-surface border border-light-outline-variant rounded-md p-gutter-md flex flex-wrap items-center justify-between gap-gutter-md shadow-sm">
              <div className="flex flex-wrap items-center gap-gutter-xs" role="group">
                {['all', 'lab', 'medication', 'diagnosis'].map((type) => (
                  <button
                    key={type}
                    type="button"
                    onClick={() => setTypeFilter(type)}
                    className={`px-gutter-md py-1 rounded-full font-label text-label-md capitalize transition-colors ${
                      typeFilter === type
                        ? 'bg-light-primary text-light-on-primary font-semibold'
                        : 'bg-light-surface-container-low text-light-on-surface-variant hover:bg-light-surface-container'
                    }`}
                  >
                    {type}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-gutter-md">
                <label className="flex items-center gap-gutter-xs">
                  <span className="font-label text-label-md text-light-on-surface-variant font-medium">From:</span>
                  <input
                    type="date"
                    value={fromDate}
                    onChange={(e) => setFromDate(e.target.value)}
                    className="rounded border border-light-outline-variant bg-light-surface px-gutter-sm py-1 font-mono text-mono-sm text-light-on-surface"
                  />
                </label>
                <label className="flex items-center gap-gutter-xs">
                  <span className="font-label text-label-md text-light-on-surface-variant font-medium">To:</span>
                  <input
                    type="date"
                    value={toDate}
                    onChange={(e) => setToDate(e.target.value)}
                    className="rounded border border-light-outline-variant bg-light-surface px-gutter-sm py-1 font-mono text-mono-sm text-light-on-surface"
                  />
                </label>
                {(fromDate || toDate) && (
                  <button
                    type="button"
                    onClick={() => {
                      setFromDate('');
                      setToDate('');
                    }}
                    className="text-body-sm text-light-primary hover:underline"
                  >
                    Clear dates
                  </button>
                )}
              </div>
            </div>

            {/* Timeline Item Cards */}
            {timelineLoading ? (
              <div className="flex flex-col gap-gutter-md">
                {[1, 2, 3].map((i) => (
                  <div key={i} className="h-28 rounded bg-light-surface-container animate-pulse" />
                ))}
              </div>
            ) : timelineItems.length === 0 ? (
              <div className="bg-light-surface border border-light-outline-variant rounded-md p-gutter-xl text-center text-light-on-surface-variant font-body text-body-md shadow-sm">
                No timeline records match the current filters.
              </div>
            ) : (
              <div className="flex flex-col gap-gutter-md">
                {timelineItems.map((item) => {
                  const d = item.data;
                  const isHighlighted = highlightedItemId === item.item_id;
                  const isLab = item.item_type === 'lab';
                  const isMed = item.item_type === 'medication';
                  const isDx = item.item_type === 'diagnosis';

                  const isOutOfRange =
                    isLab &&
                    ((d.ref_low !== null && d.ref_low !== undefined && d.value < d.ref_low) ||
                      (d.ref_high !== null && d.ref_high !== undefined && d.value > d.ref_high));

                  return (
                    <article
                      key={item.item_id}
                      id={`item-${item.item_id}`}
                      className={`bg-light-surface border rounded-md p-gutter-lg flex flex-col gap-gutter-sm transition-all shadow-sm ${
                        isHighlighted
                          ? 'border-light-primary ring-2 ring-light-primary ring-offset-2'
                          : 'border-light-outline-variant'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
                        <div className="flex items-center gap-gutter-sm">
                          <span
                            className={`px-gutter-sm py-0.5 rounded text-xs font-bold uppercase tracking-wider ${
                              isLab
                                ? 'bg-light-secondary-container text-light-on-secondary-container'
                                : isMed
                                ? 'bg-light-primary-container text-light-on-primary-container'
                                : 'bg-light-surface-container-high text-light-on-surface'
                            }`}
                          >
                            {item.item_type}
                          </span>
                          <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                            {item.date || 'Undated'}
                          </span>
                        </div>
                        <div className="flex items-center gap-gutter-sm">
                          <span className="px-gutter-sm py-0.5 rounded-full bg-light-surface-container-low text-light-on-surface-variant font-mono text-mono-sm tabular-nums">
                            Confidence {(item.confidence * 100).toFixed(0)}%
                          </span>
                          <span
                            className={`px-gutter-sm py-0.5 rounded-full font-label text-label-md capitalize ${
                              item.review_status === 'confirmed'
                                ? 'bg-success-container text-on-success-container'
                                : item.review_status === 'edited'
                                ? 'bg-light-surface-container text-light-on-surface'
                                : item.review_status === 'rejected'
                                ? 'bg-high-container text-on-high-container'
                                : 'bg-low-container text-on-low-container'
                            }`}
                          >
                            {item.review_status}
                          </span>
                        </div>
                      </div>

                      {/* Item-specific fields */}
                      {isLab && (
                        <div className="flex flex-wrap items-baseline justify-between gap-gutter-md pt-gutter-xs">
                          <div className="flex items-center gap-gutter-sm">
                            <h3 className="font-headline text-title-md font-semibold text-light-on-surface">
                              {d.test_name}
                            </h3>
                            {d.loinc_code && (
                              <span className="font-mono text-mono-sm text-light-on-surface-variant">
                                ({d.loinc_code})
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-gutter-md">
                            <span
                              className={`font-mono text-mono-md font-bold tabular-nums ${
                                isOutOfRange ? 'text-high' : 'text-light-on-surface'
                              }`}
                            >
                              {d.value} {d.unit}
                            </span>
                            {(d.ref_low !== null || d.ref_high !== null) && (
                              <span className="font-body text-body-sm text-light-on-surface-variant tabular-nums">
                                Ref: {d.ref_low ?? '—'} – {d.ref_high ?? '—'}
                              </span>
                            )}
                          </div>
                        </div>
                      )}

                      {isMed && (
                        <div className="grid grid-cols-1 sm:grid-cols-4 gap-gutter-md pt-gutter-xs">
                          <div>
                            <span className="font-label text-label-md text-light-on-surface-variant block">Name</span>
                            <span className="font-headline text-title-md font-semibold text-light-on-surface">
                              {d.name}
                            </span>
                          </div>
                          <div>
                            <span className="font-label text-label-md text-light-on-surface-variant block">Dose</span>
                            <span className="font-mono text-mono-md text-light-on-surface">{d.dose || '—'}</span>
                          </div>
                          <div>
                            <span className="font-label text-label-md text-light-on-surface-variant block">Frequency</span>
                            <span className="font-body text-body-md text-light-on-surface">{d.frequency || '—'}</span>
                          </div>
                          <div>
                            <span className="font-label text-label-md text-light-on-surface-variant block">Duration</span>
                            <span className="font-body text-body-md text-light-on-surface">{d.duration || '—'}</span>
                          </div>
                        </div>
                      )}

                      {isDx && (
                        <div className="flex flex-wrap items-baseline justify-between gap-gutter-md pt-gutter-xs">
                          <h3 className="font-headline text-title-md font-semibold text-light-on-surface">
                            {d.text}
                          </h3>
                          {d.icd10_code && (
                            <span className="px-gutter-sm py-0.5 rounded bg-light-surface-container-low font-mono text-mono-md text-light-on-surface">
                              ICD-10: {d.icd10_code}
                            </span>
                          )}
                        </div>
                      )}

                      {!isReadOnly && <ItemHistory itemId={item.item_id} />}
                    </article>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* TAB 2: LAB TRENDS */}
        {activeTab === 'trends' && (
          <div className="flex flex-col gap-gutter-lg">
            <div className="bg-light-surface border border-light-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-lg shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-gutter-md">
                <label className="flex items-center gap-gutter-sm">
                  <span className="font-label text-label-lg font-medium text-light-on-surface">Select Lab Test:</span>
                  <select
                    value={selectedKey}
                    onChange={(e) => setSelectedKey(e.target.value)}
                    className="rounded border border-light-outline-variant bg-light-surface px-gutter-md py-1.5 font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                  >
                    {labTests.map((t) => (
                      <option key={t.key} value={t.key}>
                        {t.test_name} ({t.key}) [{t.count} point{t.count === 1 ? '' : 's'}]
                      </option>
                    ))}
                  </select>
                </label>

                <div className="flex items-center gap-gutter-md font-body text-body-sm text-light-on-surface-variant">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-3 h-3 rounded-sm bg-success-container inline-block border border-success/40" />
                    <span>Reference range</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-high inline-block" />
                    <span>Out of range</span>
                  </span>
                </div>
              </div>

              {trendLoading ? (
                <div className="h-64 w-full rounded bg-light-surface-container animate-pulse" />
              ) : (
                <TrendChart trendData={trendData} />
              )}
            </div>
          </div>
        )}

        {/* TAB 3: DOCUMENTS */}
        {activeTab === 'documents' && (
          <div className="flex flex-col gap-gutter-lg">
            {/* Upload Area (Doctor / Admin only) */}
            {!isReadOnly && (
              <div className="bg-light-surface border border-dashed border-light-outline rounded-md p-gutter-xl flex flex-col items-center text-center gap-gutter-sm shadow-sm">
                <span className="material-symbols-outlined text-[36px] text-light-primary" aria-hidden="true">
                  upload_file
                </span>
                <h3 className="font-headline text-title-md font-semibold text-light-on-surface">
                  Upload medical document
                </h3>
                <p className="font-body text-body-sm text-light-on-surface-variant max-w-md">
                  PDF, PNG, JPG, or JPEG up to 20 MB. Stored encrypted, then extracted into structured timeline records.
                </p>

                <input
                  type="file"
                  ref={fileInputRef}
                  accept=".pdf,.png,.jpg,.jpeg"
                  className="hidden"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) handleFileUpload(file);
                  }}
                />

                <div className="flex flex-wrap items-center justify-center gap-gutter-sm mt-gutter-xs">
                  <button
                    type="button"
                    disabled={uploading}
                    onClick={() => fileInputRef.current?.click()}
                    className="px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-lg hover:bg-light-on-primary-container disabled:opacity-50 transition-colors shadow-sm"
                  >
                    {uploading ? 'Processing file...' : 'Choose file to upload'}
                  </button>
                </div>

                {uploadStatusMsg && (
                  <div className="mt-gutter-xs flex items-center gap-2 text-body-sm text-light-primary font-medium">
                    <span className="animate-spin inline-block">⏳</span>
                    <span>{uploadStatusMsg}</span>
                  </div>
                )}

                {uploadError && (
                  <div className="mt-gutter-xs rounded border border-light-error bg-light-error-container px-gutter-md py-gutter-xs text-light-on-error-container font-label text-label-md">
                    {uploadError}
                  </div>
                )}
              </div>
            )}

            {/* Document List Table */}
            <div className="bg-light-surface border border-light-outline-variant rounded-md overflow-hidden shadow-sm">
              <header className="px-gutter-lg py-gutter-md border-b border-light-outline-variant bg-light-surface-container-low flex items-center justify-between">
                <h3 className="font-headline text-title-md font-semibold text-light-on-surface">
                  Stored Documents
                </h3>
                <span className="font-mono text-mono-sm text-light-on-surface-variant">
                  {documents.length} document{documents.length === 1 ? '' : 's'}
                </span>
              </header>

              {docsLoading ? (
                <div className="p-gutter-xl flex flex-col gap-gutter-sm">
                  {[1, 2].map((i) => (
                    <div key={i} className="h-10 bg-light-surface-container animate-pulse rounded" />
                  ))}
                </div>
              ) : documents.length === 0 ? (
                <div className="p-gutter-xl text-center text-light-on-surface-variant font-body text-body-md">
                  No documents uploaded for this patient yet.
                </div>
              ) : (
                <table className="w-full text-left border-collapse">
                  <thead className="bg-light-surface-container-low border-b border-light-outline-variant">
                    <tr>
                      <th className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                        Filename
                      </th>
                      <th className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                        Type
                      </th>
                      <th className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                        Pages
                      </th>
                      <th className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                        Uploaded
                      </th>
                      <th className="px-gutter-md py-gutter-sm font-label text-label-md text-light-on-surface-variant">
                        Status
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-light-outline-variant">
                    {documents.map((doc) => (
                      <tr key={doc.document_id} className="hover:bg-light-surface-container-low/50">
                        <td className="px-gutter-md py-gutter-md font-mono text-mono-md text-light-on-surface">
                          {doc.filename}
                        </td>
                        <td className="px-gutter-md py-gutter-md font-label text-label-md capitalize text-light-on-surface">
                          {doc.doc_type || '—'}
                        </td>
                        <td className="px-gutter-md py-gutter-md font-mono text-mono-md tabular-nums text-light-on-surface">
                          {doc.page_count ?? '—'}
                        </td>
                        <td className="px-gutter-md py-gutter-md font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                          {doc.uploaded_at ? new Date(doc.uploaded_at).toLocaleString() : '—'}
                        </td>
                        <td className="px-gutter-md py-gutter-md">
                          <span
                            className={`px-2 py-0.5 rounded-full font-label text-label-md uppercase text-xs font-bold ${
                              doc.status === 'done'
                                ? 'bg-success-container text-on-success-container'
                                : doc.status === 'failed'
                                ? 'bg-high-container text-on-high-container'
                                : 'bg-low-container text-on-low-container'
                            }`}
                          >
                            {doc.status}
                          </span>
                          {doc.error && (
                            <p className="mt-1 font-body text-body-sm text-high">{doc.error}</p>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        )}
      </section>
    </main>
  );
}
