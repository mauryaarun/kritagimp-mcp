const $ = (sel) => document.querySelector(sel);

async function loadStatus() {
  const chips = $("#status-chips");
  try {
    const r = await fetch("/api/health").then((res) => res.json());
    const b = r.backends.backends || {};
    const chip = (label, d) =>
      `<span class="chip ${d && d.port_open ? "up" : ""}">${label}: ${d ? (d.port_open ? "up" : "down") + " · " + d.configured_mode + " · " + d.render_mode_default : "?"}</span>`;
    chips.innerHTML =
      chip("GIMP", b.gimp) + chip("Krita", b.krita) +
      `<span class="chip ${r.generator.configured ? "up" : ""}">Generator: ${r.generator.configured ? r.generator.model : "not configured"}</span>`;
  } catch (e) {
    chips.textContent = "backend status unavailable";
  }
}

async function loadGallery() {
  const gallery = $("#gallery");
  try {
    const { jobs } = await fetch("/api/jobs").then((res) => res.json());
    const done = jobs.filter((j) => j.status === "done" && j.image_url);
    gallery.innerHTML = done.length
      ? done.map((j) =>
          `<figure><img src="${j.image_url}?t=${Date.now()}" alt="${escapeHtml(j.prompt)}" loading="lazy">
           <figcaption>${escapeHtml(j.prompt)}<br><small>${j.mode} · ${j.updated_at}</small></figcaption></figure>`).join("")
      : "No jobs yet.";
  } catch {
    gallery.textContent = "Gallery unavailable.";
  }
}

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

document.getElementById("create-btn").addEventListener("click", startJob);

async function startJob() {
  const btn = $("#create-btn");
  btn.disabled = true;
  $("#job-panel").hidden = false;
  $("#job-error").hidden = true;
  $("#job-result").hidden = true;
  $("#job-steps").innerHTML = "";
  $("#progress-bar").style.width = "0%";
  try {
    let baseImage = $("#base-path").value.trim() || null;
    const file = $("#base-file").files[0];
    if (file) {
      const form = new FormData();
      form.append("file", file);
      const up = await fetch("/api/uploads", { method: "POST", body: form }).then((r) => r.json());
      baseImage = up.path;
    }
    const payload = {
      prompt: $("#prompt").value.trim(),
      mode: document.querySelector('input[name="mode"]:checked').value,
      base_image: baseImage,
      caption: $("#caption").value.trim() || null,
      frame: $("#frame").checked,
    };
    const job = await fetch("/api/jobs", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then(async (r) => {
      if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
      return r.json();
    });
    $("#job-title").textContent = `Job ${job.id} — ${job.mode}`;
    await pollJob(job.id);
  } catch (e) {
    showError(String(e.message || e));
  } finally {
    btn.disabled = false;
    loadStatus();
    loadGallery();
  }
}

async function pollJob(jobId) {
  for (;;) {
    const job = await fetch(`/api/jobs/${jobId}`).then((r) => r.json());
    renderSteps(job);
    if (job.status === "done") {
      const fig = $("#job-result");
      $("#result-img").src = `${job.image_url}?t=${Date.now()}`;
      $("#result-download").href = job.image_url;
      fig.hidden = false;
      return;
    }
    if (job.status === "error") {
      showError(job.error || "job failed");
      return;
    }
    await new Promise((r) => setTimeout(r, 800));
  }
}

function renderSteps(job) {
  const total = Math.max(job.steps.length, 1);
  const doneCount = job.steps.filter((s) => s.status === "done").length;
  $("#progress-bar").style.width = `${Math.round((doneCount / total) * 100)}%`;
  $("#job-steps").innerHTML = job.steps.map((s) => {
    const icon = s.status === "done" ? "✓" : s.status === "error" ? "✗" : "…";
    const time = s.seconds != null ? ` <small>(${s.seconds}s)</small>` : "";
    const note = s.note ? ` <small>— ${escapeHtml(s.note)}</small>` : "";
    return `<li class="step-${s.status}">${icon} ${escapeHtml(s.name)}${time}${note}</li>`;
  }).join("");
}

function showError(msg) {
  const el = $("#job-error");
  el.textContent = msg;
  el.hidden = false;
}

loadStatus();
loadGallery();
