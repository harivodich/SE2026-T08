import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import * as domain from "../../main/resources/static/domain.js";
import { ApiClient as ReviewApiClient } from "../../main/resources/static/api.js";

const source = readFileSync(new URL("../../main/resources/static/app.js", import.meta.url), "utf8")
  .replace(/import \{[\s\S]*?\} from "\.\/(?:api|domain)\.js";/g, "")
  + "\nglobalThis.hooks = { state, openDocument, previewRevision, refreshDocuments, pollJob, rerun, saveReview, approve, exportRevision, adoptCandidate, uploadAndProcess, login, logout, apiFailure, updateBoundValue, render, register, showAuthForm, setImageZoom: typeof setImageZoom === 'function' ? setImageZoom : undefined, handleImageWheel: typeof handleImageWheel === 'function' ? handleImageWheel : undefined, sourceForField: typeof sourceForField === 'function' ? sourceForField : undefined, selectSource: typeof selectSource === 'function' ? selectSource : undefined, syncSourceSelection: typeof syncSourceSelection === 'function' ? syncSourceSelection : undefined };";

class ApiError extends Error {
  constructor(status, code = "") { super("API error"); this.status = status; this.code = code; }
}

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((r, j) => { resolve = r; reject = j; });
  return { promise, resolve, reject };
}

async function harness(routes = {}) {
  const listeners = new Map();
  const timers = new Map();
  const intervals = [];
  let now = 0, nextTimer = 1;
  const controls = {
    '[data-action="save"]': { disabled: true },
    '[data-action="rerun"]': { disabled: false },
    '[data-action="approve"]': { disabled: true },
    '[data-message]': { hidden: true, textContent: "", className: "notice" },
    '[data-source-status]': { textContent: "" },
    sourcePolygons: [],
    downloads: [],
  };
  const root = {
    innerHTML: "",
    addEventListener(type, listener) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(listener);
    },
    querySelector(selector) { return controls[selector] ?? null; },
    querySelectorAll(selector) { return selector === '[data-source-path]' ? controls.sourcePolygons : []; },
    contains() { return false; },
  };
  const meta = { content: "csrf" };
  const mode = { content: routes.mode ?? "demo" };
  const document = {
    activeElement: null,
    body: { append(link) { link.connected = true; } },
    createElement() {
      return { setAttribute(key, value) { this[key] = value; },
        click() { assert.equal(this.connected, true); controls.downloads.push(this.href); },
        remove() { this.connected = false; } };
    },
    querySelector(selector) { return selector === "#app" ? root : selector === 'meta[name="vietdoc-mode"]' ? mode : meta; },
    addEventListener() {},
  };
  class ApiClient {
    me() { return Promise.reject(new ApiError(401)); }
    login(username, password) { return routes.login(username, password); }
    register(username, password) { return routes.register(username, password); }
    document(id) { return routes.document(id); }
    revisions(id) { return routes.revisions?.(id) ?? Promise.resolve({ items: [] }); }
    runs(id) { return routes.runs?.(id) ?? Promise.resolve({ items: [] }); }
    page(id, options) { return routes.page?.(id, options) ?? Promise.resolve({ url: id }); }
    listDocuments() { return routes.listDocuments(); }
    save(id, body) { return routes.reviewClient ? routes.reviewClient.save(id, body) : routes.save(id, body); }
    hasPendingSave(id, body) { return routes.reviewClient?.hasPendingSave(id, body) ?? false; }
    request(path) { return routes.request?.(path) ?? Promise.resolve({ state: "QUEUED" }); }
    createExport(id, body) { return routes.createExport(id, body); }
    createJob(id) { return routes.createJob?.(id) ?? Promise.resolve({ id: "job", state: "QUEUED" }); }
    approve(id, body) { return routes.approve?.(id, body) ?? Promise.resolve(doc(id, 2)); }
    adoptRun(id, body) { return routes.adoptRun?.(id, body) ?? Promise.resolve(doc(id, 2)); }
    upload(file, type) { return routes.upload?.(file, type) ?? Promise.resolve(doc("new", 1)); }
    logout() { return routes.logout?.() ?? Promise.resolve({ ok: true }); }
    csrf() { return routes.csrf?.() ?? Promise.resolve({ token: "new-csrf" }); }
  }
  const context = {
    ...domain, ApiClient, ApiError, document, root,
    window: { confirm: routes.confirm ?? (() => true) },
    URL: { createObjectURL: blob => blob.url, revokeObjectURL() {} },
    crypto: { randomUUID: () => "00000000-0000-4000-8000-000000000001" },
    structuredClone, AbortController, TextEncoder, setInterval: callback => intervals.push(callback), clearInterval() {},
    setTimeout(callback, delay) {
      const id = nextTimer++;
      timers.set(id, { callback, due: now + delay });
      return id;
    },
    clearTimeout(id) { timers.delete(id); },
    Intl, Date, console,
  };
  runInNewContext(source, context, { filename: "app.js" });
  await new Promise(setImmediate);
  context.hooks.state.user = { id: "u", username: "operator" };
  return {
    ...context.hooks, root, document, controls, intervals,
    async advance(ms) {
      const end = now + ms;
      while (true) {
        const due = [...timers].filter(([, timer]) => timer.due <= end)
          .sort((a, b) => a[1].due - b[1].due)[0];
        if (!due) break;
        now = due[1].due;
        timers.delete(due[0]);
        due[1].callback();
      }
      now = end;
      await new Promise(setImmediate);
    },
    async emit(type, target) {
      for (const listener of listeners.get(type) || [])
        await listener({ target, preventDefault() {} });
    },
  };
}

function doc(id, version, total = "100", items = []) {
  return {
    id, filename: `${id}.png`, document_type: "receipt", created_at: "2026-10-24T00:00:00Z",
    version, head_revision_id: `${id}-r${version}`, job: null,
    head: {
      id: `${id}-r${version}`, run_id: `${id}-run`, state: "DRAFT", issues: [],
      row_ids: items.map((_, i) => `00000000-0000-4000-8000-${String(i + 1).padStart(12, "0")}`),
      payload: { ...domain.emptyPayload("receipt"), total_amount: total, items },
    },
  };
}

test("registration returns to login without authenticating and clears both passwords", async () => {
  let registered;
  const app = await harness({ register: async (username, password) => {
    registered = { username, password }; return { user: { id: "new", username } };
  } });
  app.state.user = null;
  app.showAuthForm("register");
  app.state.username = "new-owner";
  app.state.password = app.state.confirmPassword = "test-registration-password";
  await app.register({ preventDefault() {} });
  assert.equal(registered.username, "new-owner");
  assert.equal(app.state.user, null);
  assert.equal(app.state.authMode, "login");
  assert.equal(app.state.username, "new-owner");
  assert.equal(app.state.password, "");
  assert.equal(app.state.confirmPassword, "");
  assert.match(app.root.innerHTML, /Đăng ký thành công/);
  assert.match(app.root.innerHTML, /data-login/);
});

test("registration rejects mismatched or oversized passwords before sending a request", async () => {
  let calls = 0;
  const app = await harness({ register: async () => { calls++; } });
  app.state.user = null;
  app.showAuthForm("register");
  app.state.username = "new-owner";
  app.state.password = "test-registration-password";
  app.state.confirmPassword = "different-password";
  await app.register({ preventDefault() {} });
  assert.equal(calls, 0);
  assert.match(app.state.message.text, /không khớp/);
  app.state.password = app.state.confirmPassword = "ậ".repeat(25);
  await app.register({ preventDefault() {} });
  assert.equal(calls, 0);
  assert.match(app.state.message.text, /72 byte/);
});

test("duplicate registration keeps username and registration form without retaining secrets", async () => {
  const app = await harness({ register: async () => { throw new ApiError(409, "USERNAME_UNAVAILABLE"); } });
  app.state.user = null;
  app.showAuthForm("register");
  app.state.username = "existing-user";
  app.state.password = app.state.confirmPassword = "test-registration-password";
  await app.register({ preventDefault() {} });
  assert.equal(app.state.authMode, "register");
  assert.equal(app.state.username, "existing-user");
  assert.equal(app.state.password, "");
  assert.equal(app.state.confirmPassword, "");
  assert.match(app.state.message.text, /USERNAME_UNAVAILABLE/);
});

