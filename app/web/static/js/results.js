const pageState = { result: null, pageIndex: 0 };

async function loadResult() {
  const card = document.querySelector("[data-job-id]");
  if (!card) return;
  const jobId = card.dataset.jobId;
  const status = document.getElementById("result-status");
  const viewer = document.getElementById("result-viewer");
  try {
    const job = await fetch(`/v1/jobs/${encodeURIComponent(jobId)}`).then((response) => {
      if (!response.ok) throw new Error("Job was not found");
      return response.json();
    });
    document.getElementById("result-filename").textContent =
      (job.filename || "OCR result").replace(/\.(pdf|png|jpe?g|tiff?|bmp)$/i, "");
    status.textContent = `Status: ${job.status}${job.error_code ? ` — ${job.error_code}` : ""}`;
    if (job.status !== "COMPLETED") {
      if (job.status === "QUEUED" || job.status === "PROCESSING") {
        setTimeout(loadResult, 1500);
      }
      viewer.innerHTML = '<div class="empty-state">Result is not available yet.</div>';
      return;
    }
    const result = await fetch(`/v1/jobs/${encodeURIComponent(jobId)}/result`).then((response) => {
      if (!response.ok) throw new Error("Result could not be loaded");
      return response.json();
    });
    pageState.result = result;
    renderPageNavigation();
    renderPage(0);
  } catch (error) {
    status.textContent = "Result unavailable";
    viewer.innerHTML = '<div class="empty-state">The result could not be loaded.</div>';
  }
}

function renderPageNavigation() {
  const pages = pageState.result?.pages || [];
  const navigation = document.getElementById("page-navigation");
  if (!navigation || pages.length < 2) {
    if (navigation) navigation.hidden = true;
    return;
  }
  navigation.hidden = false;
  navigation.innerHTML = pages.map((page, index) => `
    <button type="button" class="${index === pageState.pageIndex ? "active" : ""}" data-page-index="${index}">
      Page ${page.page_number}
    </button>`).join("");
}

function renderPage(index) {
  pageState.pageIndex = index;
  const page = pageState.result?.pages?.[index];
  if (!page) return;
  const viewer = document.getElementById("result-viewer");
  viewer.innerHTML = `
    <div class="page-meta">Page ${page.page_number} · ${escapeText(page.method)} · ${page.width || "—"} × ${page.height || "—"}</div>
    <div>${escapeText(page.text)}</div>`;
  renderPageNavigation();
  const averageConfidence = page.blocks
    .map((block) => block.confidence)
    .filter((value) => value !== null && value !== undefined);
  if (averageConfidence.length) {
    const average = averageConfidence.reduce((sum, value) => sum + value, 0) / averageConfidence.length;
    viewer.insertAdjacentHTML("beforeend", `<div class="page-meta">Average confidence: ${(average * 100).toFixed(1)}%</div>`);
  }
}

document.addEventListener("click", (event) => {
  const pageButton = event.target.closest("[data-page-index]");
  if (pageButton) renderPage(Number(pageButton.dataset.pageIndex));
});

document.addEventListener("DOMContentLoaded", () => {
  loadResult();
  document.getElementById("copy-text")?.addEventListener("click", async () => {
    const page = pageState.result?.pages?.[pageState.pageIndex];
    if (!page) return;
    await navigator.clipboard.writeText(page.text);
    notify("Page text copied");
  });
  document.getElementById("download-result")?.addEventListener("click", () => {
    const card = document.querySelector("[data-job-id]");
    const format = document.getElementById("download-format").value;
    window.location.href = `/v1/jobs/${encodeURIComponent(card.dataset.jobId)}/download?format=${encodeURIComponent(format)}`;
  });
});
