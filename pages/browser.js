(() => {
  const worker = new Worker("timeline-worker.js");
  const pending = new Map();
  let id = 0;
  let failure;
  const share = document.getElementById("share-discoveries");
  const status = document.getElementById("sharing-status");
  if (share) {
    const update = () => {
      status.textContent = share.checked ? "Sharing is on. Choose Load dates to share a subject." : "Sharing is off.";
    };
    share.addEventListener("change", update);
    update();
  }
  worker.onmessage = ({ data }) => {
    if (data.refresh) return window.dispatchEvent(new Event("timeline-update"));
    if (data.notice && share?.checked) status.textContent = data.notice;
    const job = pending.get(data.id);
    if (!job) return;
    job.finish(data);
  };
  worker.onerror = () => {
    failure = new Error("Could not start the timeline worker. Reload to retry.");
    for (const job of pending.values()) job.finish({ error: failure });
  };
  window.timelineRequest = (path, { body, signal } = {}) => new Promise((resolve, reject) => {
    if (failure) return reject(failure);
    const key = ++id;
    function finish({ error, result }) {
      pending.delete(key);
      signal?.removeEventListener("abort", abort);
      if (error) reject(error instanceof Error ? error : new Error(error));
      else resolve({ ok: result != null, status: result == null ? 404 : 200, json: async () => result });
    }
    function abort() {
      worker.postMessage({ cancel: key });
      finish({ error: signal.reason });
    }
    if (signal?.aborted) return reject(signal.reason);
    signal?.addEventListener("abort", abort, { once: true });
    pending.set(key, { finish });
    worker.postMessage({ id: key, path, q: body && JSON.parse(body).q, share: !!share?.checked });
  });
  document.addEventListener("visibilitychange", () => worker.postMessage({ hidden: document.hidden }));
  worker.postMessage({ hidden: document.hidden });
})();