test("auth form switch uses password-manager hints and prevents switching during submission", async () => {
  const pending = deferred(); let calls = 0;
  const app = await harness({ register: async username => { calls++; await pending.promise; return { user: { username } }; } });
  app.state.user = null;
  app.showAuthForm("register");
  assert.match(app.root.innerHTML, /autocomplete="new-password"/);
  assert.match(app.root.innerHTML, /id="confirm-password"/);
  app.state.username = "new-owner";
  app.state.password = app.state.confirmPassword = "test-registration-password";
  const request = app.register({ preventDefault() {} });
  await new Promise(setImmediate);
  await app.register({ preventDefault() {} });
  app.showAuthForm("login");
  assert.equal(calls, 1);
  assert.equal(app.state.authMode, "register");
  pending.resolve(); await request;
  assert.match(app.root.innerHTML, /autocomplete="current-password"/);
});

test("source selection highlights only the focused field without reviewing or saving", async () => {
  const current = doc("source", 1);
  const app = await harness({ document: async () => current, listDocuments: async () => ({ items: [current] }) });
  await app.openDocument("source");
  app.controls.sourcePolygons = ["/total_amount", "/merchant_name"].map(path => ({
    dataset: { sourcePath: path }, attributes: {}, setAttribute(key, value) { this.attributes[key] = value; },
  }));
  const before = JSON.stringify(app.state.payload);
  const html = app.root.innerHTML;
  app.selectSource({ dataset: { scalar: "total_amount" } });
  assert.deepEqual(app.controls.sourcePolygons.map(p => p.attributes.visibility), ["visible", "hidden"]);
  assert.match(app.controls['[data-source-status]'].textContent, /Tổng tiền/);
  assert.equal(app.state.changedPaths.size, 0);
  assert.equal(app.state.reviewed, false);
  assert.equal(JSON.stringify(app.state.payload), before);
  assert.equal(app.root.innerHTML, html, "choosing evidence must not redraw the editor");
});

test("source selection reports missing evidence and marks an unsaved value honestly", async () => {
  const current = doc("missing-source", 1);
  const app = await harness({ document: async () => current, listDocuments: async () => ({ items: [current] }) });
  await app.openDocument(current.id);
  app.state.payload.total_amount = "200";
  app.selectSource({ dataset: { scalar: "total_amount" } });
  assert.match(app.controls['[data-source-status]'].textContent, /Chưa có vùng nguồn đã xác minh/);
  app.controls.sourcePolygons = [{ dataset: { sourcePath: "/total_amount" }, setAttribute() {} }];
  app.syncSourceSelection();
  assert.match(app.controls['[data-source-status]'].textContent, /kết quả đã lưu/);
  assert.equal(app.sourceForField({ dataset: { scalar: "__proto__" } }), null);
});

test("item source follows stable row IDs after deletion and never borrows evidence for a new row", async () => {
  const current = doc("rows", 1, "100", [domain.emptyItem(), domain.emptyItem()]);
  const app = await harness({ document: async () => current, listDocuments: async () => ({ items: [current] }) });
  await app.openDocument(current.id);
  app.state.rowIds.shift();
  app.state.payload.items.shift();
  assert.equal(app.sourceForField({ dataset: { index: "0", itemField: "description" } }).path, "/items/1/description");
  app.state.rowIds.push("new-row");
  app.state.payload.items.push(domain.emptyItem());
  assert.equal(app.sourceForField({ dataset: { index: "1", itemField: "description" } }).path, null);
  app.state.rowIds[1] = app.state.rowIds[0];
  assert.equal(app.sourceForField({ dataset: { index: "0", itemField: "description" } }).path, null,
    "ambiguous duplicate row identities must not select evidence");
});

test("source selection cannot leak across revisions or documents", async () => {
  const a = doc("A", 1), b = doc("B", 1);
  const app = await harness({ document: async id => id === "A" ? a : b, listDocuments: async () => ({ items: [a, b] }) });
  await app.openDocument("A");
  app.selectSource({ dataset: { scalar: "total_amount" } });
  app.state.document.head.id = "new-head";
  app.syncSourceSelection();
  assert.equal(app.state.sourceSelection, null);
  await app.openDocument("B");
  assert.equal(app.state.sourceSelection, null);
});

test("a focused field rebinds evidence to the saved revision without replacing the input", async () => {
  const current = doc("focused-source", 1);
  const app = await harness({ document: async () => current, listDocuments: async () => ({ items: [current] }) });
  await app.openDocument(current.id);
  const input = { dataset: { scalar: "total_amount" }, matches: () => true };
  app.document.activeElement = input;
  app.root.contains = element => element === input;
  app.selectSource(input);
  app.state.document = doc(current.id, 2);
  app.render({ passive: true });
  assert.equal(app.state.sourceSelection.revisionId, "focused-source-r2");
  assert.equal(app.document.activeElement, input);
});

test("source overlay rejects degenerate geometry without rendering a separate warning checklist", async () => {
  const current = doc("geometry", 1);
  current.head.field_metadata = [{ path: "/total_amount", source_regions: [
    { page: 0, quad: [[.1, .1], [.1, .1], [.1, .1], [.1, .1]] },
  ] }];
  current.head.issues = [{ id: "warn", code: "CHECK", severity: "warning", paths: ["/total_amount"], message: "Đối chiếu" }];
  const app = await harness({ document: async () => current, listDocuments: async () => ({ items: [current] }) });
  await app.openDocument(current.id);
  assert.doesNotMatch(app.root.innerHTML, /<polygon/);
  assert.doesNotMatch(app.root.innerHTML, /data-ack=|data-warning-source|Điểm cần đối chiếu/);
});

test("invoice source selection uses invoice labels and ignores receipt-only fields", async () => {
  const current = doc("invoice", 1);
  current.document_type = "invoice";
  current.head.payload = { ...domain.emptyPayload("invoice"), invoice_number: "INV-1" };
  const app = await harness({ document: async () => current, listDocuments: async () => ({ items: [current] }) });
  await app.openDocument(current.id);
  app.selectSource({ dataset: { scalar: "invoice_number" } });
  assert.match(app.controls['[data-source-status]'].textContent, /Số hóa đơn/);
  assert.equal(app.sourceForField({ dataset: { scalar: "merchant_name" } }), null);
});

test("polling preserves editor base and prevents silent save over a newer head", async () => {
  const old = doc("A", 1), newer = doc("A", 2, "300");
  let saves = 0;
  const app = await harness({
    document: async () => old,
    listDocuments: async () => ({ items: [newer] }),
    save: async () => { saves++; return newer; },
  });
  await app.openDocument("A");
  app.state.payload.total_amount = "200";
  await app.refreshDocuments();
  assert.equal(app.state.editorBase.version, 1);
  assert.equal(app.state.payload.total_amount, "200");
  assert.equal(app.state.remoteDocument.version, 2);
  await app.saveReview();
  assert.equal(saves, 0);
  assert.match(app.root.innerHTML, /data-remote-notice >Chứng từ đã thay đổi/);
});

