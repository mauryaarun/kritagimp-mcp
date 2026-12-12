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
    const modeValue = document.querySelector('input[name="mode"]:checked').value;
    if (modeValue === "threejs") {
      await runThreeJob();
      return;
    }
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

/* ---------------- Three.js browser-native 3D mode ---------------- */
let THREE = null, OrbitControls = null;
const threeState = { ready: false, renderer: null, scene: null, camera: null, controls: null, group: null, buildSeconds: 0, prompt: "" };

let _buildSceneImpl = null;
async function loadBuilders() {
  if (!_buildSceneImpl) {
    const m = await import("./three_scenes.js");
    _buildSceneImpl = m.buildSceneForPrompt;
  }
}
function buildSceneForPrompt(prompt) {
  const t0 = performance.now();
  if (threeState.group) {
    threeState.scene.remove(threeState.group);
    threeState.group.traverse((o) => {
      o.geometry?.dispose();
      const mats = Array.isArray(o.material) ? o.material : [o.material];
      mats.forEach((m) => m?.dispose?.());
    });
  }
  const group = _buildSceneImpl(threeState.scene, prompt);
  threeState.scene.add(group);
  threeState.group = group;
  threeState.buildSeconds = (performance.now() - t0) / 1000;
  threeState.prompt = prompt;
  return threeState.buildSeconds;
}

async function captureThree() {
  await initThree();
  const t0 = performance.now();
  threeState.renderer.render(threeState.scene, threeState.camera);
  const renderSec = (performance.now() - t0) / 1000;
  const blob = await new Promise((r) => threeState.renderer.domElement.toBlob(r, "image/png"));
  const upT0 = performance.now();
  const form = new FormData();
  form.append("file", blob, "capture.png");
  const up = await fetch("/api/uploads", { method: "POST", body: form }).then((r) => r.json());
  const job = await fetch("/api/jobs/external", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      prompt: threeState.prompt || $("#prompt").value.trim(),
      mode: "threejs",
      image_path: up.path,
      steps: [
        { name: "build_3d_scene", status: "done", seconds: threeState.buildSeconds },
        { name: "render_preview", status: "done", seconds: renderSec },
        { name: "capture_and_upload", status: "done", seconds: (performance.now() - upT0) / 1000 },
      ],
    }),
  }).then(async (r) => {
    if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
    return r.json();
  });
  return job;
}

async function runThreeJob() {
  const panel = $("#three-panel");
  panel.hidden = false;
  $("#job-panel").hidden = false;
  await initThree();
  const prompt = $("#prompt").value.trim() || "an elephant in the forest";
  buildSceneForPrompt(prompt);
  renderSteps({ steps: [{ name: "build_3d_scene", status: "done", seconds: threeState.buildSeconds }] });
  const job = await captureThree();
  await pollJob(job.id);
}

document.querySelectorAll('input[name="mode"]').forEach((el) => {
  el.addEventListener("change", async () => {
    const v = document.querySelector('input[name="mode"]:checked')?.value;
    $("#three-panel").hidden = v !== "threejs";
    if (v === "threejs") {
      try {
        await initThree();
        buildSceneForPrompt($("#prompt").value.trim() || "an elephant in the forest");
      } catch (e) {
        showError(String(e.message || e));
      }
    }
  });
});
$("#three-rebuild")?.addEventListener("click", async () => {
  try {
    await initThree();
    buildSceneForPrompt($("#prompt").value.trim() || "an elephant in the forest");
    renderSteps({ steps: [{ name: "build_3d_scene", status: "done", seconds: threeState.buildSeconds }] });
  } catch (e) {
    showError(String(e.message || e));
  }
});
$("#three-capture")?.addEventListener("click", async () => {
  try {
    const job = await captureThree();
    await pollJob(job.id);
    loadGallery();
  } catch (e) {
    showError(String(e.message || e));
  }
});

const _params = new URLSearchParams(location.search);
if (_params.get("mode") === "threejs") {
  const radio = document.querySelector('input[name="mode"][value="threejs"]');
  if (radio) radio.checked = true;
  $("#three-panel").hidden = false;
  initThree()
    .then(() => buildSceneForPrompt(_params.get("prompt") || $("#prompt").value.trim() || "an elephant in the forest"))
    .then(() => {
      if (_params.get("autocapture") === "1") return captureThree().then((job) => pollJob(job.id));
      return undefined;
    })
    .catch((e) => showError(String(e.message || e)));
}
