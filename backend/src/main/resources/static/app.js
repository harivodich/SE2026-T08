import { ApiClient, ApiError } from "./api.js";
import {
  emptyItem,
  emptyPayload,
  documentStatus,
  statusLabel,
  isActiveJob,
  RECEIPT_FIELDS,
  INVOICE_FIELDS,
  ITEM_FIELDS,
  toBusinessPayload,
} from "./domain.js";

const root = document.querySelector("#app");
const processingMode = document.querySelector('meta[name="vietdoc-mode"]')?.content;
const state = {
  user: null,
  documents: [],
  selectedId: null,
  document: null,
  editorBase: null,
  remoteDocument: null,
  revisions: [],
  runs: [],
  previewRevisionId: null,
  payload: null,
  rowIds: [],
  changedPaths: new Set(),
  changedItemFields: new Map(),
  acknowledged: new Set(),
  reviewed: false,
  reviewReason: "Đã đối chiếu với ảnh nguồn",
  exportRevisionId: "",
  imageUrl: "",
  sourceSelection: null,
  uploadFile: null,
  uploadType: "receipt",
  libraryOpen: true,
  username: "",
  password: "",
  confirmPassword: "",
  authMode: "login",
  busy: false,
  busyAction: "",
  message: null,
};

let listTimer;
let jobTimer;
let sessionGeneration = 0;
let navigationGeneration = 0;
let listGeneration = 0;
let navigationAbort;
let busyGeneration = 0;
let busyOwner = 0;
let autosaveTimer;
let autosaveFlight = null;
let editGeneration = 0;
let autosaveBlocked = false;
let pendingReviewReason = false;
let imageView = { scale: 1, left: 0, top: 0 };
const AUTOSAVE_DELAY_MS = 700;
const api = () => new ApiClient();
async function refreshCsrf() {
  const result = await api().csrf();
  document.querySelector('meta[name="_csrf"]').content = result.token;
}
const currentView = (session, navigation, id) =>
  session === sessionGeneration && navigation === navigationGeneration &&
  state.selectedId === id && !!state.user;
const remoteChanged = () => !!(state.remoteDocument && state.editorBase &&
  (state.remoteDocument.head_revision_id !== state.editorBase.id ||
   state.remoteDocument.version !== state.editorBase.version));

function isNewerRemote(document) {
  return state.editorBase && document.version > state.editorBase.version &&
    (!state.remoteDocument || document.version > state.remoteDocument.version);
}

function setEditorDocument(document) {
  cancelAutosave();
  autosaveBlocked = false;
  pendingReviewReason = false;
  state.document = document;
  state.previewRevisionId = null;
  state.sourceSelection = null;
  state.editorBase = document.head ? {
    id: document.head_revision_id, version: document.version,
    payload: copy(document.head.payload),
  } : null;
  state.remoteDocument = null;
  state.payload = document.head ? copy(document.head.payload) : null;
  state.rowIds = [...(document.head?.row_ids || [])];
  state.changedPaths.clear();
  state.changedItemFields.clear();
  state.acknowledged.clear();
  state.reviewed = false;
}

function cancelAutosave() {
  clearTimeout(autosaveTimer);
  autosaveTimer = undefined;
}

function scheduleAutosave() {
  editGeneration++;
  cancelAutosave();
  if (!state.document?.head || state.busy || remoteChanged() || autosaveBlocked) return;
  autosaveTimer = setTimeout(() => {
    autosaveTimer = undefined;
    if (!autosaveFlight) void autosaveReview();
  }, AUTOSAVE_DELAY_MS);
}

function reviewSaveReason() {
  return state.reviewReason.trim() || "Đã chỉnh sửa sau khi đối chiếu ảnh nguồn";
}

function reviewSaveBody() {
  const payload = toBusinessPayload(state.document.document_type, currentPayload());
  const reviewedPaths = [...state.changedPaths];
  for (const [rowId, fields] of state.changedItemFields) {
    const index = state.rowIds.indexOf(rowId);
    if (index >= 0) for (const field of fields) reviewedPaths.push(`/items/${index}/${field}`);
  }
  const rowIds = [...state.rowIds];
  while (rowIds.length < payload.items.length) rowIds.push(crypto.randomUUID());
  rowIds.length = payload.items.length;
  return {
    base_revision_id: state.editorBase.id,
    expected_document_version: state.editorBase.version,
    payload,
    reason: reviewSaveReason(),
    row_ids: rowIds,
    reviewed_paths: [...new Set(reviewedPaths)],
  };
}

function saveBlockedByRemote() {
  // Only an exact retry may cross the polling guard; the server still enforces CAS.
  return remoteChanged() && !api().hasPendingSave(state.document.id, reviewSaveBody());
}

