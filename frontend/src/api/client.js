const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '');

let inMemoryToken = sessionStorage.getItem('access_token') || null;
let onUnauthorizedCallback = null;

export function setOnUnauthorized(cb) {
  onUnauthorizedCallback = cb;
}

export function getToken() {
  return inMemoryToken;
}

export function setToken(token) {
  inMemoryToken = token;
  if (token) {
    sessionStorage.setItem('access_token', token);
  } else {
    sessionStorage.removeItem('access_token');
  }
}

export function clearToken() {
  inMemoryToken = null;
  sessionStorage.removeItem('access_token');
  sessionStorage.removeItem('user_info');
}

export class ApiError extends Error {
  constructor(status, code, message, details = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export async function apiFetch(path, options = {}) {
  const url = `${API_BASE_URL}${path}`;
  const headers = { ...options.headers };

  // Set Authorization header if token exists and not public route
  if (inMemoryToken && path !== '/health' && path !== '/auth/login') {
    headers['Authorization'] = `Bearer ${inMemoryToken}`;
  }

  // Set Content-Type to application/json only if not FormData and not already set
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const response = await fetch(url, {
    ...options,
    headers,
  });

  if (response.status === 401) {
    clearToken();
    if (onUnauthorizedCallback) {
      onUnauthorizedCallback();
    }
    const errBody = await response.json().catch(() => ({}));
    throw new ApiError(
      401,
      errBody?.error?.code || 'unauthorized',
      errBody?.error?.message || 'Unauthorized: Please log in again.',
      errBody
    );
  }

  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('image/')) {
    if (!response.ok) {
      throw new ApiError(response.status, 'image_error', 'Failed to fetch image');
    }
    return response.blob();
  }

  let data = null;
  if (response.status !== 204) {
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const err = data?.error;
    const code = err?.code || `status_${response.status}`;
    const message = err?.message || response.statusText || 'Request failed';
    throw new ApiError(response.status, code, message, data || {});
  }

  return data;
}

// Auth API
export async function login(username, password) {
  const data = await apiFetch('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
  setToken(data.access_token);
  return data;
}

export async function getMe() {
  return apiFetch('/auth/me');
}

export async function createUser(payload) {
  return apiFetch('/users', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

// Hospitals API (system admin only)
export async function getHospitals({ limit = 50, offset = 0 } = {}) {
  const params = new URLSearchParams();
  if (limit) params.set('limit', limit);
  if (offset) params.set('offset', offset);
  const query = params.toString() ? `?${params.toString()}` : '';
  return apiFetch(`/hospitals${query}`);
}

export async function createHospital(payload) {
  return apiFetch('/hospitals', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

// Patients API
export async function getPatients({ limit = 50, offset = 0, q = '' } = {}) {
  const params = new URLSearchParams();
  if (limit) params.set('limit', limit);
  if (offset) params.set('offset', offset);
  if (q) params.set('q', q);
  const query = params.toString() ? `?${params.toString()}` : '';
  return apiFetch(`/patients${query}`);
}

export async function createPatient(payload) {
  return apiFetch('/patients', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getPatient(patientId) {
  return apiFetch(`/patients/${patientId}`);
}

// Documents API
export async function uploadDocument(patientId, file) {
  const formData = new FormData();
  formData.append('file', file);
  return apiFetch(`/patients/${patientId}/documents`, {
    method: 'POST',
    body: formData,
  });
}

export async function getDocument(documentId) {
  return apiFetch(`/documents/${documentId}`);
}

export async function getDocuments(patientId, { limit = 50, offset = 0 } = {}) {
  const params = new URLSearchParams();
  if (limit) params.set('limit', limit);
  if (offset) params.set('offset', offset);
  const query = params.toString() ? `?${params.toString()}` : '';
  return apiFetch(`/patients/${patientId}/documents${query}`);
}

export async function getPageImageBlob(documentId, page) {
  return apiFetch(`/documents/${documentId}/pages/${page}/image`);
}

// Timeline API
export async function getTimeline(patientId, { item_type, from, to, limit = 50, offset = 0 } = {}) {
  const params = new URLSearchParams();
  if (item_type && item_type !== 'all') params.set('item_type', item_type);
  if (from) params.set('from', from);
  if (to) params.set('to', to);
  if (limit) params.set('limit', limit);
  if (offset) params.set('offset', offset);
  const query = params.toString() ? `?${params.toString()}` : '';
  return apiFetch(`/patients/${patientId}/timeline${query}`);
}

// Lab Trends API
export async function getLabTests(patientId) {
  return apiFetch(`/patients/${patientId}/labs/tests`);
}

export async function getLabTrend(patientId, key) {
  const params = new URLSearchParams({ key });
  return apiFetch(`/patients/${patientId}/labs/trend?${params.toString()}`);
}

// Alerts API
export async function getAlerts(patientId) {
  return apiFetch(`/patients/${patientId}/alerts`);
}

// Summary API
export async function getSummary(patientId) {
  return apiFetch(`/patients/${patientId}/summary`);
}

export async function generateSummary(patientId) {
  return apiFetch(`/patients/${patientId}/summary`, {
    method: 'POST',
  });
}

// Review Queue API
export async function getReviewQueue({ threshold = 0.8, patient_id, limit = 50, offset = 0 } = {}) {
  const params = new URLSearchParams();
  if (threshold !== undefined) params.set('threshold', threshold);
  if (patient_id) params.set('patient_id', patient_id);
  if (limit) params.set('limit', limit);
  if (offset) params.set('offset', offset);
  const query = params.toString() ? `?${params.toString()}` : '';
  return apiFetch(`/review-queue${query}`);
}

export async function reviewItem(itemId, action, data = null) {
  const payload = { action };
  if (action === 'edit' && data) {
    payload.data = data;
  }
  return apiFetch(`/items/${itemId}/review`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function getItemHistory(itemId, { limit = 50, offset = 0 } = {}) {
  const params = new URLSearchParams();
  if (limit) params.set('limit', limit);
  if (offset) params.set('offset', offset);
  const query = params.toString() ? `?${params.toString()}` : '';
  return apiFetch(`/items/${itemId}/history${query}`);
}

// Audit Log API
export async function getAuditLog({ user_id, resource_type, limit = 50, offset = 0 } = {}) {
  const params = new URLSearchParams();
  if (user_id) params.set('user_id', user_id);
  if (resource_type) params.set('resource_type', resource_type);
  if (limit) params.set('limit', limit);
  if (offset) params.set('offset', offset);
  const query = params.toString() ? `?${params.toString()}` : '';
  return apiFetch(`/audit-log${query}`);
}

// Cross-Hospital Access Requests API
export async function createAccessRequest({ full_name, date_of_birth, external_id, reason, file }) {
  const formData = new FormData();
  formData.append('full_name', full_name);
  formData.append('date_of_birth', date_of_birth);
  if (external_id) {
    formData.append('external_id', external_id);
  }
  formData.append('reason', reason);
  if (file) {
    formData.append('file', file);
  }
  return apiFetch('/access-requests', {
    method: 'POST',
    body: formData,
  });
}

export async function getIncomingAccessRequests() {
  return apiFetch('/access-requests/incoming');
}

export async function getMyAccessRequests() {
  return apiFetch('/access-requests/mine');
}

export async function decideAccessRequest(requestId, action, durationHours = 24) {
  return apiFetch(`/access-requests/${requestId}/decision`, {
    method: 'POST',
    body: JSON.stringify({ action, duration_hours: Number(durationHours) }),
  });
}

export async function getAccessRequestProofBlob(requestId) {
  return apiFetch(`/access-requests/${requestId}/proof`);
}

// Surgical Plans API
export async function getPlans(patientId) {
  return apiFetch(`/patients/${patientId}/plans`);
}

export async function createPlan(patientId, { procedure_name, description, annotations, publish, file }) {
  const formData = new FormData();
  formData.append('procedure_name', procedure_name);
  formData.append('description', description);
  formData.append('annotations', JSON.stringify(annotations));
  formData.append('publish', publish ? 'true' : 'false');
  formData.append('file', file);
  return apiFetch(`/patients/${patientId}/plans`, { method: 'POST', body: formData });
}

export async function updatePlan(planId, payload) {
  return apiFetch(`/plans/${planId}`, { method: 'PUT', body: JSON.stringify(payload) });
}

export async function getPlanImageBlob(planId) {
  return apiFetch(`/plans/${planId}/image`);
}

export async function askPlan(planId, question, history = []) {
  return apiFetch(`/plans/${planId}/ask`, {
    method: 'POST',
    body: JSON.stringify({ question, history }),
  });
}

export async function askRecords(patientId, question, history = []) {
  return apiFetch(`/patients/${patientId}/ask`, {
    method: 'POST',
    body: JSON.stringify({ question, history }),
  });
}
