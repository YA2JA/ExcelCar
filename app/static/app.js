// Interface de la phase d'entraînement (vanilla JS, aucune dépendance).

const API = "/api/training";

// ---------------------------------------------------------------------------
// Utilitaires
// ---------------------------------------------------------------------------
async function api(path, options = {}) {
  const res = await fetch(API + path, options);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(data?.detail || `Erreur ${res.status}`);
  }
  return data;
}

function toast(message, type = "ok") {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.className = "toast " + type;
  el.hidden = false;
  clearTimeout(el._timer);
  el._timer = setTimeout(() => (el.hidden = true), 4000);
}

function esc(str) {
  return String(str).replace(/[&<>"]/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]
  ));
}

// ---------------------------------------------------------------------------
// Caméras
// ---------------------------------------------------------------------------
async function loadCameras() {
  const select = document.getElementById("camera-select");
  const hint = document.getElementById("camera-hint");
  hint.textContent = "Détection…";
  hint.className = "result";
  try {
    const cams = await api("/cameras");
    if (cams.length === 0) {
      select.innerHTML = '<option value="0">Aucune caméra détectée</option>';
      hint.textContent = "Aucune caméra trouvée.";
      hint.className = "result warn";
      return;
    }
    select.innerHTML = cams
      .map((c) => `<option value="${c.index}">${esc(c.name)}</option>`)
      .join("");
    hint.textContent = `${cams.length} caméra(s) détectée(s).`;
    hint.className = "result";
  } catch (err) {
    select.innerHTML = '<option value="0">Caméra 0</option>';
    hint.textContent = "Erreur de détection.";
    hint.className = "result err";
    toast(err.message, "err");
  }
}

// ---------------------------------------------------------------------------
// Rendu des projets
// ---------------------------------------------------------------------------
async function loadProjects() {
  const list = document.getElementById("project-list");
  list.innerHTML = '<p class="empty">Chargement…</p>';
  try {
    const names = await api("/projects");
    if (names.length === 0) {
      list.innerHTML = '<p class="empty">Aucun projet. Créez-en un ci-dessus.</p>';
      return;
    }
    const infos = await Promise.all(names.map((n) => api("/projects/" + encodeURIComponent(n))));
    list.innerHTML = infos.map(cardHTML).join("");
    infos.forEach(bindCard);
  } catch (err) {
    list.innerHTML = '<p class="empty">Impossible de charger les projets.</p>';
    toast(err.message, "err");
  }
}

function cardHTML(p) {
  return `
  <div class="project" data-project="${esc(p.name)}">
    <div class="project-head">
      <h3>${esc(p.name)}</h3>
      <span class="meta">${p.frame_count} frames · ${p.label_count} labels${p.has_video ? " · vidéo" : ""}</span>
    </div>

    <div class="step">
      <span class="label">1. Enregistrer</span>
      <button data-action="record-start">▶ Démarrer</button>
      <button data-action="record-stop">■ Arrêter</button>
      <span class="result" data-role="record-status"></span>
    </div>

    <div class="step">
      <span class="label">2. Extraire les frames</span>
      <input class="field" type="number" min="1" value="12" data-role="interval" title="1 frame sur N" />
      <button data-action="extract">Extraire</button>
      <span class="result" data-role="extract-result"></span>
    </div>

    <div class="step">
      <span class="label">3. Annoter (Make-Sense)</span>
      <span class="desc">Annotez les images de <code>frames/</code> dans Make-Sense, puis importez le zip exporté.</span>
      <input type="file" accept=".zip" data-role="labels-file" />
      <button data-action="import-labels">Importer les annotations</button>
      <span class="result" data-role="labels-result"></span>
    </div>

    <div class="step">
      <span class="label">4. Dataset</span>
      <button data-action="build">Construire (train/val)</button>
      <button data-action="export">Exporter pour Colab</button>
      <span class="result" data-role="dataset-result"></span>
    </div>

    <div class="step">
      <span class="label">5. Modèle entraîné</span>
      <input type="file" accept=".pt,.onnx" data-role="model-file" />
      <button data-action="import-model">Importer</button>
      <span class="result" data-role="model-result"></span>
    </div>

    <div class="step">
      <span class="label">6. Auto-annotation</span>
      <input class="field" type="number" min="1" value="12" data-role="auto-interval" title="1 frame sur N" />
      <input class="field" type="number" min="0" max="1" step="0.05" value="0.35" data-role="auto-conf" title="Confiance" />
      <button data-action="autolabel">Lancer</button>
      <span class="result" data-role="autolabel-result"></span>
    </div>

    <div class="step">
      <span class="label">Supprimer</span>
      <button class="danger" data-action="delete">Supprimer le projet</button>
    </div>
  </div>`;
}

