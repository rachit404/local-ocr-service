const state = { files: [] };

function notify(message, kind = "success") {
  const region = document.getElementById("notification-region");
  if (!region) return;
  const item = document.createElement("div");
  item.className = `notification ${kind}`;
  item.textContent = message;
  region.append(item);
  setTimeout(() => item.remove(), 5000);
}

function escapeText(value) {
  const node = document.createElement("span");
  node.textContent = value ?? "";
  return node.innerHTML;
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

async function refreshService() {
  try {
    const health = await fetch("/health").then((response) => response.json());
    const engines = await fetch("/v1/engines").then((response) => response.json());
    document.querySelectorAll("#service-state").forEach((element) => {
      element.querySelector(".status-dot").className = "status-dot online";
      element.querySelector("strong").textContent = "Service online";
    });
    const details = document.getElementById("service-details");
    if (details) {
      details.innerHTML = `
        <div><dt>Status</dt><dd>Online</dd></div>
        <div><dt>API version</dt><dd>${escapeText(document.body.dataset.apiVersion || "0.1.0")}</dd></div>
        <div><dt>Available</dt><dd>${engines.engines.filter((engine) => engine.available).length}</dd></div>`;
    }
    const settingsDetails = document.getElementById("settings-details");
    if (settingsDetails) {
      settingsDetails.innerHTML = `
        <div><dt>Status</dt><dd>Online</dd></div>
        <div><dt>Binding</dt><dd>127.0.0.1</dd></div>
        <div><dt>API version</dt><dd>${escapeText(health.version)}</dd></div>
        <div><dt>Retention</dt><dd>Configured locally</dd></div>`;
    }
    const engineSelect = document.getElementById("engine-select");
    const engineList = document.getElementById("engine-list");
    if (engineSelect) {
      engineSelect.innerHTML = engines.engines
        .map((engine) => `<option value="${escapeText(engine.engine_id)}" ${engine.available ? "" : "disabled"}>${escapeText(engine.engine_id)}${engine.available ? "" : " — unavailable"}</option>`)
        .join("");
    }
    if (engineList) {
      engineList.innerHTML = engines.engines.map((engine) => `
        <div class="engine-row">
          <div><strong>${escapeText(engine.engine_id)}</strong><small>${escapeText(engine.model_version || "Model not reported")}</small></div>
          <span class="badge ${engine.available ? "available" : "unavailable"}">${engine.available ? "Available" : "Unavailable"}</span>
        </div>`).join("");
    }
  } catch (error) {
    document.querySelectorAll("#service-state").forEach((element) => {
      element.querySelector(".status-dot").className = "status-dot offline";
      element.querySelector("strong").textContent = "Service offline";
    });
  }
}

async function refreshRecentJobs() {
  const container = document.getElementById("recent-jobs");
  if (!container) return;
  try {
    const data = await fetch("/v1/jobs?limit=6").then((response) => response.json());
    if (!data.jobs.length) {
      container.innerHTML = '<div class="empty-state">No OCR jobs yet.</div>';
      return;
    }
    container.innerHTML = data.jobs.map((job) => `
      <div class="job-row">
        <div class="job-name"><strong>${escapeText(job.filename)}</strong><small>${escapeText(job.job_id)}</small></div>
        <span class="status-badge ${escapeText(job.status)}">${escapeText(job.status)}</span>
        <small>${escapeText(job.engine)} · ${new Date(job.created_at).toLocaleString()}</small>
        <div class="job-actions">${job.status === "COMPLETED" ? `<a href="/results/${encodeURIComponent(job.job_id)}">View</a>` : ""}</div>
      </div>`).join("");
  } catch (error) {
    container.innerHTML = '<div class="empty-state">Job history could not be loaded.</div>';
  }
}

function validateAndSetFiles(fileList) {
  const allowed = /\.(pdf|png|jpe?g|tiff?|bmp)$/i;
  const valid = [];
  for (const file of fileList) {
    if (!allowed.test(file.name)) {
      notify(`${file.name}: unsupported file type`, "error");
    } else if (file.size > 50 * 1024 * 1024) {
      notify(`${file.name}: file exceeds 50 MB`, "error");
    } else {
      valid.push(file);
    }
  }
  state.files = valid;
  renderSelectedFiles();
}

function renderSelectedFiles() {
  const container = document.getElementById("selected-files");
  const submit = document.getElementById("submit-button");
  if (!container) return;
  container.innerHTML = state.files.map((file) => `
    <div class="selected-file"><span>${escapeText(file.name)}</span><span>${formatBytes(file.size)}</span></div>`).join("");
  if (submit) submit.disabled = state.files.length === 0;
}

async function submitFiles(event) {
  event.preventDefault();
  if (!state.files.length) return;
  const form = event.currentTarget;
  const progress = document.getElementById("upload-progress");
  const progressBar = document.getElementById("progress-bar");
  const progressLabel = document.getElementById("progress-label");
  const submit = document.getElementById("submit-button");
  submit.disabled = true;
  progress.hidden = false;
  progressBar.style.width = "18%";
  progressLabel.textContent = state.files.length === 1 ? "Submitting document..." : "Submitting batch...";
  const data = new FormData();
  data.append("engine", document.getElementById("engine-select").value);
  data.append("language", document.getElementById("language-select").value);
  data.append("output_format", document.getElementById("output-format").value);
  let response;
  try {
    if (state.files.length === 1) {
      data.append("file", state.files[0]);
      response = await fetch("/v1/ocr", { method: "POST", body: data });
    } else {
      state.files.forEach((file) => data.append("files", file));
      response = await fetch("/v1/ocr/batch", { method: "POST", body: data });
    }
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.message || "OCR submission failed");
    progressBar.style.width = "100%";
    progressLabel.textContent = "Submission complete";
    if (payload.job_id) {
      notify("Document submitted successfully");
      window.location.href = `/results/${encodeURIComponent(payload.job_id)}`;
    } else if (payload.jobs && payload.jobs.length) {
      notify(`${payload.jobs.length} documents submitted`);
      window.location.href = "/jobs";
    }
  } catch (error) {
    progress.hidden = true;
    submit.disabled = false;
    notify(error.message, "error");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  refreshService();
  refreshRecentJobs();
  const dropZone = document.getElementById("drop-zone");
  const input = document.getElementById("file-input");
  const browse = document.getElementById("browse-button");
  if (browse) browse.addEventListener("click", () => input.click());
  if (dropZone) {
    dropZone.addEventListener("click", (event) => {
      if (event.target !== browse) input.click();
    });
    dropZone.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") input.click();
    });
    dropZone.addEventListener("dragover", (event) => {
      event.preventDefault();
    });
    dropZone.addEventListener("drop", (event) => {
      event.preventDefault();
      dropZone.classList.remove("dragover");
      validateAndSetFiles(event.dataTransfer.files);
    });
    ["dragenter", "dragover"].forEach((name) => dropZone.addEventListener(name, (event) => {
      event.preventDefault();
      dropZone.classList.add("dragover");
    }));
    ["dragleave", "drop"].forEach((name) => dropZone.addEventListener(name, () => {
      dropZone.classList.remove("dragover");
    }));
  }
  if (input) input.addEventListener("change", () => validateAndSetFiles(input.files));
  const form = document.getElementById("upload-form");
  if (form) form.addEventListener("submit", submitFiles);
});