for (const autosave of [false, true]) {
  for (const remoteVersion of [2, 3]) {
    test(`lost ${autosave ? "automatic" : "manual"} save can replay after poll v${remoteVersion}`, async () => {
      const id = `retry-${autosave}-${remoteVersion}`;
      const original = doc(id, 1), committed = doc(id, 2, "200");
      let remote = original, writes = 0;
      const calls = [];
      const client = new ReviewApiClient();
      client.request = async (_path, options) => {
        calls.push(options);
        if (calls.length === 1) {
          writes++;
          remote = committed;
          throw new Error("response lost after commit");
        }
        assert.equal(options.headers["Idempotency-Key"], calls[0].headers["Idempotency-Key"]);
        assert.equal(options.body, calls[0].body);
        return committed; // Receipt replay returns the original result, not a new write.
      };
      const app = await harness({
        reviewClient: client, document: async () => original,
        listDocuments: async () => ({ items: [remote] }),
      });
      await app.openDocument(id);
      app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
      if (autosave) await app.advance(700);
      else await app.saveReview();
      if (remoteVersion === 3) remote = doc(id, 3, "300");
      await app.refreshDocuments();
      assert.equal(app.state.editorBase.version, 1);
      assert.equal(app.controls['[data-action="save"]'].disabled, false);
      await app.saveReview();
      assert.equal(calls.length, 2);
      assert.equal(writes, 1);
      assert.equal(app.state.editorBase.version, 2);
      assert.equal(app.state.payload.total_amount, "200");
      assert.equal(app.state.remoteDocument?.version ?? null, remoteVersion === 3 ? 3 : null);
      // An unrelated newer head remains guarded, including after a successful replay.
      if (remoteVersion === 3) {
        app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "400" });
        await app.saveReview();
        assert.equal(calls.length, 2);
        assert.equal(app.controls['[data-action="save"]'].disabled, true);
      }
    });
  }
}

test("changed draft cannot reuse a lost save to cross the remote-head guard", async () => {
  const original = doc("changed-retry", 1), remote = doc("changed-retry", 2, "200");
  let calls = 0;
  const client = new ReviewApiClient();
  client.request = async () => { calls++; throw new Error("response lost"); };
  const app = await harness({
    reviewClient: client, document: async () => original,
    listDocuments: async () => ({ items: [remote] }),
  });
  await app.openDocument(original.id);
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  await app.saveReview();
  await app.refreshDocuments();
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "250" });
  await app.saveReview();
  await app.advance(1000);
  assert.equal(calls, 1);
  assert.equal(app.controls['[data-action="save"]'].disabled, true);
  assert.equal(app.state.payload.total_amount, "250");
});

test("late detail and image responses cannot replace the selected document", async () => {
  const a = deferred(), b = deferred();
  const app = await harness({
    document: id => (id === "A" ? a.promise : b.promise),
    listDocuments: async () => ({ items: [] }),
  });
  const first = app.openDocument("A");
  const second = app.openDocument("B");
  b.resolve(doc("B", 1));
  await second;
  a.resolve(doc("A", 1));
  await first;
  assert.equal(app.state.selectedId, "B");
  assert.equal(app.state.document.id, "B");
  assert.equal(app.state.imageUrl, "B");
});

test("viewer requests the selected revision and refreshes canonical after first job", async () => {
  const pending = doc("A", 1);
  pending.head = null;
  pending.head_revision_id = null;
  pending.job = { id: "job", state: "QUEUED" };
  const finished = doc("A", 2);
  finished.job = { id: "job", state: "SUCCEEDED" };
  let reads = 0;
  const pages = [];
  const app = await harness({
    document: async () => ++reads === 1 ? pending : finished,
    page: async (_id, options) => {
      pages.push(options.revisionId);
      return { url: options.revisionId || "original" };
    },
    listDocuments: async () => ({ items: [finished] }),
    request: async () => finished.job,
  });
  await app.openDocument("A");
  assert.equal(app.state.imageUrl, "original");
  await app.pollJob();
  assert.equal(app.state.imageUrl, finished.head_revision_id);
  assert.deepEqual(pages, [null, finished.head_revision_id]);
});

test("history preview pins its own image and data, then returns to current revision", async () => {
  const current = doc("A", 2, "200");
  current.head.field_metadata = [{ path: "/total_amount", source_regions: [
    { page: 0, quad: [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2], [0.1, 0.2]] },
  ] }];
  const old = { ...doc("A", 1, "100").head, id: "A-r1", origin: "prediction",
    created_at: "2026-10-23T00:00:00Z", field_metadata: [{ path: "/total_amount", source_regions: [
      { page: 0, quad: [[0.3, 0.3], [0.4, 0.3], [0.4, 0.4], [0.3, 0.4]] },
    ] }], state: "DRAFT" };
  const requested = [];
  const app = await harness({
    document: async () => current,
    revisions: async () => ({ items: [current.head, old] }),
    page: async (_id, options) => {
      requested.push(options.revisionId);
      return { url: options.revisionId };
    },
    listDocuments: async () => ({ items: [current] }),
  });
  await app.openDocument("A");
  await app.previewRevision("A-r1");
  assert.equal(app.state.previewRevisionId, "A-r1");
  assert.equal(app.state.imageUrl, "A-r1");
  assert.match(app.root.innerHTML, /Revision lịch sử/);
  assert.match(app.root.innerHTML, /100/);
  assert.match(app.root.innerHTML, /300,300 400,300 400,400 300,400/);
  assert.doesNotMatch(app.root.innerHTML, /100,100 200,100 200,200 100,200/);
  assert.equal(app.state.payload.total_amount, "200");
  await app.previewRevision("A-r2");
  assert.equal(app.state.previewRevisionId, null);
  assert.equal(app.state.imageUrl, "A-r2");
  assert.match(app.root.innerHTML, /100,100 200,100 200,200 100,200/);
  assert.deepEqual(requested, ["A-r2", "A-r1", "A-r2"]);
});

test("unsaved edits prevent switching to a historical revision", async () => {
  const current = doc("A", 2);
  let reads = 0;
  const app = await harness({
    document: async () => current,
    revisions: async () => ({ items: [{ ...doc("A", 1).head, id: "A-r1" }] }),
    page: async () => { reads++; return { url: "page" }; },
    listDocuments: async () => ({ items: [current] }),
  });
  await app.openDocument("A");
  app.state.payload.total_amount = "300";
  await app.previewRevision("A-r1");
  assert.equal(reads, 1);
  assert.equal(app.state.previewRevisionId, null);
  assert.equal(app.state.payload.total_amount, "300");
});

test("reselecting a loaded document preserves payload and review draft without refetching", async () => {
  const original = doc("A", 1);
  let reads = 0, prompts = 0;
  const app = await harness({
    document: async () => { reads++; return original; },
    listDocuments: async () => ({ items: [original] }),
    confirm: () => { prompts++; return false; },
  });
  await app.openDocument("A");
  app.state.payload.total_amount = "200";
  app.state.changedPaths.add("/total_amount");
  app.state.changedItemFields.set("row-1", new Set(["description"]));
  await app.openDocument("A");
  assert.equal(reads, 1);
  assert.equal(prompts, 0);
  assert.equal(app.state.payload.total_amount, "200");
  assert.equal(app.state.changedPaths.size, 1);
  assert.equal(app.state.changedItemFields.size, 1);
  await app.openDocument("B");
  assert.equal(prompts, 1);
  assert.equal(reads, 1);
  assert.equal(app.state.selectedId, "A");
});

test("reselecting a document retries after its first load fails", async () => {
  let reads = 0;
  const app = await harness({
    document: async () => {
      if (++reads === 1) throw new Error("temporary failure");
      return doc("A", 1);
    },
    listDocuments: async () => ({ items: [] }),
  });
  await app.openDocument("A");
  assert.equal(app.state.document, null);
  await app.openDocument("A");
  assert.equal(reads, 2);
  assert.equal(app.state.document.id, "A");
});

test("saving a remaining row remaps reviewed path after deleting an earlier row", async () => {
  const item = { ...domain.emptyItem(), description: "B" };
  const original = doc("A", 1, "100", [{ ...item, description: "A" }, item]);
  let sent;
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: async (_, body) => { sent = body; return doc("A", 2, "100", body.payload.items); },
  });
  await app.openDocument("A");
  const remainingId = app.state.rowIds[1];
  app.state.changedItemFields.set(remainingId, new Set(["description"]));
  app.state.payload.items.splice(0, 1);
  app.state.rowIds.splice(0, 1);
  app.state.changedPaths.add("/items");
  await app.saveReview();
  assert.deepEqual(Array.from(sent.reviewed_paths), ["/items", "/items/0/description"]);
  assert.equal(sent.payload.items[0].description, "B");
});