async function autosaveReview() {
  if (!state.document?.head || !hasUnsavedReview() || state.busy || autosaveFlight ||
      remoteChanged() || autosaveBlocked) return;
  const session = sessionGeneration, navigation = navigationGeneration, id = state.document.id;
  const generation = editGeneration;
  const body = reviewSaveBody();
  const flight = {};
  autosaveFlight = flight;
  let reasonChanged = false;
  syncDraftControls();
  try {
    const updated = await api().save(id, body);
    if (!currentView(session, navigation, id) || autosaveFlight !== flight) return;
    const newerRemote = state.remoteDocument?.version > updated.version ? state.remoteDocument : null;
    reasonChanged = reviewSaveReason() !== body.reason;
    if (generation === editGeneration) {
      setEditorDocument(updated);
      state.message = { text: "Bản nháp đã được lưu tự động.", kind: "success" };
    } else {
      // Keep a newer local edit while advancing the compare-and-swap base.
      state.document = updated;
      state.editorBase = {
        id: updated.head_revision_id, version: updated.version,
        payload: copy(updated.head.payload),
      };
    }
    state.remoteDocument = newerRemote;
    pendingReviewReason = reasonChanged;
    render({ passive: true });
    void api().revisions(id).then((revisions) => {
      if (currentView(session, navigation, id) && state.editorBase?.version === updated.version) {
        state.revisions = revisions.items || [];
        render({ passive: true });
      }
    }).catch(() => { /* The saved revision remains valid if history refresh fails. */ });
  } catch (error) {
    if (!currentView(session, navigation, id) || autosaveFlight !== flight) return;
    if (error instanceof ApiError && error.status === 409) {
      autosaveBlocked = true;
      cancelAutosave();
      state.message = { text: "Bản nháp trên máy chưa được lưu vì chứng từ đã thay đổi ở nơi khác. Hãy đối chiếu và tải lại trước khi sửa tiếp.", kind: "error" };
      render({ passive: true });
    } else apiFailure(error, { passive: true });
  } finally {
    if (autosaveFlight === flight) {
      autosaveFlight = null;
      syncDraftControls();
      if (currentView(session, navigation, id) && (generation !== editGeneration || reasonChanged) &&
          !autosaveTimer && !autosaveBlocked && hasUnsavedReview()) scheduleAutosave();
    }
  }
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

function copy(value) { return structuredClone(value); }
function currentPayload() {
  return state.payload || emptyPayload(state.document?.document_type || state.uploadType);
}

function message(text, kind = "info") {
  state.message = { text, kind };
  render();
}

function apiFailure(error, { passive = false } = {}) {
  if (error instanceof ApiError && error.status === 401) {
    if (error.code === "INVALID_CREDENTIALS") {
      state.message = { text: error.message, kind: "error" };
      render();
      return;
    }
    clearSession();
    state.message = { text: "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", kind: "error" };
    render();
    return;
  }
  const text = error instanceof ApiError
    ? `${error.message}${error.code ? ` (${error.code})` : ""}`
    : (error?.message || "Không thể kết nối đến VietDoc.");
  state.message = { text, kind: "error" };
  render({ passive });
}

function beginBusy(action) {
  busyOwner = ++busyGeneration;
  state.busy = true;
  state.busyAction = action;
  render();
  return busyOwner;
}

function releaseBusy(owner) {
  if (busyOwner !== owner) return;
  busyOwner = 0;
  state.busy = false;
  state.busyAction = "";
  render();
}

function clearSession() {
  state.password = "";
  state.confirmPassword = "";
  state.authMode = "login";
  cancelAutosave();
  autosaveFlight = null;
  autosaveBlocked = false;
  pendingReviewReason = false;
  busyOwner = 0;
  busyGeneration++;
  sessionGeneration++;
  navigationGeneration++;
  navigationAbort?.abort();
  state.user = null;
  state.documents = [];
  state.document = null;
  state.editorBase = null;
  state.remoteDocument = null;
  state.payload = null;
  state.revisions = [];
  state.runs = [];
  state.previewRevisionId = null;
  state.changedPaths.clear();
  state.changedItemFields.clear();
  state.selectedId = null;
  state.busy = false;
  state.busyAction = "";
  stopPolling();
  releaseImage();
}

function stopPolling() {
  clearInterval(listTimer);
  clearInterval(jobTimer);
  listTimer = undefined;
  jobTimer = undefined;
}

function releaseImage() {
  imageView = { scale: 1, left: 0, top: 0 };
  if (state.imageUrl) URL.revokeObjectURL(state.imageUrl);
  state.imageUrl = "";
}

async function refreshImage(id, revisionId, session, navigation, signal) {
  const image = await api().page(id, { revisionId, signal });
  if (!currentView(session, navigation, id) || state.editorBase?.id !== revisionId) return;
  releaseImage();
  state.imageUrl = URL.createObjectURL(image);
  render({ passive: true });
}

async function start() {
  const session = sessionGeneration;
  try {
    const user = await api().me();
    if (session !== sessionGeneration) return;
    state.user = user;
    await refreshDocuments();
    if (session !== sessionGeneration) return;
    render();
    listTimer = setInterval(() => refreshDocuments().catch(error => {
      if (session === sessionGeneration) apiFailure(error, { passive: true });
    }), 5000);
  } catch (error) {
    if (session !== sessionGeneration) return;
    if (error instanceof ApiError && error.status === 401) clearSession();
    render();
  }
}

async function login(event) {
  event.preventDefault();
  if (state.busy) return;
  const session = sessionGeneration;
  const owner = beginBusy("login");
  try {
    await refreshCsrf();
    if (session !== sessionGeneration) return;
    const result = await api().login(state.username.trim(), state.password);
    if (session !== sessionGeneration) return;
    await refreshCsrf();
    if (session !== sessionGeneration) return;
    state.user = result.user;
    state.password = "";
    state.message = null;
    await refreshDocuments();
    render();
    listTimer = setInterval(() => refreshDocuments().catch(error => {
      if (session === sessionGeneration) apiFailure(error, { passive: true });
    }), 5000);
  } catch (error) { if (session === sessionGeneration) apiFailure(error); }
  finally { if (session === sessionGeneration) state.password = ""; releaseBusy(owner); }
}

function showAuthForm(mode) {
  if (state.busy) return;
  state.authMode = mode === "register" ? "register" : "login";
  state.password = state.confirmPassword = "";
  state.message = null;
  render();
}

async function register(event) {
  event.preventDefault();
  if (state.busy || state.user) return;
  const { username, password, confirmPassword } = state;
  let error;
  if (!/^[a-z0-9][a-z0-9._-]{2,49}$/.test(username))
    error = "Tên đăng nhập cần 3–50 ký tự thường, số, dấu chấm, gạch dưới hoặc gạch ngang; bắt đầu bằng chữ hoặc số.";
  else if ([...password].length < 12 || new TextEncoder().encode(password).length > 72)
    error = "Mật khẩu cần ít nhất 12 ký tự và không quá 72 byte UTF-8.";
  else if (password !== confirmPassword) error = "Hai mật khẩu không khớp. Hãy nhập lại.";
  state.password = state.confirmPassword = "";
  if (error) { state.message = { kind: "error", text: error }; return render(); }
  const session = sessionGeneration;
  const owner = beginBusy("register");
  try {
    await refreshCsrf();
    if (session !== sessionGeneration) return;
    const result = await api().register(username, password);
    if (session !== sessionGeneration) return;
    state.username = result.user.username;
    state.authMode = "login";
    state.message = { kind: "success", text: "Đăng ký thành công. Hãy đăng nhập để bắt đầu." };
  } catch (error) { if (session === sessionGeneration) apiFailure(error); }
  finally { releaseBusy(owner); }
}

async function logout() {
  const request = api().logout();
  sessionGeneration++;
  navigationGeneration++;
  navigationAbort?.abort();
  stopPolling();
  state.user = null;
  beginBusy("logout");
  try { await request; } catch { /* Session is already discarded locally. */ }
  try { await refreshCsrf(); } catch { /* Login reports a connection error if refresh fails. */ }
  clearSession();
  state.message = null;
  render();
}

async function refreshDocuments() {
  if (!state.user) return;
  const session = sessionGeneration;
  const sequence = ++listGeneration;
  const page = await api().listDocuments();
  if (session !== sessionGeneration || sequence !== listGeneration || !state.user) return;
  state.documents = page.items || [];
  if (state.selectedId) {
    const updated = state.documents.find((item) => item.id === state.selectedId);
    if (updated && isNewerRemote(updated))
      state.remoteDocument = updated;
    else if (updated && !state.editorBase && updated.head && state.document) {
      const id = state.selectedId, navigation = navigationGeneration;
      const [detail, revisions, runs] = await Promise.all([
        api().document(id), api().revisions(id), api().runs(id),
      ]);
      if (!currentView(session, navigation, id) || state.editorBase) return;
      setEditorDocument(detail);
      state.revisions = revisions.items || [];
      state.runs = runs.items || [];
    } else if (updated && state.document && updated.id === state.document.id &&
               (!state.editorBase || updated.version === state.editorBase.version))
      state.document.job = updated.job;
  }
  if (state.document && isActiveJob(state.document.job)) startJobPolling();
  else clearInterval(jobTimer);
  render({ passive: true });
}

async function openDocument(id, { force = false, transferFrom = null } = {}) {
  if (!force && state.selectedId === id && state.document) return;
  if (state.busy && state.busyAction !== "open" && transferFrom !== busyOwner) return;
  if (state.selectedId && state.selectedId !== id && hasUnsavedReview() &&
      !window.confirm("Bạn có thay đổi chưa lưu. Mở chứng từ khác sẽ bỏ các thay đổi này. Tiếp tục?")) return;
  const session = sessionGeneration;
  const navigation = ++navigationGeneration;
  cancelAutosave();
  autosaveFlight = null;
  navigationAbort?.abort();
  navigationAbort = new AbortController();
  const signal = navigationAbort.signal;
  const owner = beginBusy("open");
  try {
    state.selectedId = id;
    state.document = null;
    state.editorBase = null;
    state.remoteDocument = null;
    state.payload = null;
    state.rowIds = [];
    state.revisions = [];
    state.runs = [];
    state.previewRevisionId = null;
    releaseImage();
    const [document, revisions, runs] = await Promise.all([
      api().document(id, { signal }), api().revisions(id, { signal }),
      api().runs(id, { signal }),
    ]);
    const image = await api().page(id, { revisionId: document.head_revision_id, signal });
    if (!currentView(session, navigation, id)) return;
    setEditorDocument(document);
    state.reviewReason = "Đã đối chiếu với ảnh nguồn";
    state.exportRevisionId = "";
    state.message = null;
    state.revisions = revisions.items || [];
    state.runs = runs.items || [];
    state.imageUrl = URL.createObjectURL(image);
    state.libraryOpen = false;
    render();
    if (isActiveJob(state.document.job)) startJobPolling();
    else clearInterval(jobTimer);
  } catch (error) { if (currentView(session, navigation, id) && error.name !== "AbortError") apiFailure(error); }
  finally { releaseBusy(owner); }
}

async function previewRevision(revisionId) {
  const current = state.document;
  if (!current || state.busy || autosaveFlight || remoteChanged() || hasUnsavedReview()) return;
  const selected = revisionId === current.head_revision_id ? null :
    state.revisions.find((revision) => revision.id === revisionId);
  if (revisionId !== current.head_revision_id && !selected) return;
  const session = sessionGeneration, navigation = navigationGeneration;
  const owner = beginBusy("preview");
  try {
    const image = await api().page(current.id, { revisionId });
    if (!currentView(session, navigation, current.id) ||
        state.editorBase?.id !== current.head_revision_id) return;
    releaseImage();
    state.imageUrl = URL.createObjectURL(image);
    state.previewRevisionId = selected?.id || null;
  } catch (error) {
    if (currentView(session, navigation, current.id)) apiFailure(error);
  } finally { releaseBusy(owner); }
}

function startJobPolling() {
  clearInterval(jobTimer);
  if (!state.document?.job?.id) return;
  jobTimer = setInterval(pollJob, 1800);
}

async function pollJob() {
  const job = state.document?.job;
  const id = state.selectedId;
  const session = sessionGeneration, navigation = navigationGeneration;
  if (!job?.id || !isActiveJob(job)) {
    clearInterval(jobTimer);
    return;
  }
  try {
    const updatedJob = await api().request(`/jobs/${encodeURIComponent(job.id)}`);
    if (!currentView(session, navigation, id) || state.document?.job?.id !== job.id) return;
    state.document.job = updatedJob;
    if (!isActiveJob(state.document.job)) {
      const [revisions, runs] = await Promise.all([
        api().revisions(id), api().runs(id),
      ]);
      const changed = await api().document(id);
      if (!currentView(session, navigation, id) || state.document?.job?.id !== job.id) return;
      if (!state.editorBase && changed.head) {
        setEditorDocument(changed);
        await refreshImage(id, changed.head_revision_id, session, navigation);
      }
      else if (isNewerRemote(changed))
        state.remoteDocument = changed;
      else state.document.job = changed.job;
      state.revisions = revisions.items || [];
      state.runs = runs.items || [];
      clearInterval(jobTimer);
      await refreshDocuments();
      return;
    }
    render({ passive: true });
  } catch (error) { if (currentView(session, navigation, id)) apiFailure(error, { passive: true }); }
}

async function uploadAndProcess(event) {
  event.preventDefault();
  if (state.busy) return;
  const session = sessionGeneration;
  const file = state.uploadFile;
  if (!file) return message("Chọn ảnh hoặc PDF trước khi tải lên.", "error");
  const extension = file.name.split(".").pop().toLowerCase();
  if (!(["image/jpeg", "image/png", "application/pdf"].includes(file.type) ||
        ["jpg", "jpeg", "png", "pdf"].includes(extension)))
    return message("Chỉ hỗ trợ JPG, PNG hoặc PDF.", "error");
  const owner = beginBusy("upload");
  try {
    const document = await api().upload(file, state.uploadType);
    if (session !== sessionGeneration) return;
    state.documents = [document, ...state.documents.filter((item) => item.id !== document.id)];
    state.uploadFile = null;
    render();
    const job = await api().createJob(document.id);
    if (session !== sessionGeneration) return;
    state.documents = [{ ...document, job }, ...state.documents.filter(item => item.id !== document.id)];
    state.message = { text: "File đã lưu an toàn. Job đã vào hàng đợi; bạn có thể theo dõi trạng thái ở đây.", kind: "success" };
    await openDocument(document.id, { transferFrom: owner });
  } catch (error) { if (session === sessionGeneration) apiFailure(error); }
  finally { releaseBusy(owner); }
}

async function rerun() {
  if (!state.document || state.busy || autosaveFlight || remoteChanged()) return;
  if (hasUnsavedReview())
    return message("Hãy lưu hoặc tải lại thay đổi chưa lưu trước khi chạy xử lý lại.", "error");
  const session = sessionGeneration, navigation = navigationGeneration, id = state.document.id;
  const owner = beginBusy("rerun");
  try {
    const job = await api().createJob(id);
    if (!currentView(session, navigation, id)) return;
    state.document.job = job;
    state.message = { text: "Job mới đã được xếp hàng. Kết quả sẽ xuất hiện thành candidate riêng, không ghi đè revision hiện tại.", kind: "success" };
    await refreshDocuments();
  } catch (error) { if (currentView(session, navigation, id)) apiFailure(error); }
  finally { releaseBusy(owner); }
}

async function saveReview() {
  const document = state.document;
  if (!document?.head || state.busy || autosaveFlight || saveBlockedByRemote() || autosaveBlocked ||
      !hasUnsavedReview()) return;
  const session = sessionGeneration, navigation = navigationGeneration;
  const id = document.id;
  cancelAutosave();
  const body = reviewSaveBody();
  const owner = beginBusy("save");
  try {
    const updated = await api().save(document.id, body);
    if (!currentView(session, navigation, id)) return;
    const newerRemote = state.remoteDocument?.version > updated.version ? state.remoteDocument : null;
    setEditorDocument(updated);
    state.remoteDocument = newerRemote;
    state.message = { text: "Đã lưu thành revision mới. Prediction và các revision trước vẫn được giữ nguyên.", kind: "success" };
    const revisions = await api().revisions(document.id);
    if (!currentView(session, navigation, id)) return;
    state.revisions = revisions.items || [];
    await refreshDocuments();
  } catch (error) { if (currentView(session, navigation, id)) apiFailure(error); }
  finally { releaseBusy(owner); }
}

async function adoptCandidate(runId) {
  const document = state.document;
  if (!document?.head) return;
  if (state.busy || autosaveFlight || remoteChanged() || hasUnsavedReview())
    return message("Hãy lưu hoặc tải lại thay đổi chưa lưu trước khi áp dụng candidate.", "error");
  const session = sessionGeneration, navigation = navigationGeneration, id = document.id;
  const owner = beginBusy("adopt");
  try {
    const updated = await api().adoptRun(document.id, {
      run_id: runId,
      base_revision_id: state.editorBase.id,
      expected_document_version: state.editorBase.version,
      reason: "Áp dụng candidate từ lần chạy AI mới",
    });
    if (!currentView(session, navigation, id)) return;
    setEditorDocument(updated);
    state.message = { text: "Candidate được lưu thành revision mới; prediction và bản sửa cũ vẫn còn trong lịch sử.", kind: "success" };
    await refreshImage(id, updated.head_revision_id, session, navigation);
    const revisions = await api().revisions(document.id);
    if (!currentView(session, navigation, id)) return;
    state.revisions = revisions.items || [];
    await refreshDocuments();
  } catch (error) { if (currentView(session, navigation, id)) apiFailure(error); }
  finally { releaseBusy(owner); }
}

async function approve() {
  const document = state.document;
  if (!document?.head || state.busy || autosaveFlight || remoteChanged() || hasUnsavedReview()) return;
  const session = sessionGeneration, navigation = navigationGeneration, id = document.id;
  const owner = beginBusy("approve");
  try {
    const updated = await api().approve(document.id, {
      revision_id: document.head.id,
      expected_document_version: state.editorBase.version,
      confirmed_review: true,
      acknowledged_issue_ids: [...state.acknowledged],
      reason: state.reviewReason.trim() || "Đã đối chiếu với ảnh nguồn",
    });
    if (!currentView(session, navigation, id)) return;
    setEditorDocument(updated);
    state.reviewed = false;
    state.message = { text: "Đã duyệt đúng revision đang mở. Có thể xuất JSON từ revision này.", kind: "success" };
    const revisions = await api().revisions(document.id);
    if (!currentView(session, navigation, id)) return;
    state.revisions = revisions.items || [];
    await refreshDocuments();
  } catch (error) { if (currentView(session, navigation, id)) apiFailure(error); }
  finally { releaseBusy(owner); }
}

async function exportRevision() {
  const document = state.document;
  if (!document || !state.exportRevisionId || state.busy) return;
  const session = sessionGeneration, navigation = navigationGeneration, id = document.id;
  const selected = state.revisions.find((revision) => revision.id === state.exportRevisionId);
  if (!selected?.approved_at) return message("Chỉ revision đã duyệt mới được xuất.", "error");
  const owner = beginBusy("export");
  try {
    const artifact = await api().createExport(document.id, selected.id);
    const blob = await api().downloadExport(artifact.id);
    if (!currentView(session, navigation, id)) return;
    const url = URL.createObjectURL(blob);
    const anchor = documentElement("a", { href: url, download: `vietdoc-${selected.id}.json` });
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 0);
    state.message = { text: `Đã xuất JSON của revision ${selected.id}.`, kind: "success" };
  } catch (error) { if (currentView(session, navigation, id)) apiFailure(error); }
  finally { releaseBusy(owner); }
}