function bindCard(p) {
  const root = document.querySelector(`.project[data-project="${CSS.escape(p.name)}"]`);
  if (!root) return;

  root.querySelectorAll("button[data-action]").forEach((btn) => {
    btn.addEventListener("click", () => handleAction(p.name, btn.dataset.action, root));
  });
}

// ---------------------------------------------------------------------------
// Actions
// ---------------------------------------------------------------------------
async function handleAction(name, action, root) {
  const set = (role, msg, cls = "") => {
    const el = root.querySelector(`[data-role="${role}"]`);
    el.textContent = msg;
    el.className = "result " + cls;
  };
  const id = encodeURIComponent(name);

  try {
    switch (action) {
      case "record-start":
        set("record-status", "Enregistrement…");
        await api(`/projects/${id}/record/start`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            camera_index: Number(document.getElementById("camera-select").value || 0),
            fps: 24,
          }),
        });
        set("record-status", "● En cours", "warn");
        break;

      case "record-stop":
        await api(`/projects/${id}/record/stop`, { method: "POST" });
        set("record-status", "Enregistré dans raw/video.mp4");
        break;

      case "extract": {
        const interval = root.querySelector('[data-role="interval"]').value || 12;
        set("extract-result", "Extraction…");
        const r = await api(`/projects/${id}/frames`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ interval: Number(interval), dedup_threshold: 0.02 }),
        });
        set("extract-result", `${r.extracted} frames extraites (${r.skipped_duplicates} doublons ignorés)`);
        break;
      }

      case "import-labels": {
        const file = root.querySelector('[data-role="labels-file"]').files[0];
        if (!file) { toast("Sélectionnez le zip Make-Sense.", "err"); return; }
        set("labels-result", "Import…");
        const fd = new FormData();
        fd.append("file", file);
        const r = await api(`/projects/${id}/labels/import`, { method: "POST", body: fd });
        set("labels-result", `${r.imported} labels importés (${r.classes_found.join(", ")})`);
        break;
      }

      case "build": {
        set("dataset-result", "Construction…");
        const r = await api(`/projects/${id}/dataset/build`, { method: "POST" });
        set("dataset-result", `train ${r.train_count} · val ${r.val_count}`);
        break;
      }

      case "export":
        window.location = `${API}/projects/${id}/dataset/export`;
        break;

      case "import-model": {
        const file = root.querySelector('[data-role="model-file"]').files[0];
        if (!file) { toast("Sélectionnez un .pt/.onnx.", "err"); return; }
        set("model-result", "Import…");
        const fd = new FormData();
        fd.append("file", file);
        const r = await api(`/projects/${id}/model/import`, { method: "POST", body: fd });
        set("model-result", `Modèle ${r.model} importé`);
        break;
      }

      case "autolabel": {
        const interval = root.querySelector('[data-role="auto-interval"]').value || 12;
        const conf = root.querySelector('[data-role="auto-conf"]').value || 0.35;
        set("autolabel-result", "Auto-annotation… (peut prendre du temps)");
        const r = await api(`/projects/${id}/autolabel`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ interval: Number(interval), conf: Number(conf) }),
        });
        set("autolabel-result", `${r.annotated_frames} frames annotées → relire dans Make-Sense`);
        break;
      }

      case "delete":
        if (!confirm(`Supprimer le projet « ${name} » et toutes ses données ?`)) return;
        await api(`/projects/${id}`, { method: "DELETE" });
        toast("Projet supprimé.");
        loadProjects();
        break;
    }
  } catch (err) {
    toast(err.message, "err");
    // Remet le dernier message d'erreur dans la zone concernée.
    const role = {
      "record-start": "record-status", "record-stop": "record-status",
      extract: "extract-result", "import-labels": "labels-result",
      build: "dataset-result", "import-model": "model-result",
      autolabel: "autolabel-result",
    }[action];
    if (role) set(role, err.message, "err");
  }
}

// ---------------------------------------------------------------------------
// Démarrage
// ---------------------------------------------------------------------------
document.getElementById("create-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("project-name");
  try {
    await api("/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: input.value }),
    });
    input.value = "";
    toast("Projet créé.");
    loadProjects();
  } catch (err) {
    toast(err.message, "err");
  }
});

document.getElementById("refresh").addEventListener("click", loadProjects);
document.getElementById("camera-refresh").addEventListener("click", loadCameras);
loadCameras();
loadProjects();