test("unchanged field review creates a metadata-only revision", async () => {
  const original = doc("A", 1);
  let sent;
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: async (_, body) => { sent = body; return doc("A", 2); },
  });
  await app.openDocument("A");
  app.state.changedPaths.add("/total_amount");
  await app.saveReview();
  assert.equal(sent.payload.total_amount, "100");
  assert.deepEqual(Array.from(sent.reviewed_paths), ["/total_amount"]);
});

test("editor inputs are locked while save is pending", async () => {
  const original = doc("A", 1);
  original.head.issues = [{ id: "warn-1", severity: "warning", code: "REVIEW", message: "Check" }];
  const pending = deferred();
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: async () => pending.promise,
  });
  await app.openDocument("A");
  app.state.payload.total_amount = "200";
  const saving = app.saveReview();
  assert.match(app.root.innerHTML, /data-scalar="total_amount"[^>]*disabled/);
  assert.match(app.root.innerHTML, /data-reason[^>]*disabled/);
  assert.match(app.root.innerHTML, /data-reviewed[^>]*disabled/);
  assert.doesNotMatch(app.root.innerHTML, /data-ack=/);
  pending.resolve(doc("A", 2, "200"));
  await saving;
  assert.equal(app.state.payload.total_amount, "200");
});

test("failed job polling cannot unlock or overwrite a pending save", async () => {
  const original = doc("A", 1);
  original.job = { id: "job", state: "QUEUED" };
  const pending = deferred();
  let saves = 0;
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    request: async () => { throw new ApiError(503); },
    save: async () => { saves++; return pending.promise; },
  });
  await app.openDocument("A");
  app.state.payload.total_amount = "200";
  const saving = app.saveReview();
  await app.pollJob();
  assert.equal(app.state.busy, true);
  assert.equal(app.state.busyAction, "save");
  assert.match(app.root.innerHTML, /data-scalar="total_amount"[^>]*disabled/);
  await app.saveReview();
  assert.equal(saves, 1);
  pending.resolve(doc("A", 2, "200"));
  await saving;
  assert.equal(app.state.busy, false);
  assert.equal(app.state.payload.total_amount, "200");
});

test("failed list polling preserves pending mutation locks; owner finally releases them", async () => {
  const original = doc("A", 1);
  const pending = deferred();
  let listFails = false;
  const app = await harness({
    document: async () => original,
    listDocuments: async () => {
      if (listFails) throw new ApiError(503);
      return { items: [original] };
    },
    save: async () => pending.promise,
  });
  await app.openDocument("A");
  app.state.payload.total_amount = "200";
  const saving = app.saveReview();
  listFails = true;
  await app.refreshDocuments().catch(error => app.apiFailure(error));
  assert.equal(app.state.busy, true);
  assert.match(app.root.innerHTML, /data-scalar="total_amount"[^>]*disabled/);
  pending.reject(new ApiError(503));
  await saving;
  assert.equal(app.state.busy, false);
  assert.equal(app.state.payload.total_amount, "200");
});

test("401 during a pending save clears session and ignores its late response", async () => {
  const original = doc("A", 1);
  const pending = deferred();
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: async () => pending.promise,
  });
  await app.openDocument("A");
  app.state.payload.total_amount = "200";
  const saving = app.saveReview();
  app.apiFailure(new ApiError(401));
  pending.resolve(doc("A", 2, "200"));
  await saving;
  assert.equal(app.state.user, null);
  assert.equal(app.state.document, null);
  assert.equal(app.state.busy, false);
  assert.match(app.root.innerHTML, /Phiên đăng nhập đã hết hạn/);
});

test("rerun rejects unsaved payload and review marks, then works after save", async () => {
  const original = doc("A", 1);
  let latest = original;
  let jobs = 0;
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [latest] }),
    save: async () => { latest = doc("A", 2, "200"); return latest; },
    createJob: async () => { jobs++; return { id: "job", state: "QUEUED" }; },
  });
  await app.openDocument("A");
  app.state.payload.total_amount = "200";
  await app.rerun();
  assert.equal(jobs, 0);
  assert.match(app.root.innerHTML, /data-action="rerun"[^>]*disabled/);
  app.state.payload.total_amount = "100";
  app.state.changedPaths.add("/total_amount");
  await app.rerun();
  assert.equal(jobs, 0);
  app.state.changedPaths.clear();
  app.state.changedItemFields.set("row-1", new Set(["description"]));
  await app.rerun();
  assert.equal(jobs, 0);
  app.state.changedItemFields.clear();
  app.state.payload.total_amount = "200";
  await app.saveReview();
  await app.rerun();
  assert.equal(jobs, 1);
});

test("typing updates Save and Rerun immediately without rebuilding the focused editor", async () => {
  const original = doc("A", 1);
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
  });
  await app.openDocument("A");
  const html = app.root.innerHTML;
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  assert.equal(app.controls['[data-action="save"]'].disabled, false);
  assert.equal(app.controls['[data-action="rerun"]'].disabled, true);
  assert.equal(app.root.innerHTML, html);
});

test("field change before a Save click keeps the button node and sends one request", async () => {
  const original = doc("A", 1);
  let saves = 0, sent;
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: async (_, body) => { saves++; sent = body; return doc("A", 2, "200"); },
  });
  await app.openDocument("A");
  const html = app.root.innerHTML;
  const target = {
    dataset: { scalar: "total_amount" }, value: "200",
    matches: selector => selector.includes("[data-scalar]"),
  };
  await app.emit("change", target);
  assert.equal(app.root.innerHTML, html);
  assert.equal(app.controls['[data-action="save"]'].disabled, false);
  await app.saveReview();
  assert.equal(saves, 1);
  assert.equal(sent.payload.total_amount, "200");
});

test("VT-031 autosave debounces a review edit and sends the current CAS base", async () => {
  const original = doc("A", 1);
  const calls = [];
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: async (_, body) => { calls.push(body); return doc("A", 2, body.payload.total_amount); },
  });
  await app.openDocument("A");
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "2" });
  await app.advance(400);
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  await app.advance(699);
  assert.equal(calls.length, 0);
  await app.advance(1);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].base_revision_id, "A-r1");
  assert.equal(calls[0].expected_document_version, 1);
  assert.equal(calls[0].payload.total_amount, "200");
});

test("VT-031 newer edit survives an older autosave response and is saved from the new base", async () => {
  const original = doc("A", 1), first = deferred();
  const calls = [];
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: (_, body) => { calls.push(body); return calls.length === 1 ? first.promise : Promise.resolve(doc("A", 3, "300")); },
  });
  await app.openDocument("A");
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  await app.advance(700);
  assert.equal(calls.length, 1);
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "300" });
  first.resolve(doc("A", 2, "200"));
  await new Promise(setImmediate);
  assert.equal(app.state.payload.total_amount, "300");
  await app.advance(700);
  assert.equal(calls.length, 2);
  assert.equal(calls[1].base_revision_id, "A-r2");
  assert.equal(calls[1].expected_document_version, 2);
  assert.equal(calls[1].payload.total_amount, "300");
});

test("VT-031 blur after a completed autosave does not create a duplicate revision", async () => {
  const original = doc("A", 1), calls = [];
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: async (_, body) => { calls.push(body); return doc("A", 2, body.payload.total_amount); },
  });
  await app.openDocument("A");
  const field = {
    dataset: { scalar: "total_amount" },
    value: "200",
    matches: selector => selector === "[data-scalar], [data-item-field]" ||
      selector === "input, textarea, select",
  };
  app.root.contains = element => element === field;
  app.document.activeElement = field;
  await app.emit("input", field);
  await app.advance(700);
  assert.equal(app.state.editorBase.version, 2);
  app.document.activeElement = null;
  await app.emit("change", field);
  await app.advance(700);
  assert.equal(calls.length, 1);

  const reviewButton = { dataset: { reviewField: "total_amount" } };
  await app.emit("click", { closest: selector => selector === "[data-review-field]" ? reviewButton : null });
  await app.advance(700);
  assert.equal(calls.length, 2);
  assert.deepEqual(Array.from(calls[1].reviewed_paths), ["/total_amount"]);
});