function documentElement(tag, attributes) {
  const element = document.createElement(tag);
  Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
  return element;
}

function isDirty() {
  if (!state.editorBase || !state.payload) return false;
  return stableStringify(toBusinessPayload(state.document.document_type, state.payload)) !==
    stableStringify(state.editorBase.payload);
}

function hasUnsavedReview() {
  return pendingReviewReason || isDirty() || state.changedPaths.size > 0 || state.changedItemFields.size > 0;
}

function stableStringify(value) {
  if (Array.isArray(value)) return `[${value.map(stableStringify).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${stableStringify(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

function updateBoundValue(target) {
  const value = target.value === "" ? null : target.value;
  if (target.dataset.scalar) {
    if (state.payload[target.dataset.scalar] === value) return;
    state.payload[target.dataset.scalar] = value;
    state.changedPaths.add(`/${target.dataset.scalar}`);
  } else if (target.dataset.itemField) {
    const index = Number(target.dataset.index);
    if (state.payload.items[index][target.dataset.itemField] === value) return;
    state.payload.items[index][target.dataset.itemField] = value;
    const rowId = state.rowIds[index];
    if (!state.changedItemFields.has(rowId)) state.changedItemFields.set(rowId, new Set());
    state.changedItemFields.get(rowId).add(target.dataset.itemField);
  }
  const stateLabel = root.querySelector("[data-save-state]");
  if (stateLabel) stateLabel.textContent = isDirty() ? "Có thay đổi chưa lưu" : "Đã khớp bản đang mở";
  syncDraftControls();
  scheduleAutosave();
}

function syncDraftControls() {
  const pending = hasUnsavedReview();
  const remote = remoteChanged();
  const status = root.querySelector("[data-save-state]");
  if (status) status.textContent = autosaveBlocked ? "Chưa lưu: có xung đột" :
    autosaveFlight ? "Đang lưu bản nháp…" : pending ? "Có thay đổi chưa lưu" : "Đã lưu";
  const saveButton = root.querySelector('[data-action="save"]');
  if (saveButton) saveButton.disabled = !pending || saveBlockedByRemote() || state.busy || !!autosaveFlight || autosaveBlocked;
  const approveButton = root.querySelector('[data-action="approve"]');
  if (approveButton && (pending || remote || state.busy || autosaveFlight)) approveButton.disabled = true;
  const rerunButton = root.querySelector('[data-action="rerun"]');
  if (rerunButton) rerunButton.disabled = pending || remote ||
    isActiveJob(state.document?.job) || state.busy || !!autosaveFlight;
  for (const button of root.querySelectorAll("[data-adopt-run]"))
    if (pending || remote || state.busy || autosaveFlight) button.disabled = true;
}

function render({ passive = false } = {}) {
  if (passive && root.contains(document.activeElement) &&
      document.activeElement?.matches?.("input, textarea, select")) {
    const notice = root.querySelector("[data-remote-notice]");
    if (notice) notice.hidden = !remoteChanged();
    syncMessage();
    syncDraftControls();
    syncSourceSelection();
    return;
  }
  const scrollTop = passive ? root.querySelector(".review-scroll")?.scrollTop : undefined;
  const imageStage = root.querySelector(".image-stage");
  if (imageStage) { imageView.left = imageStage.scrollLeft; imageView.top = imageStage.scrollTop; }
  if (!state.user) {
    root.innerHTML = renderLogin();
    return;
  }
  root.innerHTML = renderShell();
  if (scrollTop !== undefined) {
    const scroll = root.querySelector(".review-scroll");
    if (scroll) scroll.scrollTop = scrollTop;
  }
  syncMessage();
  syncSourceSelection();
  syncOverlayFrame();
}

function syncMessage() {
  const notice = root.querySelector("[data-message]");
  if (!notice) return;
  notice.hidden = !state.message;
  if (!state.message) return;
  notice.textContent = state.message.text;
  notice.className = `notice ${state.message.kind === "error" ? "error" : state.message.kind === "success" ? "success" : ""}`;
}

function renderLogin() {
  const signup = state.authMode === "register";
  const disabled = state.busy ? "disabled" : "";
  return `<main class="login-page">
    <section class="login-card">
      <div class="brand"><span class="brand-mark" aria-hidden="true">V</span><span class="brand-text">VietDoc<span class="brand-sub">Đối chiếu chứng từ</span></span></div>
      <h1>${signup ? "Đăng ký tài khoản" : "Đăng nhập"}</h1>
      <p class="subtitle">${signup ? "Tạo tài khoản để lưu và đối chiếu chứng từ của bạn." : "Đăng nhập để tiếp tục đối chiếu chứng từ."}</p>
      ${renderModeBadge()}
      <form class="login-form" ${signup ? "data-register" : "data-login"}>
        <div class="field"><label for="username">Tên đăng nhập</label><input id="username" name="username" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false" ${disabled} ${signup ? 'minlength="3" maxlength="50" aria-describedby="username-help"' : ""} required value="${escapeHtml(state.username)}" />${signup ? '<small id="username-help">3–50 ký tự thường, số, dấu chấm, gạch dưới hoặc gạch ngang; bắt đầu bằng chữ hoặc số.</small>' : ""}</div>
        <div class="field"><label for="password">Mật khẩu</label><input id="password" name="password" type="password" autocomplete="${signup ? "new-password" : "current-password"}" ${disabled} ${signup ? 'minlength="12" aria-describedby="password-help"' : ""} required value="${escapeHtml(state.password)}" />${signup ? '<small id="password-help">Ít nhất 12 ký tự, tối đa 72 byte UTF-8. Có thể dán mật khẩu từ trình quản lý mật khẩu.</small>' : ""}</div>
        ${signup ? `<div class="field"><label for="confirm-password">Nhập lại mật khẩu</label><input id="confirm-password" name="confirm-password" type="password" autocomplete="new-password" ${disabled} required value="${escapeHtml(state.confirmPassword)}" /></div>` : ""}
        <button class="btn btn-primary full" type="submit" ${disabled}>${state.busy ? '<span class="spinner" aria-hidden="true"></span> Đang xử lý' : signup ? "Tạo tài khoản" : "Đăng nhập"}</button>
      </form>
      <button class="btn btn-quiet full" type="button" data-auth-mode="${signup ? "login" : "register"}" ${disabled}>${signup ? "Đã có tài khoản? Đăng nhập" : "Chưa có tài khoản? Đăng ký"}</button>
      ${state.message ? `<div class="notice ${state.message.kind === "success" ? "success" : "error"}" role="alert" data-message>${escapeHtml(state.message.text)}</div>` : ""}
    </section>
  </main>`;
}

function renderShell() {
  const docs = state.documents.map((item) => renderDocumentRow(item)).join("");
  const selected = state.document;
  return `<div class="shell">
    <header class="topbar">
      <div class="brand"><span class="brand-mark" aria-hidden="true">V</span><span class="brand-text">VietDoc</span></div>
      <div class="header-document"><h1>${selected ? escapeHtml(selected.filename) : "Chứng từ của bạn"}</h1><div class="header-context">${selected ? `<span>${selected.document_type === "receipt" ? "Hóa đơn bán lẻ" : "Hóa đơn"}</span>` : ""}${renderModeBadge()}</div></div>
      <div class="userbar">${selected ? `<button type="button" class="btn btn-quiet btn-small" data-action="reload">Tải lại</button>` : ""}<span class="avatar" aria-hidden="true">${escapeHtml((state.user.username || "U").slice(0, 1).toUpperCase())}</span><span class="userbar-name">${escapeHtml(state.user.username)}</span><button type="button" class="btn btn-quiet btn-small" data-action="logout">Đăng xuất</button></div>
    </header>
    <main class="page">
      <div class="notice" data-message role="alert" ${state.message ? "" : "hidden"}></div>
      <div class="layout">
        <details class="document-library" data-library ${state.libraryOpen ? "open" : ""}>
          <summary>Chọn hoặc tải chứng từ <span class="meta-count">${state.documents.length} gần đây</span></summary>
          <div class="library-content">
          ${renderUpload()}
          <section class="panel"><div class="panel-head"><h2>Danh sách chứng từ</h2><span class="meta-count">${state.documents.length} gần đây</span></div>
            <div class="panel-body"><div class="document-list">${docs || '<div class="empty-state empty-state-compact">Chưa có chứng từ. Tải ảnh hoặc PDF lên để bắt đầu.</div>'}</div></div>
          </section>
          </div>
        </details>
        <section class="panel workspace" aria-label="Khu vực đối chiếu chứng từ">${selected ? renderWorkspace(selected) : renderWelcome()}</section>
      </div>
    </main>
  </div>`;
}

function renderModeBadge() {
  const label = processingMode === "demo" ? "Demo · kết quả giả lập" :
    processingMode === "manual" ? "Manual · không chạy AI" :
    processingMode === "http" ? "Dịch vụ AI · xử lý trực tuyến" : "Chế độ xử lý chưa xác định";
  return `<span class="pill mode-pill" data-processing-mode>${label}</span>`;
}

function renderUpload() {
  const fileText = state.uploadFile ? escapeHtml(state.uploadFile.name) : "";
  return `<section class="panel"><div class="panel-head"><h2>Tải chứng từ lên</h2></div>
    <div class="panel-body"><form data-upload>
      <div class="dropzone" data-dropzone>
        <div class="upload-icon" aria-hidden="true"><svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13V4"/><path d="M6.5 7.5 10 4l3.5 3.5"/><path d="M4 14.5v1a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-1"/></svg></div>
        <strong>Kéo thả ảnh hoặc PDF vào đây</strong>
        <p>Hỗ trợ JPG, PNG hoặc PDF · tối đa 20 MB</p>
        <label class="browse" for="upload-file"><span>Chọn tệp</span><input id="upload-file" class="file-input" type="file" accept="image/jpeg,image/png,application/pdf,.jpg,.jpeg,.png,.pdf" /></label>
        ${fileText ? `<div class="file-name" title="${fileText}">${fileText}</div>` : ""}
      </div>
      <div class="upload-form-grid">
        <div class="field"><label for="upload-type">Loại chứng từ</label><select id="upload-type" name="document_type"><option value="receipt" ${state.uploadType === "receipt" ? "selected" : ""}>Hóa đơn bán lẻ (Receipt)</option><option value="invoice" ${state.uploadType === "invoice" ? "selected" : ""}>Hóa đơn (Invoice)</option></select></div>
        <button class="btn btn-primary full" type="submit" ${state.busy ? "disabled" : ""}>${state.busyAction === "upload" ? '<span class="spinner" aria-hidden="true"></span> Đang tải lên' : "Tải & xử lý"}</button>
      </div>
      <p class="upload-note">Tệp gốc được lưu riêng tư trên hệ thống. Dữ liệu và trạng thái xử lý được quản lý tự động.</p>
    </form></div></section>`;
}

function renderDocumentRow(document) {
  const status = documentStatus(document);
  const selected = document.id === state.selectedId;
  return `<button type="button" class="document-row${selected ? " active" : ""}" data-open="${escapeHtml(document.id)}"${selected ? ' aria-current="true"' : ""}>
    <span class="document-row-top"><span class="document-name">${escapeHtml(document.filename)}</span><span class="pill pill-${status.toLowerCase()}">${escapeHtml(statusLabel(status))}</span></span>
    <span class="document-meta">${document.document_type === "receipt" ? "Hóa đơn bán lẻ" : "Hóa đơn"} · ${escapeHtml(formatDate(document.created_at))}${document.job?.state === "FAILED" ? ` · ${escapeHtml(document.job.error_code || "Lỗi")}` : ""}</span>
  </button>`;
}

function renderWelcome() {
  return `<div class="review-side"><div class="review-toolbar"><h2>Đối chiếu dữ liệu</h2></div><div class="empty-state">Chọn một chứng từ để xem thông tin, kiểm tra dòng hàng và duyệt dữ liệu tại đây.</div></div>
    <div class="viewer-side"><div class="viewer-toolbar"><strong>Chứng từ gốc</strong></div><div class="image-stage image-stage-empty"><div class="empty-viewer"><div class="upload-icon" aria-hidden="true"><svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="2.5" width="12" height="15" rx="1.5"/><path d="M7 7h6M7 10.5h6M7 14h4"/></svg></div>Ảnh chứng từ sẽ xuất hiện tại đây.<br />Mở danh sách phía trên để chọn hoặc tải tệp mới.</div></div></div>`;
}

function renderWorkspace(document) {
  const status = documentStatus(document);
  const revision = state.previewRevisionId ?
    state.revisions.find((item) => item.id === state.previewRevisionId) : document.head;
  return `<div class="review-side" id="review-panel" tabindex="-1">${renderReview(document, status)}</div>
    <div class="viewer-side" id="source-panel" tabindex="-1"><div class="viewer-toolbar"><strong>Chứng từ gốc${state.previewRevisionId ? " · Revision lịch sử" : ""}<span class="source-status" data-source-status role="status" aria-live="polite"></span></strong><div class="viewer-tools"><a class="btn btn-quiet btn-small mobile-view-switch" href="#review-panel">Về dữ liệu</a><span class="meta-badge">Trang 1 / 1</span><span class="meta-badge" data-image-zoom aria-label="Mức phóng ảnh">${Math.round(imageView.scale * 100)}%</span><button type="button" class="btn btn-quiet btn-small" data-action="image-fit" ${imageView.scale === 1 ? "disabled" : ""}>Vừa khung</button>${state.imageUrl ? `<a class="btn btn-secondary btn-small" href="${escapeHtml(state.imageUrl)}" target="_blank" rel="noopener">Mở ảnh gốc<span class="sr-only"> trong tab mới</span></a>` : ""}</div></div>
      <div class="image-stage" tabindex="0" role="region" aria-label="Ảnh chứng từ. Ctrl và lăn chuột để phóng ảnh; phím cộng, trừ để đổi mức phóng, phím 0 để vừa khung." title="Ctrl + lăn chuột để phóng ảnh; phím 0 để vừa khung">${state.imageUrl ? `<div class="image-frame"><img class="document-image" src="${escapeHtml(state.imageUrl)}" alt="Ảnh chứng từ ${escapeHtml(document.filename)}" /><div data-source-overlay data-revision="${escapeHtml(revision?.id || "")}">${renderSourceOverlay(revision?.field_metadata || [])}</div></div>` : '<div class="loading" role="status" aria-live="polite">Đang tải ảnh…</div>'}</div>
    </div>`;
}

function renderSourceOverlay(metadata) {
  const polygons = [];
  for (const field of metadata) for (const region of field.source_regions || []) {
    const quad = region.quad;
    if (region.page !== 0 || !Array.isArray(quad) || quad.length !== 4 ||
        !quad.every(point => Array.isArray(point) && point.length === 2 &&
          point.every(value => Number.isFinite(value) && value >= 0 && value <= 1)) ||
        !quad.every((a, i) => {
          const b = quad[(i + 1) % 4], c = quad[(i + 2) % 4];
          return (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) > 0;
        })) continue;
    const points = quad.map(point => `${Math.round(point[0] * 1000)},${Math.round(point[1] * 1000)}`).join(" ");
    polygons.push(`<polygon data-source-path="${escapeHtml(field.path)}" visibility="hidden" points="${points}"><title>${escapeHtml(field.path)}</title></polygon>`);
  }
  return polygons.length ? `<svg class="source-overlay" viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-label="Vùng bằng chứng trên ảnh canonical">${polygons.join("")}</svg>` : "";
}

function sourceForField(target) {
  const head = state.document?.head;
  if (!head || !state.payload || state.previewRevisionId || !target?.dataset) return null;
  const fields = state.document.document_type === "receipt" ? RECEIPT_FIELDS : INVOICE_FIELDS;
  const scalar = fields.find(([key]) => key === target.dataset.scalar);
  if (scalar) return { path: `/${scalar[0]}`, label: scalar[1],
    changed: String(state.payload[scalar[0]] ?? "") !== String(head.payload[scalar[0]] ?? "") };
  const field = ITEM_FIELDS.find(([key]) => key === target.dataset.itemField);
  if (!field || !/^(0|[1-9]\d*)$/.test(target.dataset.index ?? "")) return null;
  const index = Number(target.dataset.index), row = state.rowIds[index];
  if (!state.payload.items[index]) return null;
  const original = head.row_ids || [];
  const unique = row && state.rowIds.filter(id => id === row).length === 1 &&
    original.filter(id => id === row).length === 1;
  const sourceIndex = unique ? original.indexOf(row) : -1;
  return { path: sourceIndex < 0 ? null : `/items/${sourceIndex}/${field[0]}`,
    label: `Dòng ${index + 1} · ${field[1]}`, changed: sourceIndex < 0 ||
      String(state.payload.items[index][field[0]] ?? "") !== String(head.payload.items[sourceIndex]?.[field[0]] ?? "") };
}

function selectSource(target) {
  const selection = sourceForField(target);
  if (!selection) return;
  state.sourceSelection = { ...selection, revisionId: state.document.head.id };
  syncSourceSelection();
}

function syncSourceSelection() {
  const revision = state.previewRevisionId ?
    state.revisions.find(item => item.id === state.previewRevisionId) : state.document?.head;
  if (state.sourceSelection?.revisionId !== revision?.id) {
    const focused = root.contains(document.activeElement) && sourceForField(document.activeElement);
    state.sourceSelection = focused ? { ...focused, revisionId: revision.id } : null;
  }
  const overlay = root.querySelector("[data-source-overlay]");
  if (overlay && overlay.dataset.revision !== (revision?.id || "")) {
    overlay.innerHTML = renderSourceOverlay(revision?.field_metadata || []);
    overlay.dataset.revision = revision?.id || "";
  }
  const selection = state.sourceSelection;
  let count = 0;
  for (const polygon of root.querySelectorAll("[data-source-path]")) {
    const selected = !!selection?.path && polygon.dataset.sourcePath === selection.path;
    polygon.setAttribute("visibility", selected || state.previewRevisionId ? "visible" : "hidden");
    if (selected) count++;
  }
  const status = root.querySelector("[data-source-status]");
  if (status) status.textContent = selection ? `${selection.label} · ${count
    ? selection.changed ? "Vùng nguồn của kết quả đã lưu; ô này đang được chỉnh sửa." : `${count} vùng nguồn cần đối chiếu.`
    : "Chưa có vùng nguồn đã xác minh."}` : state.previewRevisionId
    ? "Vùng nguồn của bản lưu lịch sử." : "Chọn một ô dữ liệu để xem vùng nguồn.";
}

function focusWarningSource(path) {
  if (state.busy) return;
  const fields = state.document?.document_type === "receipt" ? RECEIPT_FIELDS : INVOICE_FIELDS;
  const scalar = fields.find(([key]) => path === `/${key}`);
  let input = scalar ? root.querySelector(`[data-scalar="${scalar[0]}"]`) : null;
  const item = /^\/items\/(0|[1-9]\d*)\/([a-z_]+)$/.exec(path);
  if (item && ITEM_FIELDS.some(([key]) => key === item[2])) {
    const id = state.document?.head?.row_ids?.[Number(item[1])];
    const index = id && state.rowIds.filter(row => row === id).length === 1 ? state.rowIds.indexOf(id) : -1;
    if (index >= 0) input = root.querySelector(`[data-index="${index}"][data-item-field="${item[2]}"]`);
  }
  if (input) {
    input.focus({ preventScroll: true });
    selectSource(input);
    input.scrollIntoView({ block: "nearest", inline: "nearest" });
  } else {
    state.sourceSelection = { path: null, label: "Trường không còn trong bản đang sửa", revisionId: state.document?.head?.id };
    syncSourceSelection();
  }
}

root.addEventListener("focusin", event => {
  if (event.target.matches?.("[data-scalar], [data-item-field]")) selectSource(event.target);
});

function syncOverlayFrame() {
  const frame = root.querySelector(".image-frame");
  const image = frame?.querySelector(".document-image");
  if (!image?.complete || !image.clientWidth || !image.clientHeight) return;
  frame.classList.remove("is-zoomed");
  frame.style.width = "";
  frame.style.height = "";
  const fitted = image.getBoundingClientRect();
  frame.classList.toggle("is-zoomed", imageView.scale > 1);
  frame.style.width = `${fitted.width * imageView.scale}px`;
  frame.style.height = `${fitted.height * imageView.scale}px`;
  const stage = root.querySelector(".image-stage");
  if (stage) {
    stage.scrollLeft = imageView.left;
    stage.scrollTop = imageView.top;
  }
  const label = root.querySelector("[data-image-zoom]");
  if (label) label.textContent = `${Math.round(imageView.scale * 100)}%`;
  const fit = root.querySelector('[data-action="image-fit"]');
  if (fit) fit.disabled = imageView.scale === 1;
}

function setImageZoom(scale, point) {
  const stage = root.querySelector(".image-stage");
  const image = root.querySelector(".image-frame")?.querySelector(".document-image");
  if (!stage || !image?.complete || !image.clientWidth || !Number.isFinite(scale)) return;
  const before = image.getBoundingClientRect();
  const viewport = stage.getBoundingClientRect();
  const anchor = point || { clientX: viewport.left + viewport.width / 2, clientY: viewport.top + viewport.height / 2 };
  const x = (anchor.clientX - before.left) / before.width;
  const y = (anchor.clientY - before.top) / before.height;
  imageView.scale = Math.max(1, Math.min(6, scale));
  imageView.left = stage.scrollLeft;
  imageView.top = stage.scrollTop;
  syncOverlayFrame();
  const after = image.getBoundingClientRect();
  stage.scrollLeft += after.left + x * after.width - anchor.clientX;
  stage.scrollTop += after.top + y * after.height - anchor.clientY;
  if (imageView.scale === 1) stage.scrollLeft = stage.scrollTop = 0;
  imageView.left = stage.scrollLeft;
  imageView.top = stage.scrollTop;
}

function handleImageWheel(event) {
  const stage = event.target.closest?.(".image-stage");
  if (!event.ctrlKey || !event.cancelable || !stage?.querySelector(".document-image") || !Number.isFinite(event.deltaY)) return;
  event.preventDefault();
  const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? stage.clientHeight : 1;
  const delta = Math.max(-240, Math.min(240, event.deltaY * unit));
  setImageZoom(imageView.scale * Math.exp(-delta / 400), event);
}

root.addEventListener("wheel", handleImageWheel, { passive: false });
root.addEventListener("keydown", event => {
  if (!event.target.closest?.(".image-stage")) return;
  if (["+", "=", "-", "0"].includes(event.key)) {
    event.preventDefault();
    setImageZoom(event.key === "0" ? 1 : imageView.scale * (event.key === "-" ? 1 / 1.2 : 1.2));
  }
});
root.addEventListener("scroll", event => {
  if (event.target === root.querySelector(".image-stage")) {
    imageView.left = event.target.scrollLeft;
    imageView.top = event.target.scrollTop;
  }
}, true);

root.addEventListener("load", (event) => {
  if (event.target.matches?.(".document-image")) syncOverlayFrame();
}, true);
window.addEventListener?.("resize", syncOverlayFrame);

function renderReview(document, status) {
  const preview = state.previewRevisionId &&
    state.revisions.find((revision) => revision.id === state.previewRevisionId);
  if (preview) return renderRevisionPreview(document, preview);
  const head = document.head;
  const payload = currentPayload();
  const fields = document.document_type === "receipt" ? RECEIPT_FIELDS : INVOICE_FIELDS;
  const active = isActiveJob(document.job);
  const warnings = (head?.issues || []).filter((issue) => issue.severity === "warning");
  const blockers = (head?.issues || []).filter((issue) => issue.severity === "blocking");
  const allWarningsChecked = warnings.every((issue) => state.acknowledged.has(issue.id));
  const approvedRevisions = state.revisions.filter((revision) => revision.approved_at);
  const candidates = state.runs.filter((run) => run.id !== head?.run_id);
  const selectedExportId = approvedRevisions.some((revision) => revision.id === state.exportRevisionId)
    ? state.exportRevisionId
    : approvedRevisions[0]?.id || "";
  state.exportRevisionId = selectedExportId;

  return `<div class="review-toolbar"><h2>Đối chiếu dữ liệu</h2><span class="pill pill-${status.toLowerCase()}">${escapeHtml(statusLabel(status))}</span><a class="btn btn-secondary btn-small mobile-view-switch" href="#source-panel">Xem ảnh chứng từ</a></div>
    ${active ? renderJobProgress(document.job) : ""}
    ${document.job?.state === "FAILED" ? `<div class="notice error" role="alert"><strong>${escapeHtml(document.job.error_code || "JOB_FAILED")}</strong><br />${escapeHtml(document.job.error_message || "Không xử lý được tệp này. Bạn có thể chạy xử lý lại.")}</div>` : ""}
    <div class="review-scroll">
      <div class="revision-info"><span>${head ? `Bản lưu ${escapeHtml(head.id.slice(0, 8))}` : "Chưa có kết quả đối chiếu"}</span>${head ? `<span class="save-state" data-save-state aria-live="polite">${autosaveBlocked ? "Chưa lưu: có xung đột" : autosaveFlight ? "Đang lưu bản nháp…" : hasUnsavedReview() ? "Có thay đổi chưa lưu" : "Đã lưu"}</span>` : ""}</div>
      <div class="notice error" role="alert" data-remote-notice ${remoteChanged() ? "" : "hidden"}>Chứng từ đã thay đổi ở phiên khác. Tải lại để đối chiếu bản mới trước khi lưu hoặc duyệt.</div>
      ${head ? `<div class="field-grid">${fields.map(([key, label, kind]) => renderField(key, label, kind, payload[key])).join("")}</div>
        ${renderItems(payload.items || [])}
        ${renderIssues(head.issues || [])}
        ${renderReviewConfirmation(warnings, blockers, allWarningsChecked)}
        ${renderReviewActions(document, blockers, allWarningsChecked)}
      ` : `<div class="empty-state">${active ? "Đang chờ hệ thống xử lý. Kết quả sẽ tự xuất hiện tại đây." : "Chưa có kết quả trích xuất. Bạn có thể chạy xử lý ngay."}${!active ? `<div class="action-row action-row-center"><button type="button" class="btn btn-primary" data-action="rerun" ${state.busy ? "disabled" : ""}>${state.busyAction === "rerun" ? '<span class="spinner" aria-hidden="true"></span> Đang xếp hàng' : "Chạy xử lý"}</button></div>` : ""}</div>`}
      ${candidates.length ? renderCandidates(candidates) : ""}
      ${renderRevisionHistory(document)}
      ${renderExport(document, approvedRevisions, selectedExportId)}
    </div>`;
}

function renderRevisionHistory(document) {
  const older = state.revisions.filter((revision) => revision.id !== document.head_revision_id);
  if (!older.length) return "";
  return `<div class="section-heading"><h3>Lịch sử bản lưu</h3></div>${older.map((revision) =>
    `<div class="revision-info"><span>${escapeHtml(revision.id.slice(0, 8))} · ${escapeHtml(revision.origin)} · ${escapeHtml(formatDate(revision.created_at))}</span><button type="button" class="btn btn-secondary btn-small" data-preview-revision="${escapeHtml(revision.id)}" ${state.busy || autosaveFlight || remoteChanged() || hasUnsavedReview() ? "disabled" : ""}>Xem ảnh và dữ liệu</button></div>`).join("")}`;
}

function renderRevisionPreview(document, revision) {
  const fields = document.document_type === "receipt" ? RECEIPT_FIELDS : INVOICE_FIELDS;
  const payload = revision.payload || {};
  return `<div class="review-toolbar"><div class="review-toolbar-title"><h2>${escapeHtml(revision.id.slice(0, 8))}</h2><span class="doc-type-tag">Revision lịch sử</span></div><button type="button" class="btn btn-secondary btn-small" data-preview-revision="${escapeHtml(document.head_revision_id)}" ${state.busy ? "disabled" : ""}>Về bản hiện tại</button></div>
    <div class="review-scroll"><div class="revision-info">Lần chạy ${escapeHtml(revision.run_id.slice(0, 8))} · ${escapeHtml(revision.state)} · ${escapeHtml(formatDate(revision.created_at))}</div>
      <div class="field-grid">${fields.map(([key, label]) => `<div class="field"><span class="field-label">${escapeHtml(label)}</span><div class="preview-value">${escapeHtml(payload[key] ?? "")}</div></div>`).join("")}</div>
      <div class="section-heading"><h3>Dòng hàng (${(payload.items || []).length})</h3></div>
      ${(payload.items || []).map((item, index) => `<div class="revision-info"><span>Dòng ${index + 1}</span><span>${escapeHtml(Object.values(item).filter(value => value != null).join(" · "))}</span></div>`).join("")}
      <div class="section-heading"><h3>Thông tin nguồn (${(revision.field_metadata || []).length})</h3></div>
      ${(revision.field_metadata || []).map((entry) => `<div class="revision-info"><span>${escapeHtml(entry.path)} · ${escapeHtml(entry.value_origin)}</span><span>${(entry.source_regions || []).length} vùng nguồn</span></div>`).join("")}
      <div class="section-heading"><h3>Điểm cần đối chiếu (${(revision.issues || []).length})</h3></div>
      ${(revision.issues || []).map((issue) => `<div class="issue issue-${issue.severity === "blocking" ? "blocking" : issue.severity === "warning" ? "warning" : "info"}"><strong>${escapeHtml(issue.code)}</strong>${escapeHtml(issue.message)}</div>`).join("")}</div>`;
}

function renderField(key, label, kind, value) {
  const inputType = kind === "date" ? "date" : kind === "time" ? "time" : "text";
  const inputMode = kind === "decimal" ? 'inputmode="decimal"' : "";
  const reviewed = state.changedPaths.has(`/${key}`);
  const placeholder = kind === "decimal" ? 'placeholder="Ví dụ: 85000"' : 'placeholder="Chưa xác định"';
  return `<div class="field"><label for="field-${key}">${escapeHtml(label)}</label><input id="field-${key}" data-scalar="${key}" type="${inputType}" ${inputMode} ${placeholder} value="${escapeHtml(value ?? "")}" ${state.busy ? "disabled" : ""} /><button type="button" class="btn btn-quiet btn-small" data-review-field="${key}" aria-label="${reviewed ? "Đã đánh dấu đối chiếu" : "Đánh dấu đã đối chiếu"}: ${escapeHtml(label)}" ${state.busy ? "disabled" : ""}>${reviewed ? "Đã đánh dấu đối chiếu" : "Đánh dấu đã đối chiếu"}</button></div>`;
}

function renderItems(items) {
  const cards = items.map((item, index) => `<article class="item-card"><div class="item-card-head"><span>Dòng hàng ${index + 1}</span><button type="button" class="btn btn-quiet btn-small" data-remove-item="${index}" aria-label="Xóa dòng hàng ${index + 1}" ${state.busy ? "disabled" : ""}>Xóa</button></div>
      <div class="item-grid">${ITEM_FIELDS.map(([key, label, kind]) => renderItemField(index, key, label, kind, item[key])).join("")}</div></article>`).join("");
  return `<div class="section-heading"><h3>Dòng hàng (${items.length})</h3><button type="button" class="btn btn-secondary btn-small" data-action="add-item" ${items.length >= 30 || state.busy ? "disabled" : ""}>+ Thêm dòng</button></div>
    ${cards || '<div class="empty-state empty-state-compact">Chưa có dòng hàng. Bạn có thể thêm nếu chứng từ có bảng hàng hóa.</div>'}`;
}

function renderItemField(index, key, label, kind, value) {
  const inputMode = kind === "decimal" ? 'inputmode="decimal"' : "";
  return `<div class="field"><label for="item-${index}-${key}">${escapeHtml(label)}</label><input id="item-${index}-${key}" data-index="${index}" data-item-field="${key}" type="text" ${inputMode} value="${escapeHtml(value ?? "")}" ${state.busy ? "disabled" : ""} /></div>`;
}

function renderIssues(issues) {
  if (!issues.length) return "";
  return `<div class="section-heading"><h3>Điểm cần đối chiếu (${issues.length})</h3></div>${issues.map((issue) => {
    const severity = issue.severity === "blocking" ? "blocking" : issue.severity === "warning" ? "warning" : "info";
    const checked = state.acknowledged.has(issue.id) ? "checked" : "";
    const content = `<strong>${escapeHtml(issue.code)}</strong>${escapeHtml(issue.message)}`;
    const fields = state.document.document_type === "receipt" ? RECEIPT_FIELDS : INVOICE_FIELDS;
    const sourceButtons = [...new Set(issue.paths || [])].filter(path =>
      fields.some(([key]) => path === `/${key}`) ||
      /^\/items\/(0|[1-9]\d*)\/([a-z_]+)$/.test(path) && ITEM_FIELDS.some(([key]) => path.endsWith(`/${key}`)))
      .map(path => {
        const item = /^\/items\/(\d+)\/([a-z_]+)$/.exec(path);
        const label = item ? `Dòng ${Number(item[1]) + 1} · ${ITEM_FIELDS.find(([key]) => key === item[2])[1]}`
          : fields.find(([key]) => path === `/${key}`)[1];
        return `<button type="button" class="btn btn-quiet btn-small" data-warning-source="${escapeHtml(path)}" aria-label="Xem vùng nguồn: ${escapeHtml(label)}" ${state.busy ? "disabled" : ""}>Xem vùng nguồn</button>`;
      }).join("");
    return `<div class="issue issue-${severity}">${issue.severity === "warning"
      ? `<label><input type="checkbox" data-ack="${escapeHtml(issue.id)}" ${checked} ${state.busy ? "disabled" : ""} /><span>${content}</span></label>`
      : content}${sourceButtons}</div>`;
  }).join("")}`;
}

function renderReviewConfirmation(warnings, blockers, allWarningsChecked) {
  const pending = hasUnsavedReview();
  return `<div class="field reason-field"><label for="review-reason">Ghi chú đối chiếu / lý do</label><input id="review-reason" data-reason value="${escapeHtml(state.reviewReason)}" maxlength="1000" ${state.busy ? "disabled" : ""} /></div>
    <label class="approval-check"><input type="checkbox" data-reviewed ${state.reviewed ? "checked" : ""} ${state.busy ? "disabled" : ""} /><span>Tôi đã đối chiếu dữ liệu với ảnh nguồn và xác nhận mức độ đầy đủ của chứng từ.</span></label>
    ${pending ? '<div class="notice">Có thay đổi hoặc xác nhận trường chưa lưu. Hãy lưu thành bản mới trước khi duyệt hoặc chạy xử lý lại.</div>' : ""}
    ${blockers.length ? `<div class="notice error" role="alert">Còn ${blockers.length} điều kiện chặn. Sửa dữ liệu hoặc kiểm tra lại nội dung trên ảnh trước khi duyệt.</div>` : ""}
    ${warnings.length && !allWarningsChecked ? '<div class="notice">Hãy xác nhận từng cảnh báo để tiếp tục duyệt.</div>' : ""}`;
}

function renderReviewActions(document, blockers, allWarningsChecked) {
  const pending = hasUnsavedReview();
  const canApprove = state.reviewed && !pending && !remoteChanged() && !blockers.length && allWarningsChecked && !state.busy && !autosaveFlight;
  const disabledSave = !pending || saveBlockedByRemote() || state.busy || !!autosaveFlight || autosaveBlocked || !document.head;
  return `<div class="action-row"><button type="button" class="btn btn-secondary" data-action="save" ${disabledSave ? "disabled" : ""}>${state.busyAction === "save" ? '<span class="spinner" aria-hidden="true"></span> Đang lưu' : "Lưu bản sửa"}</button>
      <button type="button" class="btn btn-primary" data-action="approve" ${canApprove ? "" : "disabled"}>${state.busyAction === "approve" ? '<span class="spinner" aria-hidden="true"></span> Đang duyệt' : "Duyệt bản này"}</button>
      <button type="button" class="btn btn-secondary" data-action="rerun" ${isActiveJob(document.job) || pending || remoteChanged() || state.busy || autosaveFlight ? "disabled" : ""}>${state.busyAction === "rerun" ? '<span class="spinner" aria-hidden="true"></span> Đang xếp hàng' : "Chạy xử lý lại"}</button></div>`;
}

root.addEventListener("toggle", (event) => {
  if (event.target === root.querySelector("[data-library]")) state.libraryOpen = event.target.open;
}, true);

function renderJobProgress(job) {
  const labels = { QUEUED: "Đang chờ xử lý", RUNNING: "Đang xử lý chứng từ", RETRYING: "Đang thử xử lý lại" };
  return `<div class="job-progress" role="status" aria-live="polite"><strong><span class="spinner" aria-hidden="true"></span> ${escapeHtml(labels[job.state] || "Đang xử lý")}</strong><p>Mã tác vụ ${escapeHtml(job.id.slice(0, 8))} · Giai đoạn: ${escapeHtml(job.stage || "WAITING")} · Lần thử ${escapeHtml(job.attempts)}</p><div class="progress-track" aria-hidden="true"><span></span></div></div>`;
}

function renderCandidates(runs) {
  return `<div class="section-heading"><h3>Kết quả xử lý khác</h3></div>${runs.map((run) => `<div class="revision-info"><span>Lần chạy ${escapeHtml(run.id.slice(0, 8))} · ${escapeHtml(formatDate(run.created_at))}</span><button type="button" class="btn btn-secondary btn-small" data-adopt-run="${escapeHtml(run.id)}" ${state.busy || autosaveFlight || remoteChanged() || hasUnsavedReview() || !state.document.head ? "disabled" : ""}>Áp dụng kết quả này</button></div>`).join("")}`;
}

function renderExport(document, approved, selectedId) {
  if (!approved.length) return `<div class="section-heading"><h3>Xuất dữ liệu</h3></div><div class="empty-state empty-state-compact">Chưa có bản nào được duyệt. Bản nháp không thể xuất.</div>`;
  return `<div class="section-heading"><h3>Xuất JSON đã duyệt</h3></div><div class="upload-controls"><div class="field"><label for="export-revision">Bản đã duyệt</label><select id="export-revision" data-export-revision>${approved.map((revision) => `<option value="${escapeHtml(revision.id)}" ${selectedId === revision.id ? "selected" : ""}>${escapeHtml(revision.id.slice(0, 8))} · ${escapeHtml(formatDate(revision.approved_at))}</option>`).join("")}</select></div><button type="button" class="btn btn-primary" data-action="export" ${state.busy ? "disabled" : ""}>${state.busyAction === "export" ? '<span class="spinner" aria-hidden="true"></span> Đang xuất' : "Xuất JSON"}</button></div><p class="upload-note">Chỉ xuất đúng bản đã duyệt đang chọn; bản nháp không thể xuất.</p>`;
}

function formatDate(value) {
  if (!value) return "";
  try { return new Intl.DateTimeFormat("vi-VN", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)); }
  catch { return String(value); }
}

root.addEventListener("submit", (event) => {
  if (event.target.matches("[data-login]")) return login(event);
  if (event.target.matches("[data-register]")) return register(event);
  if (event.target.matches("[data-upload]")) return uploadAndProcess(event);
});

root.addEventListener("input", (event) => {
  const target = event.target;
  if (target.name === "username") state.username = target.value;
  if (target.name === "password") state.password = target.value;
  if (target.name === "confirm-password") state.confirmPassword = target.value;
  if (target.matches("[data-scalar], [data-item-field]")) updateBoundValue(target);
  if (target.matches("[data-reason]")) state.reviewReason = target.value;
});

root.addEventListener("change", (event) => {
  const target = event.target;
  if (target.id === "upload-file") {
    state.uploadFile = target.files?.[0] || null;
    state.message = null;
    return render();
  }
  if (target.name === "document_type") { state.uploadType = target.value; return; }
  if (target.matches("[data-scalar], [data-item-field]")) { updateBoundValue(target); selectSource(target); return; }
  if (target.matches("[data-reason]")) { state.reviewReason = target.value; return; }
  if (target.matches("[data-ack]")) {
    if (target.checked) state.acknowledged.add(target.dataset.ack);
    else state.acknowledged.delete(target.dataset.ack);
    return render();
  }
  if (target.matches("[data-reviewed]")) { state.reviewed = target.checked; return render(); }
  if (target.matches("[data-export-revision]")) { state.exportRevisionId = target.value; }
});

root.addEventListener("click", (event) => {
  const authMode = event.target.closest("[data-auth-mode]");
  if (authMode) return showAuthForm(authMode.dataset.authMode);
  const source = event.target.closest("[data-warning-source]");
  if (source) return focusWarningSource(source.dataset.warningSource);
  const open = event.target.closest("[data-open]");
  if (open) return openDocument(open.dataset.open);
  if (state.busy && event.target.closest("[data-remove-item], [data-adopt-run], [data-review-field], [data-preview-revision]")) return;
  const preview = event.target.closest("[data-preview-revision]");
  if (preview) return previewRevision(preview.dataset.previewRevision);
  const reviewedField = event.target.closest("[data-review-field]");
  if (reviewedField) {
    state.changedPaths.add(`/${reviewedField.dataset.reviewField}`);
    scheduleAutosave();
    return render();
  }
  const remove = event.target.closest("[data-remove-item]");
  if (remove) {
    state.sourceSelection = null;
    const index = Number(remove.dataset.removeItem);
    state.changedItemFields.delete(state.rowIds[index]);
    state.payload.items.splice(index, 1);
    state.rowIds.splice(index, 1);
    state.changedPaths.add("/items");
    scheduleAutosave();
    return render();
  }
  const adopt = event.target.closest("[data-adopt-run]");
  if (adopt) return adoptCandidate(adopt.dataset.adoptRun);
  const action = event.target.closest("[data-action]")?.dataset.action;
  if (action === "logout") return logout();
  if (action === "image-fit") return setImageZoom(1);
  if (action === "reload") {
    if (state.selectedId && hasUnsavedReview() &&
        !window.confirm("Tải lại sẽ bỏ các thay đổi chưa lưu. Tiếp tục?")) return;
    return openDocument(state.selectedId, { force: true });
  }
  if (action === "save") return saveReview();
  if (action === "approve") return approve();
  if (action === "rerun") return rerun();
  if (action === "export") return exportRevision();
  if (action === "add-item" && !state.busy && state.payload.items.length < 30) {
    state.sourceSelection = null;
    state.payload.items.push(emptyItem());
    state.rowIds.push(crypto.randomUUID());
    state.changedPaths.add("/items");
    scheduleAutosave();
    render();
  }
});

root.addEventListener("change", (event) => {
  if (event.target.matches("#upload-file")) return;
});

root.addEventListener("dragover", (event) => {
  const dropzone = event.target.closest("[data-dropzone]");
  if (dropzone) { event.preventDefault(); dropzone.classList.add("dragging"); }
});
root.addEventListener("dragleave", (event) => event.target.closest("[data-dropzone]")?.classList.remove("dragging"));
root.addEventListener("drop", (event) => {
  const dropzone = event.target.closest("[data-dropzone]");
  if (!dropzone) return;
  event.preventDefault();
  dropzone.classList.remove("dragging");
  state.uploadFile = event.dataTransfer.files?.[0] || null;
  render();
});
root.addEventListener("click", (event) => {
  if (event.target.closest("[data-dropzone]") && !event.target.closest("label"))
    root.querySelector("#upload-file")?.click();
});

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && state.user) {
    const session = sessionGeneration;
    refreshDocuments().catch(error => {
      if (session === sessionGeneration) apiFailure(error, { passive: true });
    });
  }
});

start();
