import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import {
  getPatient,
  getTimeline,
  getLabTests,
  getLabTrend,
  getDocuments,
  getDocument,
  uploadDocument,
  getAlerts,
  getSummary,
  generateSummary,
  askRecords,
} from '../api/client';
import { useAuth } from '../context/AuthContext';
import TrendChart from '../components/TrendChart';
import ItemHistory from '../components/ItemHistory';
import SurgicalPlans from '../components/SurgicalPlans';
import AskChat from '../components/AskChat';
import { CWIcon, Chip, StatusChip, ConfidenceMeter, RangeRuler } from '../components/ChartwellUI';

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
  const [activeTab, setActiveTab] = useState('timeline');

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
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef(null);

  // Highlighted item reference for alert/citation jump
  const [highlightedItemId, setHighlightedItemId] = useState(null);

  const loadPatientData = useCallback(async () => {
    if (!patientId) return;
    setLoadingPatient(true);
    setPatientError('');
    try {
      const pData = await getPatient(patientId);
      setPatient(pData);
    } catch (err) {
      setPatientError(err.message || 'Unable to load patient record.');
    } finally {
      setLoadingPatient(false);
    }
  }, [patientId]);

  const loadAlerts = useCallback(async () => {
    if (!patientId) return;
    try {
      const data = await getAlerts(patientId);
      setAlerts(data?.items || []);
    } catch {
      // ignore background error
    }
  }, [patientId]);

  const loadSummary = useCallback(async () => {
    if (!patientId) return;
    setSummaryLoading(true);
    try {
      const data = await getSummary(patientId);
      setSummary(data);
    } catch {
      setSummary(null);
    } finally {
      setSummaryLoading(false);
    }
  }, [patientId]);

  const loadTimeline = useCallback(async () => {
    if (!patientId) return;
    setTimelineLoading(true);
    try {
      const data = await getTimeline(patientId, {
        item_type: typeFilter !== 'all' ? typeFilter : undefined,
        from: fromDate || undefined,
        to: toDate || undefined,
        limit: 100,
      });
      setTimelineItems(data?.items || []);
    } catch {
      // ignore error
    } finally {
      setTimelineLoading(false);
    }
  }, [patientId, typeFilter, fromDate, toDate]);

  const loadLabTests = useCallback(async () => {
    if (!patientId) return;
    try {
      const data = await getLabTests(patientId);
      const tests = data?.items || [];
      setLabTests(tests);
      if (tests.length > 0 && !selectedKey) {
        setSelectedKey(tests[0].key);
      }
    } catch {
      // ignore
    }
  }, [patientId, selectedKey]);

  const loadDocuments = useCallback(async () => {
    if (!patientId) return;
    setDocsLoading(true);
    try {
      const data = await getDocuments(patientId, { limit: 50 });
      setDocuments(data?.items || []);
    } catch {
      // ignore
    } finally {
      setDocsLoading(false);
    }
  }, [patientId]);

  useEffect(() => {
    loadPatientData();
    loadAlerts();
    loadSummary();
    loadLabTests();
    loadDocuments();
  }, [loadPatientData, loadAlerts, loadSummary, loadLabTests, loadDocuments]);

  useEffect(() => {
    loadTimeline();
  }, [loadTimeline]);

  useEffect(() => {
    if (!patientId || !selectedKey) return;
    setTrendLoading(true);
    getLabTrend(patientId, selectedKey)
      .then((data) => setTrendData(data))
      .catch(() => setTrendData(null))
      .finally(() => setTrendLoading(false));
  }, [patientId, selectedKey]);

  const handleGenerateSummary = async () => {
    if (isReadOnly) return;
    setGeneratingSummary(true);
    setSummaryError('');
    try {
      const res = await generateSummary(patientId);
      setSummary(res);
    } catch (err) {
      setSummaryError(err.message || 'Failed to generate AI summary.');
    } finally {
      setGeneratingSummary(false);
    }
  };

  const handleFileUpload = async (file) => {
    if (!file || isReadOnly) return;
    setUploading(true);
    setUploadError('');
    setUploadStatusMsg(`Encrypting & uploading ${file.name}...`);

    try {
      const res = await uploadDocument(patientId, file);
      const docId = res.document_id;
      setUploadStatusMsg('Uploaded. Extracting clinical data...');

      let attempts = 0;
      const poll = async () => {
        attempts += 1;
        try {
          const doc = await getDocument(docId);
          if (doc.status === 'done') {
            setUploading(false);
            setUploadStatusMsg(`Done: ${doc.filename} extracted.`);
            loadDocuments();
            loadTimeline();
            loadAlerts();
            loadLabTests();
            return;
          } else if (doc.status === 'failed') {
            setUploading(false);
            setUploadError(`Extraction failed: ${doc.error || 'Unreadable file'}`);
            setUploadStatusMsg('');
            loadDocuments();
            return;
          } else if (attempts < 45) {
            setTimeout(poll, 1000);
          } else {
            setUploading(false);
            setUploadStatusMsg('Processing taking longer than expected. Refresh shortly.');
            loadDocuments();
          }
        } catch {
          setUploading(false);
          setUploadError('Error polling document status.');
        }
      };
      setTimeout(poll, 1000);
    } catch (err) {
      setUploading(false);
      setUploadStatusMsg('');
      if (err.status === 409) {
        setUploadError('Duplicate document: this exact file already exists for this patient.');
      } else if (err.status === 413) {
        setUploadError('File too large: exceeds 20 MB limit.');
      } else if (err.status === 415) {
        setUploadError('Unsupported media type: only PDF, PNG, and JPG are accepted.');
      } else {
        setUploadError(err.message || 'Upload failed.');
      }
    }
  };

  const jumpToTimelineItem = (itemId) => {
    setActiveTab('timeline');
    setTypeFilter('all');
    setHighlightedItemId(itemId);
    setTimeout(() => {
      const el = document.getElementById(`item-${itemId}`);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }, 150);
    setTimeout(() => {
      setHighlightedItemId(null);
    }, 3500);
  };

  if (loadingPatient) {
    return (
      <main className="flex-1 min-w-0 px-10 max-md:px-5 pt-5 pb-20 space-y-6">
        <div className="sk h-16 w-2/3" />
        <div className="grid gap-6 xl:grid-cols-2">
          <div className="sk h-64" />
          <div className="sk h-64" />
        </div>
      </main>
    );
  }

  if (patientError || !patient) {
    return (
      <main className="flex-1 min-w-0 px-10 max-md:px-5 pt-12 pb-20">
        <div className="max-w-[560px] border-l-4 border-signal bg-signal-wash p-8 space-y-4">
          <p className="font-mono text-label uppercase text-signal-ink flex items-center gap-2">
            <CWIcon name="alert" className="w-4 h-4" />
            Access or record error
          </p>
          <h2 className="font-serif text-[44px] leading-none text-ink">
            Unable to load patient record
          </h2>
          <p className="text-ink-2 text-[15px]">
            {patientError || 'Patient does not exist or access was denied.'}
          </p>
          {!isReadOnly && (
            <Link
              to="/patients"
              className="inline-block border-2 border-ink px-4 py-2 font-semibold hover:bg-ink hover:text-paper transition-colors"
            >
              Return to Patients
            </Link>
          )}
        </div>
      </main>
    );
  }

  const unreviewedCount = timelineItems.filter((i) => i.review_status === 'unreviewed').length;
  const latestTrendVal = trendData?.points?.length ? trendData.points[trendData.points.length - 1] : null;
  const prevTrendVal =
    trendData?.points?.length > 1 ? trendData.points[trendData.points.length - 2] : null;
  const trendDelta =
    latestTrendVal && prevTrendVal
      ? +(latestTrendVal.value - prevTrendVal.value).toFixed(2)
      : null;
  const trendOut = latestTrendVal
    ? (latestTrendVal.ref_low != null && latestTrendVal.value < latestTrendVal.ref_low) ||
      (latestTrendVal.ref_high != null && latestTrendVal.value > latestTrendVal.ref_high)
    : false;

  return (
    <main className="flex-1 min-w-0 px-10 max-md:px-5 pt-5 pb-20">
      {/* Breadcrumb */}
      <nav aria-label="Breadcrumb" className="font-mono text-[12px] text-ink-3 flex gap-2 items-center h-7">
        {isPatient ? (
          <span className="text-ink" aria-current="page">
            My record
          </span>
        ) : (
          <>
            <Link to="/patients" className="hover:text-ink underline-offset-4 hover:underline">
              All Patients
            </Link>
            <span aria-hidden="true">/</span>
            <span className="text-ink" aria-current="page">
              {patient.full_name}
            </span>
          </>
        )}
      </nav>

      {/* Read-only lock notice */}
      {isReadOnly && (
        <div
          className={`mt-2 mb-4 flex items-start gap-3 px-4 py-3 reveal ${
            isExternalPatient
              ? 'border-2 border-ink bg-paper-2'
              : 'border border-rule-2 bg-paper-3'
          }`}
          role="note"
        >
          <CWIcon name="lock" className="w-5 h-5 mt-0.5 text-ink-2" />
          <p className="text-ink-2 text-[14px]">
            <b className="text-ink">
              {isExternalPatient ? 'Cross-hospital read-only access' : 'Read-only patient view'}
            </b>{' '}
            —{' '}
            {isExternalPatient
              ? 'Approved temporary read access. Uploads, edits, and review actions are disabled and every view is logged.'
              : 'You can inspect your own record. Uploads and clinical review are managed by your care team.'}
          </p>
        </div>
      )}

      {/* Editorial Patient Header + Big Serif KPIs */}
      <div className="flex flex-wrap items-end justify-between gap-8 pt-2 pb-6 reveal" style={{ '--i': 0 }}>
        <div>
          <h1 className="font-serif text-[clamp(44px,5.2vw,74px)] leading-[.95]">
            {patient.full_name}
          </h1>
          <p className="font-mono text-[13px] text-ink-3 mt-2 capitalize">
            {patient.sex} · DOB {patient.date_of_birth}
            {patient.external_id ? ` · ${patient.external_id}` : ''}
          </p>
        </div>

        <dl className="flex gap-10 max-sm:gap-6">
          <div>
            <dd className="font-serif text-[60px] leading-[.85] tnum">{documents.length}</dd>
            <dt className="font-mono text-label uppercase text-ink-3 mt-2">Documents</dt>
          </div>
          <div>
            <dd
              className={`font-serif text-[60px] leading-[.85] tnum ${
                alerts.length ? 'text-signal-ink' : ''
              }`}
            >
              {alerts.length}
            </dd>
            <dt className="font-mono text-label uppercase text-ink-3 mt-2">
              {isPatient ? 'Out of range' : 'Alerts'}
            </dt>
          </div>
          {!isReadOnly && (
            <div>
              <dd
                className={`font-serif text-[60px] leading-[.85] tnum ${
                  unreviewedCount ? 'text-warn' : ''
                }`}
              >
                {unreviewedCount}
              </dd>
              <dt className="font-mono text-label uppercase text-ink-3 mt-2">Unreviewed</dt>
            </div>
          )}
        </dl>
      </div>

      {/* Alerts + AI Summary Split Cards */}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] mb-10 reveal" style={{ '--i': 1 }}>
        {/* Lab Alerts */}
        <section className="border-2 border-ink bg-paper-2 self-start">
          <div className="px-5 py-4 flex items-end justify-between gap-3">
            <div>
              <h2 className="font-serif text-[34px] leading-none">Lab Alerts</h2>
              <p className="text-ink-2 text-[13px] mt-1.5">
                Values flagged against the lab’s own reference range.
              </p>
            </div>
            <span className="font-mono text-[12px] text-signal-ink tnum">
              {alerts.length} flagged
            </span>
          </div>

          {alerts.length === 0 ? (
            <div className="border-t border-rule px-5 py-8 text-center font-mono text-[13px] text-ink-3">
              No out-of-range lab values detected.
            </div>
          ) : (
            <div className="max-h-72 overflow-y-auto">
              {alerts.map((alert) => (
                <button
                  key={alert.item_id}
                  type="button"
                  onClick={() => jumpToTimelineItem(alert.item_id)}
                  className="rowx group w-full text-left grid items-center gap-4 border-t border-rule px-5 py-3.5 grid-cols-[minmax(0,1fr)_auto_auto_16px] 2xl:grid-cols-[minmax(0,1fr)_120px_auto_auto_16px]"
                >
                  <span className="min-w-0">
                    <span className="block font-semibold truncate">{alert.test_name}</span>
                    <span className="block font-mono text-[12px] text-ink-3">
                      {alert.collected_on || 'Undated'} · ref {alert.ref_low ?? '—'}–{alert.ref_high ?? '—'}
                    </span>
                  </span>
                  <span className="max-2xl:hidden">
                    <RangeRuler
                      value={alert.value}
                      low={alert.ref_low}
                      high={alert.ref_high}
                      width={120}
                    />
                  </span>
                  <span className="flex items-baseline gap-1.5">
                    <span className="font-serif text-[34px] leading-none tnum text-signal-ink">
                      {alert.value}
                    </span>
                    <span className="font-mono text-[11px] text-ink-3 max-sm:hidden">
                      {alert.unit}
                    </span>
                  </span>
                  <span>
                    <Chip kind="hi">
                      {alert.direction === 'high' ? '↑ ' : '↓ '}
                      {alert.direction}
                    </Chip>
                  </span>
                  <span className="text-ink-3 group-hover:text-signal group-hover:translate-x-1 transition-transform duration-150">
                    <CWIcon name="arrow" className="w-4 h-4" />
                  </span>
                </button>
              ))}
            </div>
          )}
          <p className="px-5 py-2.5 border-t border-rule font-mono text-[11px] text-ink-3">
            Select a result to open it in the timeline.
          </p>
        </section>

        {/* AI Summary */}
        <section className="border-2 border-ink bg-paper-2 flex flex-col justify-between">
          <div>
            <div className="px-6 py-4 flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-serif text-[34px] leading-none">AI Summary</h2>
              {!isReadOnly && (
                <button
                  type="button"
                  onClick={handleGenerateSummary}
                  disabled={generatingSummary}
                  className={`inline-flex items-center gap-2 border-2 px-4 py-2 font-semibold text-[14px] transition-colors ${
                    summary
                      ? 'border-ink bg-transparent text-ink hover:bg-paper-3'
                      : 'border-signal bg-signal text-paper-2 hover:bg-signal-ink'
                  } disabled:opacity-50`}
                >
                  <CWIcon name="doc" className="w-4 h-4" />
                  <span>{generatingSummary ? 'Synthesizing...' : 'Generate summary'}</span>
                </button>
              )}
            </div>

            <div className="flex border-y-2 border-ink bg-paper">
              <span className="w-3 bg-signal shrink-0" />
              <div className="px-5 py-3">
                <p className="font-semibold text-[14px] leading-5">
                  AI-generated from stored records. Verify before clinical use.
                </p>
                <p className="text-ink-2 text-[13px] leading-[18px] mt-0.5">
                  Not a diagnosis. Statements without valid record citations are dropped.
                </p>
              </div>
            </div>

            {summaryError && (
              <div className="p-5">
                <div className="border-l-4 border-signal bg-signal-wash px-4 py-3 text-signal-ink text-[13px]">
                  {summaryError}
                </div>
              </div>
            )}

            {summaryLoading || generatingSummary ? (
              <div className="px-6 py-6 space-y-3">
                <div className="sk h-5 w-11/12" />
                <div className="sk h-5 w-full" />
                <div className="sk h-5 w-4/5" />
              </div>
            ) : !summary || !summary.sentences || summary.sentences.length === 0 ? (
              <div className="py-12 px-6 text-center text-ink-2">
                <h3 className="font-serif text-[32px] leading-none text-ink">No summary generated yet</h3>
                <p className="text-[14px] mt-2">
                  Synthesizes stored non-rejected clinical items into cited sentences.
                </p>
              </div>
            ) : (
              <div className="px-6 py-5 space-y-4 max-h-64 overflow-y-auto">
                {summary.sentences.map((sent, idx) => (
                  <p key={idx} className="font-serif text-[clamp(20px,1.6vw,24px)] leading-[1.25]">
                    {sent.text}{' '}
                    {sent.cites &&
                      sent.cites.map((cid, cIdx) => (
                        <button
                          key={cid}
                          type="button"
                          onClick={() => jumpToTimelineItem(cid)}
                          className="inline-flex align-[2px] ml-1 px-1.5 h-[22px] items-center justify-center bg-ink text-paper font-mono text-[11px] hover:bg-signal transition-colors"
                          title={`Jump to item ${cid}`}
                        >
                          [{cIdx + 1}]
                        </button>
                      ))}
                  </p>
                ))}
              </div>
            )}
          </div>

          {summary && (
            <div className="px-6 py-3 border-t border-rule flex items-center justify-between font-mono text-[12px] text-ink-3">
              <span>Model: {summary.model}</span>
              <span>
                {summary.generated_at ? new Date(summary.generated_at).toLocaleDateString() : ''}
              </span>
            </div>
          )}
        </section>
      </div>

      {/* Editorial Underline Tabs */}
      <div
        role="tablist"
        aria-label="Patient record sections"
        className="flex gap-9 max-sm:gap-5 border-b-2 border-ink overflow-x-auto reveal"
        style={{ '--i': 2 }}
      >
        {[
          { key: 'timeline', label: 'Timeline', icon: 'list' },
          { key: 'trends', label: 'Lab trends', icon: 'trend' },
          { key: 'documents', label: 'Documents', icon: 'upload' },
          { key: 'plans', label: 'Surgical plans', icon: 'edit' },
          { key: 'ask', label: 'Ask AI', icon: 'search' },
        ].map((tab) => {
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              role="tab"
              type="button"
              aria-selected={active}
              onClick={() => setActiveTab(tab.key)}
              className={`relative flex items-center gap-2.5 pt-3 pb-2.5 -mb-[2px] border-b-4 text-[16px] whitespace-nowrap transition-colors duration-150 ${
                active
                  ? 'border-signal text-ink font-semibold'
                  : 'border-transparent text-ink-2 hover:text-ink'
              }`}
            >
              <CWIcon name={tab.icon} className="w-[18px] h-[18px] max-sm:hidden" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* Tab Content */}
      <div className="pt-7 min-h-[420px]">
        {/* TAB 1: TIMELINE */}
        {activeTab === 'timeline' && (
          <div className="fadein">
            <div className="flex flex-wrap items-center justify-between gap-4 mb-5">
              <div className="inline-flex border border-ink" role="group" aria-label="Filter items">
                {['all', 'lab', 'medication', 'diagnosis'].map((t, idx) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setTypeFilter(t)}
                    className={`px-3.5 py-2 text-[14px] capitalize transition-colors ${
                      idx ? 'border-l border-ink' : ''
                    } ${typeFilter === t ? 'bg-ink text-paper' : 'hover:bg-paper-3'}`}
                  >
                    {t}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-3 font-mono text-[12px] text-ink-3">
                <label className="flex items-center gap-2 uppercase">
                  <span>From</span>
                  <input
                    type="date"
                    value={fromDate}
                    onChange={(e) => setFromDate(e.target.value)}
                    className="border border-rule-2 bg-paper-2 px-2.5 py-1.5 text-ink focus:border-signal focus:outline-none"
                  />
                </label>
                <label className="flex items-center gap-2 uppercase">
                  <span>To</span>
                  <input
                    type="date"
                    value={toDate}
                    onChange={(e) => setToDate(e.target.value)}
                    className="border border-rule-2 bg-paper-2 px-2.5 py-1.5 text-ink focus:border-signal focus:outline-none"
                  />
                </label>
                {(fromDate || toDate || typeFilter !== 'all') && (
                  <button
                    type="button"
                    onClick={() => {
                      setTypeFilter('all');
                      setFromDate('');
                      setToDate('');
                    }}
                    className="underline underline-offset-4 decoration-signal text-ink"
                  >
                    Reset
                  </button>
                )}
              </div>
            </div>

            {timelineLoading ? (
              <div className="border-t-2 border-ink pt-4 space-y-3">
                {[1, 2, 3].map((i) => (
                  <div key={i} className="sk h-20 w-full" />
                ))}
              </div>
            ) : timelineItems.length === 0 ? (
              <div className="border-t-2 border-ink py-16 text-center">
                <h3 className="font-serif text-[36px] leading-none">No extracted records</h3>
                <p className="text-ink-2 mt-2">
                  Upload medical documents under Documents or widen your filters.
                </p>
              </div>
            ) : (
              <div className="border-t-2 border-ink">
                {timelineItems.map((item) => {
                  const isHighlighted = highlightedItemId === item.item_id;
                  const lowConf = item.confidence < 0.8 && !isPatient;
                  const d = item.data || {};
                  const isOut =
                    item.item_type === 'lab' &&
                    ((d.ref_low != null && d.value < d.ref_low) ||
                      (d.ref_high != null && d.value > d.ref_high));

                  return (
                    <article
                      key={item.item_id}
                      id={`item-${item.item_id}`}
                      className={`rowx scroll-mt-32 border-t border-rule py-4 px-4 transition-all ${
                        isHighlighted
                          ? 'ring-2 ring-signal flash'
                          : lowConf
                          ? 'bg-warn-tint/45 border-l-4 border-l-warn-mark border-dashed'
                          : ''
                      }`}
                    >
                      <div className="grid items-center gap-4 grid-cols-[110px_110px_minmax(0,1.6fr)_130px_120px] max-xl:grid-cols-[1fr_auto]">
                        <p className="font-mono text-[13px] text-ink-2 tnum">
                          {item.date || 'Undated'}
                        </p>
                        <div className="max-xl:hidden">
                          <Chip kind="mute">{item.item_type}</Chip>
                        </div>
                        <div className="min-w-0">
                          {item.item_type === 'lab' && (
                            <>
                              <p className="font-mono text-label uppercase text-ink-3">
                                {d.test_name}
                                {d.loinc_code ? ` · LOINC ${d.loinc_code}` : ''}
                              </p>
                              <div className="flex items-baseline gap-2 flex-wrap">
                                <span
                                  className={`font-serif text-[36px] leading-[1.1] tnum ${
                                    isOut ? 'text-signal-ink' : ''
                                  }`}
                                >
                                  {d.value}
                                </span>
                                <span className="font-mono text-[12px] text-ink-3">{d.unit}</span>
                                {(d.ref_low != null || d.ref_high != null) && (
                                  <span className="font-mono text-[11px] text-ink-3">
                                    (ref {d.ref_low ?? '—'}–{d.ref_high ?? '—'})
                                  </span>
                                )}
                              </div>
                            </>
                          )}
                          {item.item_type === 'medication' && (
                            <>
                              <p className="font-mono text-label uppercase text-ink-3">Medication</p>
                              <p className="font-serif text-[32px] leading-[1.1]">{d.name}</p>
                              <p className="font-mono text-[12px] text-ink-2">
                                {[d.dose, d.frequency, d.duration].filter(Boolean).join(' · ') || '—'}
                              </p>
                            </>
                          )}
                          {item.item_type === 'diagnosis' && (
                            <>
                              <p className="font-mono text-label uppercase text-ink-3">
                                Diagnosis {d.icd10_code ? `· ${d.icd10_code}` : ''}
                              </p>
                              <p className="font-serif text-[28px] leading-[1.15]">{d.text}</p>
                            </>
                          )}
                        </div>

                        <div className="max-xl:hidden">
                          {!isPatient && <ConfidenceMeter confidence={item.confidence} />}
                        </div>

                        <div className="justify-self-end flex flex-col items-end gap-1.5">
                          <StatusChip status={item.review_status} />
                          {!isReadOnly && (
                            <button
                              type="button"
                              onClick={() => navigate('/review-queue')}
                              className="font-mono text-[11px] uppercase tracking-[.08em] text-ink-3 hover:text-signal-ink"
                            >
                              Open in review
                            </button>
                          )}
                        </div>
                      </div>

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
          <div className="fadein">
            {labTests.length === 0 ? (
              <div className="border-t-2 border-ink py-16 text-center">
                <h3 className="font-serif text-[36px] leading-none">No lab trends yet</h3>
                <p className="text-ink-2 mt-2">
                  Upload lab reports containing dated numeric test results to plot trends.
                </p>
              </div>
            ) : (
              <div className="grid gap-10 lg:grid-cols-[260px_minmax(0,1fr)]">
                <div>
                  <label className="block mb-4">
                    <span className="font-mono text-label uppercase text-ink-3 block mb-1.5">
                      Select Lab Test
                    </span>
                    <select
                      aria-label="Select Lab Test"
                      value={selectedKey}
                      onChange={(e) => setSelectedKey(e.target.value)}
                      className="w-full border border-rule-2 bg-paper-2 px-3 py-2 font-sans text-[14px] text-ink focus:border-signal focus:outline-none"
                    >
                      {labTests.map((t) => (
                        <option key={t.key} value={t.key}>
                          {t.test_name} {t.loinc_code ? `(${t.loinc_code})` : ''} — {t.count} reports
                        </option>
                      ))}
                    </select>
                  </label>

                  <div className="border-t border-ink max-lg:hidden" role="group" aria-label="Lab tests">
                    {labTests.map((t) => (
                      <button
                        key={t.key}
                        type="button"
                        onClick={() => setSelectedKey(t.key)}
                        className={`w-full text-left flex items-center justify-between gap-2 px-3.5 py-3 border-l-4 border-b border-b-rule transition-colors ${
                          t.key === selectedKey
                            ? 'border-l-signal bg-paper-2'
                            : 'border-l-transparent hover:bg-paper-2'
                        }`}
                      >
                        <span className="min-w-0">
                          <span className="block font-semibold truncate">{t.test_name}</span>
                          <span className="block font-mono text-[11px] text-ink-3">
                            {t.loinc_code ? `LOINC ${t.loinc_code}` : 'unmapped'} · {t.count} pts
                          </span>
                        </span>
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  {trendLoading ? (
                    <div className="sk h-80 w-full" />
                  ) : (
                    <>
                      {trendData && (
                        <div className="flex flex-wrap items-end justify-between gap-6 mb-4">
                          <div>
                            <h2 className="font-serif text-[46px] leading-none">
                              {trendData.test_name}
                            </h2>
                            <p className="font-mono text-[13px] text-ink-3 mt-2">
                              {trendData.key} · {trendData.points?.length || 0} dated reports
                            </p>
                          </div>

                          {latestTrendVal && (
                            <div className="text-right">
                              <div className="flex items-baseline justify-end gap-2">
                                <span
                                  className={`font-serif text-[82px] leading-[.85] tnum ${
                                    trendOut ? 'text-signal-ink' : ''
                                  }`}
                                >
                                  {latestTrendVal.value}
                                </span>
                                <span className="font-mono text-[15px] text-ink-3">
                                  {trendData.unit}
                                </span>
                              </div>
                              <div className="mt-2 flex items-center justify-end gap-2">
                                <Chip kind={trendOut ? 'hi' : 'ok'}>
                                  {trendOut
                                    ? latestTrendVal.value > latestTrendVal.ref_high
                                      ? '↑ high'
                                      : '↓ low'
                                    : 'In range'}
                                </Chip>
                                {trendDelta !== null && (
                                  <span className="font-mono text-[12px] text-ink-3 tnum">
                                    {trendDelta >= 0 ? '+' : ''}
                                    {trendDelta} vs prior
                                  </span>
                                )}
                              </div>
                            </div>
                          )}
                        </div>
                      )}
                      <TrendChart trendData={trendData} />
                    </>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 5: ASK AI ABOUT THE RECORD */}
        {activeTab === 'ask' && (
          <div className="fadein max-w-[720px]">
            <AskChat
              label="Ask about my record"
              subtitle="Ask about your results, medicines or diagnoses. Answers are based on the records stored here."
              starters={['What do my latest results mean?', 'Is anything out of range?']}
              ask={(q, history) => askRecords(patientId, q, history)}
            />
          </div>
        )}

        {/* TAB 4: SURGICAL PLANS */}
        {activeTab === 'plans' && (
          <SurgicalPlans patientId={patientId} canEdit={!isReadOnly} />
        )}

        {/* TAB 3: DOCUMENTS */}
        {activeTab === 'documents' && (
          <div className={`grid gap-10 fadein ${isReadOnly ? '' : 'lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]'}`}>
            {!isReadOnly && (
              <div>
                <h2 className="font-mono text-label uppercase text-ink-3 mb-3">
                  Upload medical document
                </h2>
                <div
                  onClick={() => !uploading && fileInputRef.current?.click()}
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragOver(true);
                  }}
                  onDragLeave={() => setDragOver(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setDragOver(false);
                    if (e.dataTransfer.files?.[0]) handleFileUpload(e.dataTransfer.files[0]);
                  }}
                  className={`drop ${
                    dragOver ? 'over' : ''
                  } block border-2 border-dashed border-ink px-8 py-12 text-center cursor-pointer transition-colors hover:bg-paper-2`}
                >
                  <span className="mx-auto w-12 h-12 flex items-center justify-center border-2 border-ink">
                    <CWIcon name="upload" className="w-6 h-6" />
                  </span>
                  <span className="block font-serif text-[32px] leading-[1.05] mt-4">
                    {uploading ? 'Processing document...' : 'Drop a document here'}
                  </span>
                  <span className="block text-ink-2 mt-1">
                    PDF, PNG or JPG · up to 20 MB each (encrypted at rest)
                  </span>
                  <span className="inline-block mt-5 font-semibold underline underline-offset-4 decoration-signal decoration-2">
                    or browse files
                  </span>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg"
                    className="sr-only"
                    onChange={(e) => {
                      if (e.target.files?.[0]) handleFileUpload(e.target.files[0]);
                      e.target.value = '';
                    }}
                  />
                </div>

                {uploadStatusMsg && (
                  <div className="mt-4 border-l-4 border-ok bg-ok-tint px-4 py-3 text-ok font-mono text-[13px]">
                    {uploadStatusMsg}
                  </div>
                )}

                {uploadError && (
                  <div
                    className="mt-4 border-l-4 border-signal bg-signal-wash px-4 py-3 text-signal-ink font-mono text-[13px]"
                    role="alert"
                  >
                    {uploadError}
                  </div>
                )}
              </div>
            )}

            <div>
              <div className="flex items-end justify-between mb-3">
                <p className="font-mono text-label uppercase text-ink-3">Stored documents</p>
                <p className="font-mono text-[12px] text-ink-3 tnum">
                  {documents.filter((d) => d.status === 'done').length} of {documents.length} processed
                </p>
              </div>

              {docsLoading ? (
                <div className="sk h-40 w-full" />
              ) : documents.length === 0 ? (
                <div className="border-t-2 border-ink py-12 text-center text-ink-3 font-mono text-[13px]">
                  No documents uploaded for this patient yet.
                </div>
              ) : (
                <div className="border-t-2 border-ink overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="font-mono text-label uppercase text-ink-3">
                        <th className="py-3 pr-4 font-normal">Filename</th>
                        <th className="py-3 px-4 font-normal">Type</th>
                        <th className="py-3 px-4 font-normal">Status</th>
                        <th className="py-3 pl-4 font-normal max-sm:hidden">Uploaded</th>
                      </tr>
                    </thead>
                    <tbody>
                      {documents.map((doc) => (
                        <tr key={doc.document_id} className="rowx border-t border-rule">
                          <td className="py-3.5 pr-4 font-mono text-[13px] font-medium">
                            <span className="block">{doc.filename}</span>
                            {doc.status === 'failed' && doc.error && (
                              <span className="block text-[12px] text-signal-ink font-sans mt-0.5">
                                {doc.error}
                              </span>
                            )}
                          </td>
                          <td className="py-3.5 px-4 font-mono text-[12px] text-ink-2">
                            {doc.doc_type || '—'}
                          </td>
                          <td className="py-3.5 px-4">
                            <StatusChip status={doc.status} />
                          </td>
                          <td className="py-3.5 pl-4 font-mono text-[12px] text-ink-3 max-sm:hidden tnum">
                            {doc.uploaded_at ? new Date(doc.uploaded_at).toLocaleString() : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