test("VT-031 retains a newer remote head when an earlier save succeeds", async () => {
  const original = doc("A", 1), first = deferred(), calls = [];
  let remote = doc("A", 3, "300");
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [remote] }),
    save: async (_, body) => {
      calls.push(body);
      if (calls.length > 1) throw new ApiError(409, "REVISION_CONFLICT");
      return first.promise;
    },
  });
  await app.openDocument("A");
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  await app.advance(700);
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "250" });
  await app.refreshDocuments();
  remote = doc("A", 2, "200");
  await app.refreshDocuments();
  first.resolve(remote);
  await app.advance(0);
  await app.advance(700);
  assert.equal(app.state.remoteDocument?.version, 3);
  assert.equal(app.state.payload.total_amount, "250");
  assert.equal(calls.length, 1);
});

test("VT-031 a note edited during save goes into the next revision", async () => {
  const original = doc("A", 1), first = deferred(), calls = [];
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: async (_, body) => {
      calls.push(body);
      return calls.length === 1 ? first.promise : doc("A", 3, body.payload.total_amount);
    },
  });
  await app.openDocument("A");
  const reason = value => ({ value, matches: selector => selector === "[data-reason]" });
  await app.emit("input", reason("First reason"));
  await app.advance(700);
  assert.equal(calls.length, 0);
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  await app.advance(700);
  await app.emit("input", reason("Note typed during save"));
  first.resolve(doc("A", 2, "200"));
  await app.advance(0);
  await app.advance(700);
  assert.equal(calls.length, 2);
  assert.equal(calls[0].reason, "First reason");
  assert.equal(calls[1].base_revision_id, "A-r2");
  assert.equal(calls[1].reason, "Note typed during save");
});

test("VT-031 a stale autosave keeps the local draft and does not retry without a new edit", async () => {
  const original = doc("A", 1);
  let calls = 0;
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: async () => { calls++; throw new ApiError(409, "REVISION_CONFLICT"); },
  });
  await app.openDocument("A");
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  await app.advance(700);
  assert.equal(app.state.payload.total_amount, "200");
  assert.equal(app.state.editorBase.version, 1);
  await app.advance(10000);
  assert.equal(calls, 1);
});

for (const status of [409, 422]) {
  test(`VT-031 background save error ${status} leaves the focused editor mounted`, async () => {
    const original = doc("A", 1);
    const app = await harness({
      document: async () => original,
      listDocuments: async () => ({ items: [original] }),
      save: async () => { throw new ApiError(status); },
    });
    await app.openDocument("A");
    const field = { dataset: { scalar: "total_amount" }, value: "100.", matches: () => true };
    app.root.contains = element => element === field;
    app.document.activeElement = field;
    const html = app.root.innerHTML;
    app.updateBoundValue(field);
    await app.advance(700);
    assert.equal(app.root.innerHTML, html);
    assert.equal(app.document.activeElement, field);
    assert.equal(app.state.payload.total_amount, "100.");
    assert.equal(app.controls['[data-message]'].hidden, false);
    assert.equal(app.controls['[data-action="save"]'].disabled, status === 409);
  });
}

test("VT-031 manual save cancels a queued autosave", async () => {
  const original = doc("A", 1);
  const calls = [];
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    save: async (_, body) => { calls.push(body); return doc("A", 2, "200"); },
  });
  await app.openDocument("A");
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  await app.saveReview();
  await app.advance(1000);
  assert.equal(calls.length, 1);
  assert.equal(app.state.editorBase.version, 2);
});

test("VT-031 navigating to another document cancels its queued autosave", async () => {
  const a = doc("A", 1), b = doc("B", 1);
  let saves = 0;
  const app = await harness({
    document: async id => id === "A" ? a : b,
    listDocuments: async () => ({ items: [a, b] }),
    save: async () => { saves++; return doc("A", 2, "200"); },
  });
  await app.openDocument("A");
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  await app.openDocument("B");
  await app.advance(1000);
  assert.equal(saves, 0);
  assert.equal(app.state.selectedId, "B");
});

test("stale upload finally cannot unlock a newer document open", async () => {
  const u = deferred(), b = deferred();
  let uploads = 0;
  const app = await harness({
    document: id => id === "U" ? u.promise : b.promise,
    listDocuments: async () => ({ items: [] }),
    upload: async () => { uploads++; return doc("U", 1); },
    createJob: async () => ({ id: "job", state: "QUEUED" }),
  });
  app.state.uploadFile = { name: "receipt.png", type: "image/png" };
  const uploading = app.uploadAndProcess({ preventDefault() {} });
  await new Promise(setImmediate);
  assert.equal(app.state.busyAction, "open");
  assert.equal(app.state.selectedId, "U");
  const openingB = app.openDocument("B");
  assert.equal(app.state.busyAction, "open");
  u.reject(Object.assign(new Error("aborted"), { name: "AbortError" }));
  await uploading;
  assert.equal(app.state.busy, true);
  assert.equal(app.state.selectedId, "B");
  app.state.uploadFile = { name: "second.png", type: "image/png" };
  await app.uploadAndProcess({ preventDefault() {} });
  assert.equal(uploads, 1);
  b.resolve(doc("B", 1));
  await openingB;
  assert.equal(app.state.busy, false);
  assert.equal(app.state.document.id, "B");
});

test("focused editor keeps its draft but disables Save when polling finds a remote version", async () => {
  const original = doc("A", 1), newer = doc("A", 2, "300");
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [newer] }),
  });
  await app.openDocument("A");
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  assert.equal(app.controls['[data-action="save"]'].disabled, false);
  const html = app.root.innerHTML;
  app.root.contains = () => true;
  app.document.activeElement = { matches: () => true };
  await app.refreshDocuments();
  assert.equal(app.root.innerHTML, html);
  assert.equal(app.state.payload.total_amount, "200");
  assert.equal(app.state.remoteDocument.version, 2);
  assert.equal(app.controls['[data-action="save"]'].disabled, true);
  assert.equal(app.controls['[data-action="rerun"]'].disabled, true);
});

test("list polling failure shows an error without replacing the focused editor", async () => {
  const original = doc("A", 1);
  let listFails = false;
  const app = await harness({
    login: async () => ({ user: { id: "u", username: "operator" } }),
    document: async () => original,
    listDocuments: async () => {
      if (listFails) throw new ApiError(503, "LIST_UNAVAILABLE");
      return { items: [original] };
    },
  });
  await app.login({ preventDefault() {} });
  await app.openDocument("A");
  const active = { dataset: { scalar: "total_amount" }, value: "200", matches: () => true };
  app.root.contains = element => element === active;
  app.document.activeElement = active;
  app.updateBoundValue(active);
  const html = app.root.innerHTML;
  listFails = true;
  await app.intervals[0]();
  assert.equal(app.root.innerHTML, html);
  assert.equal(app.document.activeElement, active);
  assert.equal(app.state.payload.total_amount, "200");
  assert.equal(app.controls['[data-action="save"]'].disabled, false);
  assert.equal(app.controls['[data-message]'].hidden, false);
  assert.equal(app.controls['[data-message]'].textContent, "API error (LIST_UNAVAILABLE)");
});

test("job polling failure preserves focus, while an expired session still exits", async () => {
  const original = doc("A", 1);
  original.job = { id: "job", state: "QUEUED" };
  const app = await harness({
    document: async () => original,
    listDocuments: async () => ({ items: [original] }),
    request: async () => { throw new ApiError(503, "JOB_UNAVAILABLE"); },
  });
  await app.openDocument("A");
  const active = { matches: () => true };
  app.root.contains = element => element === active;
  app.document.activeElement = active;
  const html = app.root.innerHTML;
  await app.pollJob();
  assert.equal(app.root.innerHTML, html);
  assert.equal(app.document.activeElement, active);
  assert.equal(app.controls['[data-message]'].textContent, "API error (JOB_UNAVAILABLE)");
  app.apiFailure(new ApiError(401), { passive: true });
  assert.equal(app.state.user, null);
  assert.match(app.root.innerHTML, /Phiên đăng nhập đã hết hạn/);
});

