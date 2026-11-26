async function loadJobs() {
  const container = document.getElementById("jobs-table");
  if (!container) return;
  try {
    const data = await fetch("/v1/jobs?limit=200").then((response) => response.json());
    if (!data.jobs.length) {
      container.innerHTML = '<div class="empty-state">No OCR jobs have been submitted.</div>';
      return;
    }
    container.innerHTML = `
      <table>
        <thead><tr><th>Document</th><th>Status</th><th>Engine</th><th>Submitted</th><th>Actions</th></tr></thead>
        <tbody>${data.jobs.map((job) => `
          <tr>
            <td><strong>${escapeText(job.filename)}</strong><br><small>${escapeText(job.job_id)}</small></td>
            <td><span class="status-badge ${escapeText(job.status)}">${escapeText(job.status)}</span>
              ${job.status === "PROCESSING" ? `<br><small>${job.progress}%</small>` : ""}
            </td>
            <td>${escapeText(job.engine)}</td>
            <td>${new Date(job.created_at).toLocaleString()}</td>
            <td>
              ${job.status === "COMPLETED" ? `<a class="button secondary" href="/results/${encodeURIComponent(job.job_id)}">View</a>` : ""}
              ${job.status === "COMPLETED" ? `<a class="button secondary" href="/v1/jobs/${encodeURIComponent(job.job_id)}/download?format=${encodeURIComponent(job.output_format || "json")}">Download</a>` : ""}
              ${["QUEUED", "PROCESSING"].includes(job.status) ? `<button class="button secondary cancel-job" type="button" data-job-id="${escapeText(job.job_id)}">Cancel</button>` : ""}
              <button class="button secondary delete-job" type="button" data-job-id="${escapeText(job.job_id)}" ${["QUEUED", "PROCESSING"].includes(job.status) ? "disabled" : ""}>Delete</button>
            </td>
          </tr>`).join("")}</tbody>
      </table>`;
  } catch (error) {
    container.innerHTML = '<div class="empty-state">Job history could not be loaded.</div>';
  }
}

document.addEventListener("click", async (event) => {
  const cancelButton = event.target.closest(".cancel-job");
  if (cancelButton) {
    const response = await fetch(`/v1/jobs/${encodeURIComponent(cancelButton.dataset.jobId)}/cancel`, {
      method: "POST",
    });
    if (response.ok) {
      notify("Cancellation requested", "success");
      loadJobs();
    } else {
      notify("Job could not be cancelled", "error");
    }
    return;
  }
  const button = event.target.closest(".delete-job");
  if (!button) return;
  if (!window.confirm("Delete this OCR job and its associated files?")) return;
  const response = await fetch(`/v1/jobs/${encodeURIComponent(button.dataset.jobId)}`, {
    method: "DELETE",
  });
  if (response.status === 204) {
    notify("Job deleted", "success");
    loadJobs();
  } else {
    notify("Job could not be deleted", "error");
  }
});

document.addEventListener("DOMContentLoaded", () => {
  loadJobs();
  setInterval(loadJobs, 3000);
  const refresh = document.getElementById("refresh-jobs");
  if (refresh) refresh.addEventListener("click", loadJobs);
});
