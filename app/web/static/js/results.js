const pageState = { result: null, pageIndex: 0 };
let currentJobId = null;

async function loadResult() {
  const card = document.querySelector("[data-job-id]");
  if (!card) return;
  const jobId = card.dataset.jobId;
  currentJobId = jobId;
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
        status.textContent = `Status: ${job.status} · ${job.progress || 0}%`;
        document.getElementById("cancel-job").hidden = false;
        setTimeout(loadResult, 1500);
      } else {
        document.getElementById("cancel-job").hidden = true;
      }
      viewer.textContent = job.error_code
        ? `Processing did not complete (${job.error_code}).`
        : "Result is not available yet.";
      return;
    }
    document.getElementById("cancel-job").hidden = true;
    const result = await fetch(`/v1/jobs/${encodeURIComponent(jobId)}/result`).then((response) => {
      if (!response.ok) throw new Error("Result could not be loaded");
      return response.json();
    });
    pageState.result = result;
    renderThumbnails();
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
  const image = document.getElementById("source-preview");
  const sourceLabel = document.getElementById("source-page-label");
  const jobId = currentJobId;
  sourceLabel.textContent = `Page ${page.page_number}`;
  image.onload = drawBoundingBoxes;
  image.src = `/v1/jobs/${encodeURIComponent(jobId)}/source?page=${page.page_number}&scale=1`;
  drawBoundingBoxes();
  renderPageNavigation();
  const averageConfidence = page.blocks
    .map((block) => block.confidence)
    .filter((value) => value !== null && value !== undefined);
  if (averageConfidence.length) {
    const average = averageConfidence.reduce((sum, value) => sum + value, 0) / averageConfidence.length;
    viewer.insertAdjacentHTML("beforeend", `<div class="page-meta">Average confidence: ${(average * 100).toFixed(1)}%</div>`);
  }
}

function drawBoundingBoxes() {
  const page = pageState.result?.pages?.[pageState.pageIndex];
  const image = document.getElementById("source-preview");
  const overlay = document.getElementById("bbox-overlay");
  if (!page || !image || !overlay || !image.naturalWidth) return;
  const viewWidth = page.width || image.naturalWidth;
  const viewHeight = page.height || image.naturalHeight;
  const scale = page.method === "ocr" && pageState.result.processing.render_dpi
    ? 72 / pageState.result.processing.render_dpi
    : 1;
  overlay.setAttribute("viewBox", `0 0 ${viewWidth} ${viewHeight}`);
  overlay.setAttribute("width", `${image.clientWidth}`);
  overlay.setAttribute("height", `${image.clientHeight}`);
  overlay.style.left = `${image.offsetLeft}px`;
  overlay.style.width = `${image.clientWidth}px`;
  overlay.style.height = `${image.clientHeight}px`;
  overlay.replaceChildren();
  for (const block of page.blocks || []) {
    const box = block.bounding_box;
    if (!box) continue;
    const rectangle = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    rectangle.setAttribute("x", String(box.x * scale));
    rectangle.setAttribute("y", String(box.y * scale));
    rectangle.setAttribute("width", String(box.width * scale));
    rectangle.setAttribute("height", String(box.height * scale));
    overlay.append(rectangle);
  }
}

function renderThumbnails() {
  const container = document.getElementById("page-thumbnails");
  const pages = pageState.result?.pages || [];
  if (!container) return;
  container.innerHTML = pages.map((page, index) => `
    <button class="page-thumb ${index === pageState.pageIndex ? "active" : ""}" type="button" data-page-index="${index}" aria-label="View page ${page.page_number}">
      <img loading="lazy" src="/v1/jobs/${encodeURIComponent(currentJobId)}/source?page=${page.page_number}&scale=0.25" alt="">
      <span>Page ${page.page_number}</span>
    </button>`).join("");
}

document.addEventListener("click", (event) => {
  const pageButton = event.target.closest("[data-page-index]");
  if (pageButton) {
    renderPage(Number(pageButton.dataset.pageIndex));
    renderThumbnails();
  }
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
  document.getElementById("cancel-job")?.addEventListener("click", async () => {
    const response = await fetch(`/v1/jobs/${encodeURIComponent(currentJobId)}/cancel`, {
      method: "POST",
    });
    if (response.ok) {
      notify("Cancellation requested");
      loadResult();
    } else {
      notify("Could not cancel this job", "error");
    }
  });
  window.addEventListener("resize", drawBoundingBoxes);
});