for (const action of ["approve", "adopt", "rerun", "upload"]) {
  test(`${action} keeps its lock through background failure and releases it on request error`, async () => {
    const original = doc("A", 1);
    const pending = deferred();
    let calls = 0;
    const request = () => { calls++; return pending.promise; };
    const app = await harness({
      document: async () => original,
      listDocuments: async () => ({ items: [original] }),
      approve: request, adoptRun: request, createJob: request, upload: request,
    });
    if (action !== "upload") await app.openDocument("A");
    if (action === "approve") app.state.reviewed = true;
    if (action === "upload") app.state.uploadFile = { name: "receipt.png", type: "image/png" };
    const startAction = () => ({
      approve: () => app.approve(),
      adopt: () => app.adoptCandidate("run-2"),
      rerun: () => app.rerun(),
      upload: () => app.uploadAndProcess({ preventDefault() {} }),
    })[action]();
    const inFlight = startAction();
    app.apiFailure(new ApiError(503));
    assert.equal(app.state.busy, true);
    await startAction();
    assert.equal(calls, 1);
    pending.reject(new ApiError(503));
    await inFlight;
    assert.equal(app.state.busy, false);
  });
}

test("the visible mode identifies demo fixtures and manual operation", async () => {
  const demo = await harness({ listDocuments: async () => ({ items: [] }) });
  assert.match(demo.root.innerHTML, /Demo · kết quả giả lập/);
  const manual = await harness({
    mode: "manual", document: async () => doc("A", 1),
    listDocuments: async () => ({ items: [] }),
  });
  await manual.openDocument("A");
  assert.match(manual.root.innerHTML, /Manual · không chạy AI/);
});

test("passive polling keeps the active editor DOM and filters the current run", async () => {
  const original = doc("A", 1);
  const app = await harness({
    document: async () => original,
    runs: async () => ({ items: [{ id: "A-run", created_at: original.created_at }] }),
    listDocuments: async () => ({ items: [original] }),
  });
  await app.openDocument("A");
  assert.doesNotMatch(app.root.innerHTML, /Kết quả xử lý khác/);
  const html = app.root.innerHTML;
  app.root.contains = () => true;
  app.document.activeElement = { matches: () => true };
  await app.refreshDocuments();
  assert.equal(app.root.innerHTML, html);
});

test("logout resets busy and refreshes CSRF for login without page reload", async () => {
  const app = await harness({ listDocuments: async () => ({ items: [] }) });
  await app.logout();
  assert.equal(app.state.busy, false);
  assert.equal(app.state.user, null);
  assert.equal(app.document.querySelector('meta[name="_csrf"]').content, "new-csrf");
  assert.match(app.root.innerHTML, /Đăng nhập/);
  assert.doesNotMatch(app.root.innerHTML, /Đang đăng nhập/);
});

test("login refreshes CSRF before and after session rotation", async () => {
  let refreshes = 0;
  const app = await harness({
    listDocuments: async () => ({ items: [] }),
    csrf: async () => ({ token: `csrf-${++refreshes}` }),
    login: async () => ({ user: { id: "u", username: "operator" } }),
  });
  app.state.user = null;
  app.state.username = "operator";
  app.state.password = "secret";
  await app.login({ preventDefault() {} });
  assert.equal(refreshes, 2);
  assert.equal(app.document.querySelector('meta[name="_csrf"]').content, "csrf-2");
  assert.equal(app.state.user.username, "operator");
});

test("invalid login keeps the login form and displays the credential error", async () => {
  const app = await harness({
    listDocuments: async () => ({ items: [] }),
    login: async () => { throw new ApiError(401, "INVALID_CREDENTIALS"); },
  });
  app.state.user = null;
  app.state.username = "operator";
  await app.login({ preventDefault() {} });
  assert.equal(app.state.user, null);
  assert.equal(app.state.busy, false);
  assert.match(app.root.innerHTML, /API error/);
  assert.doesNotMatch(app.root.innerHTML, /Phiên đăng nhập đã hết hạn/);
});


test("file selection stays keyboard accessible through its native labelled input", async () => {
  const app = await harness({ listDocuments: async () => ({ items: [] }) });
  app.render();
  const html = app.root.innerHTML;
  const input = html.match(/<input[^>]*id="upload-file"[^>]*>/)?.[0];
  assert.ok(input);
  assert.doesNotMatch(input, /\shidden(?:\s|\/?>)/);
  assert.match(html, /<label[^>]*for="upload-file"[^>]*>[\s\S]*?<input[^>]*id="upload-file"/);
});

test("pending save keeps an accessible text label and the active document is indicated", async () => {
  const original = doc("A", 1);
  const pending = deferred();
  const app = await harness({ document: async () => original, listDocuments: async () => ({items:[original]}), save: () => pending.promise });
  await app.refreshDocuments();
  await app.openDocument("A");
  app.state.payload.total_amount = "200";
  app.state.changedPaths.add("/total_amount");
  const saving = app.saveReview();
  const html = app.root.innerHTML;
  const button = html.match(/<button[^>]*data-action="save"[^>]*>([\s\S]*?)<\/button>/)?.[1];
  assert.ok(button);
  assert.match(button.replace(/<[^>]*>/g, "").trim(), /\S/);
  assert.match(html, /<button[^>]*data-open="A"[^>]*aria-current="true"|<button[^>]*aria-current="true"[^>]*data-open="A"/);
  pending.resolve(doc("A",2,"200"));
  await saving;
});

test("invalid timestamp fallback is escaped in document metadata", async () => {
  const original = doc("A", 1);
  original.created_at = '<img src=x onerror="alert(1)">';
  const app = await harness({ listDocuments: async () => ({items:[original]}) });
  await app.refreshDocuments();
  assert.doesNotMatch(app.root.innerHTML, /<img src=x/);
  assert.match(app.root.innerHTML, /&lt;img src=x/);
});


test("review mark without a value edit still announces an unsaved change", async () => {
  const app = await harness({document: async () => doc("A",1),listDocuments:async()=>({items:[]})});
  await app.openDocument("A");
  app.state.changedPaths.add("/total_amount");
  app.render();
  const label = app.root.innerHTML.match(/data-save-state[^>]*>([^<]*)</)?.[1];
  assert.equal(label, "Có thay đổi chưa lưu");
});

test("field review controls identify their associated field", async () => {
  const app = await harness({document:async()=>doc("A",1),listDocuments:async()=>({items:[]})});
  await app.openDocument("A");
  const control = app.root.innerHTML.match(/<button[^>]*data-review-field="total_amount"[^>]*>/)?.[0];
  assert.ok(control);
  assert.match(control, /aria-label="[^"]*Tổng tiền[^"]*"/);
});


test("a document without a result does not claim to have a saved draft", async () => {
  const pending = {...doc("A",1),head:null,head_revision_id:null};
  const app = await harness({document:async()=>pending,listDocuments:async()=>({items:[]})});
  await app.openDocument("A");
  assert.doesNotMatch(app.root.innerHTML, /data-save-state/);
});

test("an approved revision uses a neutral saved status", async () => {
  const approved=doc("A",1);approved.head.state="APPROVED";
  const app=await harness({document:async()=>approved,listDocuments:async()=>({items:[]})});
  await app.openDocument("A");
  assert.equal(app.root.innerHTML.match(/data-save-state[^>]*>([^<]*)</)?.[1],"Đã lưu");
});

test("HTTP compute identifies service mode without claiming provider readiness", async () => {
  const app = await harness({mode: "http", document: async () => doc("A", 1), listDocuments: async () => ({items: []})});
  await app.openDocument("A");
  assert.match(app.root.innerHTML, /Dịch vụ AI · xử lý trực tuyến/);
  assert.doesNotMatch(app.root.innerHTML, /Chế độ xử lý chưa xác định|kết quả giả lập/);
});

