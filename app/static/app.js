const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** index).toFixed(index ? 1 : 0)} ${units[index]}`;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
  return data;
}

function renderJobs(jobs) {
  const container = $("#jobs");
  if (!jobs.length) {
    container.innerHTML = '<p class="empty">No jobs yet. Start one above.</p>';
    return;
  }

  container.innerHTML = jobs.map((job) => {
    const active = ["queued", "running"].includes(job.status);
    const target = job.options.max_pages || 1;
    const percent = active
      ? Math.min(95, Math.round((job.pages_visited / target) * 60) + (job.phase === "downloading" ? 30 : 0))
      : 100;
    const progress = job.status === "failed" ? 100 : percent;

    return `
      <article class="job">
        <div class="job-head">
          <div>
            <strong>${escapeHtml(job.start_url)}</strong>
            <div class="muted mono">${escapeHtml(job.id)} &middot; ${escapeHtml(job.created_at)}</div>
          </div>
          <span class="badge ${escapeHtml(job.status)}">${escapeHtml(job.status)}</span>
        </div>
        <div class="stats">
          <span>Phase: <b>${escapeHtml(job.phase || "-")}</b></span>
          <span>Pages: <b>${job.pages_visited}</b></span>
          <span>Files found: <b>${job.files_found}</b></span>
          <span>Downloaded: <b>${job.files_downloaded}</b></span>
          <span>Skipped: <b>${job.files_skipped}</b></span>
          <span>Errors: <b>${job.errors}</b></span>
          <span>Transferred: <b>${formatBytes(job.bytes_downloaded)}</b></span>
        </div>
        <div class="progress"><div style="width:${progress}%"></div></div>
        ${active ? `<p><button type="button" class="danger" data-cancel="${escapeHtml(job.id)}">Cancel</button></p>` : ""}
        <details>
          <summary>Activity log (${job.log.length})</summary>
          <pre>${escapeHtml(job.log.join("\n"))}</pre>
        </details>
      </article>`;
  }).join("");

  container.querySelectorAll("[data-cancel]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        await api(`/api/jobs/${button.dataset.cancel}/cancel`, { method: "POST" });
        refreshJobs();
      } catch (error) {
        alert(error.message);
      }
    });
  });
}

function renderFiles(files) {
  const container = $("#files");
  if (!files.length) {
    container.innerHTML = '<p class="empty">Nothing downloaded yet.</p>';
    return;
  }
  container.innerHTML = files.map((file) => `
    <div class="file-row">
      <span class="name">${escapeHtml(file.name)}</span>
      <span class="muted">${formatBytes(file.size)}</span>
      <button type="button" class="danger" data-delete="${escapeHtml(file.name)}">Delete</button>
    </div>`).join("");

  container.querySelectorAll("[data-delete]").forEach((button) => {
    button.addEventListener("click", async () => {
      if (!confirm(`Delete ${button.dataset.delete}?`)) return;
      try {
        await api(`/api/files/${encodeURIComponent(button.dataset.delete)}`, { method: "DELETE" });
        refreshFiles();
      } catch (error) {
        alert(error.message);
      }
    });
  });
}

async function refreshJobs() {
  try { renderJobs(await api("/api/jobs")); }
  catch (error) { console.error(error); }
}

async function refreshFiles() {
  try { renderFiles(await api("/api/files")); }
  catch (error) { console.error(error); }
}

$("#job-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = $("#form-msg");
  message.textContent = "Starting...";
  const payload = {
    url: $("#url").value,
    max_depth: Number($("#max_depth").value),
    max_pages: Number($("#max_pages").value),
    rate_limit: Number($("#rate_limit").value),
    extensions: $("#extensions").value,
    same_domain: $("#same_domain").checked,
    respect_robots: $("#respect_robots").checked,
    dry_run: $("#dry_run").checked,
    overwrite: $("#overwrite").checked,
  };
  try {
    await api("/api/jobs", { method: "POST", body: JSON.stringify(payload) });
    message.textContent = "Job queued.";
    refreshJobs();
  } catch (error) {
    message.textContent = error.message;
  }
});

$("#refresh-jobs").addEventListener("click", refreshJobs);
$("#refresh-files").addEventListener("click", refreshFiles);

refreshJobs();
refreshFiles();
setInterval(refreshJobs, 1500);