test("the document library keeps its disclosure state across refreshes", async () => {
  const app = await harness({ listDocuments: async () => ({items: []}) });
  const library = {open: true};
  app.controls["[data-library]"] = library;
  await app.emit("toggle", library);
  await app.refreshDocuments();
  assert.equal(app.state.libraryOpen, true);
  assert.match(app.root.innerHTML, /<details[^>]*data-library[^>]*\sopen/);
  library.open = false;
  await app.emit("toggle", library);
  app.render();
  assert.doesNotMatch(app.root.innerHTML, /<details[^>]*data-library[^>]*\sopen/);
});

test("a detached library toggle cannot override the current disclosure", async () => {
  const app = await harness({ listDocuments: async () => ({items: []}) });
  app.state.libraryOpen = false;
  app.controls["[data-library]"] = {open: false};
  await app.emit("toggle", {open: true});
  assert.equal(app.state.libraryOpen, false);
});

test("opening a document closes the library and places review before the source", async () => {
  const app = await harness({ document: async () => doc("A", 1), listDocuments: async () => ({items: []}) });
  app.state.libraryOpen = true;
  await app.openDocument("A");
  assert.equal(app.state.libraryOpen, false);
  const html = app.root.innerHTML;
  assert.ok(html.indexOf('class="review-side"') < html.indexOf('class="viewer-side"'));
  assert.match(html, /<h1[^>]*>A\.png<\/h1>/);
});

test("cancelled navigation keeps the open library and unsaved review", async () => {
  const app = await harness({ document: async id => doc(id, 1), listDocuments: async () => ({items: []}), confirm: () => false });
  await app.openDocument("A");
  app.state.payload.total_amount = "250";
  app.state.libraryOpen = true;
  await app.openDocument("B");
  assert.equal(app.state.selectedId, "A");
  assert.equal(app.state.libraryOpen, true);
  assert.equal(app.state.payload.total_amount, "250");
});


function viewerFixture(app) {
  const classes = new Set();
  const frame = { style: { width: "", height: "" }, classList: {
    remove: name => classes.delete(name),
    toggle: (name, enabled) => enabled ? classes.add(name) : classes.delete(name),
  }, querySelector: () => image };
  const image = { complete: true, clientWidth: 200, clientHeight: 400,
    getBoundingClientRect: () => ({ left: 100, top: 100,
      width: classes.has("is-zoomed") ? parseFloat(frame.style.width) : 200,
      height: classes.has("is-zoomed") ? parseFloat(frame.style.height) : 400 }) };
  const stage = { clientHeight: 500, scrollLeft: 0, scrollTop: 0,
    querySelector: () => image, getBoundingClientRect: () => ({left: 0, top: 0, width: 500, height: 500}) };
  app.controls[".image-frame"] = frame;
  app.controls[".image-stage"] = stage;
  app.controls["[data-image-zoom]"] = { textContent: "" };
  app.controls['[data-action="image-fit"]'] = { disabled: true };
  return { image, frame, stage };
}

function wheel(stage, overrides = {}) {
  return { target: { closest: () => stage }, ctrlKey: true, cancelable: true,
    deltaY: -120, deltaMode: 0, clientX: 200, clientY: 250, prevented: false,
    preventDefault() { this.prevented = true; }, ...overrides };
}

test("Ctrl wheel zooms only the image without rendering or editing the review", async () => {
  const app = await harness({ document: async () => doc("zoom", 1) });
  await app.openDocument("zoom"); const { frame, stage } = viewerFixture(app);
  const html = app.root.innerHTML, payload = JSON.stringify(app.state.payload);
  const event = wheel(stage); app.handleImageWheel(event);
  assert.equal(event.prevented, true);
  assert.ok(parseFloat(frame.style.width) > 200);
  assert.equal(app.root.innerHTML, html);
  assert.equal(JSON.stringify(app.state.payload), payload);
  assert.equal(app.state.changedPaths.size, 0);
});

test("ordinary scroll, outside Ctrl wheel and uncancellable events retain native behavior", async () => {
  const app = await harness(); const { frame, stage } = viewerFixture(app);
  for (const event of [wheel(stage, {ctrlKey: false}), wheel(null), wheel(stage, {cancelable: false})]) {
    app.handleImageWheel(event); assert.equal(event.prevented, false);
  }
  assert.equal(frame.style.width, "");
});

test("image zoom is bounded, resettable and survives a routine render", async () => {
  const app = await harness({ document: async () => doc("zoom", 1) });
  await app.openDocument("zoom"); const { frame } = viewerFixture(app);
  app.setImageZoom(100); assert.equal(parseFloat(frame.style.width), 1200);
  assert.equal(app.controls["[data-image-zoom]"].textContent, "600%");
  app.render(); assert.equal(parseFloat(frame.style.width), 1200);
  app.setImageZoom(0); assert.equal(parseFloat(frame.style.width), 200);
  assert.equal(app.controls["[data-image-zoom]"].textContent, "100%");
  assert.equal(app.controls['[data-action="image-fit"]'].disabled, true);
});

test("wheel line units match pixel units and a different image resets zoom", async () => {
  const app = await harness({ document: async id => doc(id, 1) });
  await app.openDocument("A"); const { frame, stage } = viewerFixture(app);
  app.handleImageWheel(wheel(stage, {deltaY: -1, deltaMode: 1})); const width = frame.style.width;
  app.setImageZoom(1);
  app.handleImageWheel(wheel(stage, {deltaY: -16})); assert.equal(frame.style.width, width);
  await app.openDocument("B"); assert.equal(app.controls["[data-image-zoom]"].textContent, "100%");
});

function warningDoc(version, warnings = 6, extra = []) {
  const current = doc("A", version);
  current.head.issues = [...Array.from({ length: warnings }, (_, i) => ({
    id: `v${version}-w${i + 1}`, severity: "warning", code: "CHECK", message: `Cảnh báo ${i + 1}`,
  })), ...extra];
  return current;
}

const warningIds = (version, count = 6) => Array.from({ length: count }, (_, i) => `v${version}-w${i + 1}`);

function reviewFixture(app) {
  const view = { writes: 0 };
  let html = app.root.innerHTML;
  Object.defineProperty(app.root, "innerHTML", {
    get: () => html, set(value) { html = value; view.writes++; },
  });
  view.reviewed = app.controls["[data-reviewed]"] = {
    checked: false, matches: s => s === "[data-reviewed]" || s === "input, textarea, select",
  };
  view.scroll = app.controls[".review-scroll"] = { scrollTop: 120 };
  view.gates = app.controls["[data-review-gates]"] = { innerHTML: "" };
  view.approve = app.controls['[data-action="approve"]'];
  app.root.contains = element => element === view.reviewed;
  view.toggle = (box, checked) => {
    app.document.activeElement = box;
    box.checked = checked;
    return app.emit("change", box);
  };
  return view;
}

async function openWarnings(current, routes = {}) {
  const app = await harness({
    document: async () => current, listDocuments: async () => ({ items: [current] }), ...routes,
  });
  await app.openDocument("A");
  return { app, view: reviewFixture(app) };
}

test("one review checkbox confirms warnings in place without the old checklist", async () => {
  const { app, view } = await openWarnings(warningDoc(1, 15));
  assert.doesNotMatch(app.root.innerHTML, /data-ack=|Điểm cần đối chiếu|Chọn ô trên|Cảnh báo 15/);
  assert.equal(app.root.innerHTML.match(/data-reviewed/g).length, 1);
  await view.toggle(view.reviewed, true);
  assert.equal(view.approve.disabled, false);
  await view.toggle(view.reviewed, false);
  assert.equal(app.state.reviewed, false);
  assert.equal(view.approve.disabled, true);
  assert.equal(view.writes, 0);
  assert.equal(view.scroll.scrollTop, 120);
  assert.equal(app.document.activeElement, view.reviewed);
});

for (const [gate, setup] of [
  ["a blocker", null],
  ["an unsaved edit", app => app.state.changedPaths.add("/total_amount")],
  ["a newer remote revision", app => { app.state.remoteDocument = warningDoc(2); }],
  ["a running request", app => { app.state.busy = true; }],
]) {
  test(`the final review box cannot bypass ${gate}`, async () => {
    let calls = 0;
    const { app, view } = await openWarnings(
      warningDoc(1, 2, setup ? [] : [{ id: "block", severity: "blocking", code: "BLOCK", message: "Chặn" }]),
      { approve: async () => { calls++; return doc("A", 2); } });
    setup?.(app);
    await view.toggle(view.reviewed, true);
    if (!setup) assert.match(app.root.innerHTML, /Chặn/);
    assert.equal(view.approve.disabled, true);
    await app.approve();
    assert.equal(calls, 0);
  });
}

test("approve requires explicit confirmation and sends exactly the current warnings", async () => {
  const sent = [];
  const { app, view } = await openWarnings(warningDoc(1), {
    approve: async (_id, body) => { sent.push(body); return doc("A", 2); },
  });

  await app.approve();
  assert.equal(sent.length, 0, "acknowledging warnings is not a confirmed review");
  await view.toggle(view.reviewed, true);
  assert.equal(sent.length, 0, "confirming must not approve by itself");
  await app.approve();
  assert.equal(sent.length, 1);
  assert.deepEqual(Array.from(sent[0].acknowledged_issue_ids), warningIds(1));
  assert.equal(sent[0].confirmed_review, true);
  assert.equal(sent[0].revision_id, "A-r1");
  assert.equal(app.state.reviewed, false);
});

test("autosave under a focused checkbox drops stale confirmation", async () => {
  const { app, view } = await openWarnings(warningDoc(1), { save: async () => warningDoc(2, 3) });
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  await view.toggle(view.reviewed, true);
  assert.equal(view.approve.disabled, true, "an unsaved edit still blocks approval");
  await app.advance(700);
  assert.equal(app.state.editorBase.version, 2);
  assert.equal(app.state.reviewed, false);
  assert.equal(view.reviewed.checked, false);
  assert.equal(view.approve.disabled, true);
  await view.toggle(view.reviewed, true);
  assert.equal(app.state.document.head.issues.length, 3);
  assert.equal(view.approve.disabled, false);
  assert.equal(view.writes, 0);
});

test("an older autosave response cannot carry confirmation onto its new revision", async () => {
  const first = deferred();
  const { app, view } = await openWarnings(warningDoc(1), { save: () => first.promise });
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "200" });
  await app.advance(700);
  await view.toggle(view.reviewed, true);
  app.updateBoundValue({ dataset: { scalar: "total_amount" }, value: "300" });
  first.resolve(warningDoc(2));
  await new Promise(setImmediate);
  assert.equal(app.state.document.head.id, "A-r2");
  assert.equal(app.state.payload.total_amount, "300");
  assert.equal(app.state.reviewed, false);
  assert.equal(view.reviewed.checked, false);
  assert.equal(view.approve.disabled, true);
});

test("each approved revision starts a native download and offers only its own retry link", async () => {
  const revs = [1, 2].map(i => ({ ...doc("A", i).head, approved_at: "2026-10-24T00:00:00Z" }));
  const app = await harness({
    document: async id => doc(id, 2),
    revisions: async id => ({ items: id === "A" ? revs : [] }),
    createExport: async (id, rev) => ({ id: "file-" + rev, revision_id: rev, document_id: id }),
  });
  await app.openDocument("A");
  for (const rev of revs) {
    await app.emit("change", { value: rev.id, matches: s => s === "[data-export-revision]" });
    await app.exportRevision();
    app.render({ passive: true });
    assert.equal(app.controls.downloads.at(-1), "/api/v1/exports/file-" + rev.id + "/download");
    assert.match(app.root.innerHTML, /Tải lại JSON/);
  }
  assert.equal(app.controls.downloads.length, 2);
  assert.doesNotMatch(app.root.innerHTML, /file-A-r1/);
  await app.openDocument("B");
  assert.doesNotMatch(app.root.innerHTML, /Tải lại JSON/);
});

test("an export for a different revision never starts a download", async () => {
  const current = doc("A", 2);
  current.head.approved_at = "2026-10-24T00:00:00Z";
  const app = await harness({
    document: async () => current,
    revisions: async () => ({ items: [current.head] }),
    createExport: async () => ({ id: "wrong", document_id: "A", revision_id: "A-r1" }),
  });
  await app.openDocument("A");
  await app.exportRevision();
  assert.equal(app.controls.downloads.length, 0);
  assert.doesNotMatch(app.root.innerHTML, /Tải lại JSON/);
  assert.equal(app.state.message.kind, "error");
});

test("active job polling updates progress text in place and still redraws on completion", async () => {
  let current = doc("A", 1);
  current.job = { id: "job-12345", state: "QUEUED", stage: "WAITING", attempts: 0 };
  let polled = { ...current.job, state: "RUNNING", stage: "OCR", attempts: 1 };
  const app = await harness({
    document: async () => current, request: async () => polled,
    listDocuments: async () => ({ items: [current] }),
  });
  await app.openDocument("A");
  assert.match(app.root.innerHTML, /data-job-label>Đang chờ xử lý</);
  const label = app.controls["[data-job-label]"] = { textContent: "Đang chờ xử lý" };
  const detail = app.controls["[data-job-detail]"] = { textContent: "" };
  const view = reviewFixture(app);
  await app.pollJob();
  assert.equal(view.writes, 0, "replacing the root restarts the progress animation");
  assert.equal(label.textContent, "Đang xử lý chứng từ");
  assert.equal(detail.textContent, "Mã tác vụ job-1234 · Giai đoạn: OCR · Lần thử 1");
  assert.equal(app.state.document.job.state, "RUNNING");
  polled = { ...polled, state: "SUCCEEDED" };
  current = { ...doc("A", 1), job: polled };
  await app.pollJob();
  assert.ok(view.writes > 0);
  assert.doesNotMatch(app.root.innerHTML, /class="job-progress"/);
});

test("list refresh redraws job status without restarting the same job's animations", async () => {
  const withJob = job => ({ ...doc("A", 1), job });
  const job = { id: "job-12345", state: "QUEUED", stage: "WAITING", attempts: 0 };
  let listed = withJob(job);
  const app = await harness({
    document: async () => withJob(job), listDocuments: async () => ({ items: [listed] }),
  });
  await app.openDocument("A");
  const view = reviewFixture(app);
  // Like the browser: each root replacement cancels the old animations and starts new ones at 0.
  let animations = [], drawn = -1;
  Object.defineProperty(app.controls, ".job-progress", { get() {
    if (drawn !== view.writes) {
      for (const old of animations) old.currentTime = null;
      animations = ["spin", "progress"].map(animationName => ({ animationName, currentTime: 0 }));
      drawn = view.writes;
    }
    const jobId = /data-job-id="([^"]+)"/.exec(app.root.innerHTML)?.[1];
    return jobId ? { dataset: { jobId }, getAnimations: () => animations } : null;
  } });
  const times = () => {
    assert.ok(app.controls[".job-progress"], "the active job is shown");
    return animations.map(animation => animation.currentTime);
  };
  times();
  animations[0].currentTime = 300;
  animations[1].currentTime = 900;

  listed = withJob({ ...job, state: "RUNNING", stage: "OCR", attempts: 1 });
  await app.refreshDocuments();
  assert.equal(view.writes, 1, "the list still redraws");
  assert.match(app.root.innerHTML, /data-job-label>Đang xử lý chứng từ</);
  assert.match(app.root.innerHTML, /Giai đoạn: OCR · Lần thử 1/);
  assert.deepEqual(times(), [300, 900]);

  listed = withJob({ ...job, id: "job-67890" });
  await app.refreshDocuments();
  assert.deepEqual(times(), [0, 0], "a different job starts its own animation");

  listed = withJob({ ...job, id: "job-67890", state: "SUCCEEDED" });
  await app.refreshDocuments();
  assert.doesNotMatch(app.root.innerHTML, /class="job-progress"/);
});
