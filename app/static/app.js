// Interface de la phase d'entraînement (vanilla JS, aucune dépendance).

const API = "/api/training";

// État des galeries par projet: Map(projectName -> { source: "frames", filter: "all", frames: [] })
const galleryState = new Map();

// État de la modale lightbox
const modalState = {
  project: null,
  source: "frames",
  frames: [],
  index: 0,
};

// Flux média JS pour le cadrage en direct
let jsWebcamStream = null;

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
// Caméras & Cadrage Direct en JavaScript (getUserMedia)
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

function initJsWebcam() {
  const toggleBtn = document.getElementById("camera-js-toggle");
  const closeBtn = document.getElementById("camera-js-close");
  const container = document.getElementById("camera-js-container");
  const video = document.getElementById("camera-js-video");
  const select = document.getElementById("camera-select");
  const hint = document.getElementById("camera-hint");

  if (!toggleBtn || !container || !video) return;

  async function startDirect() {
    stopDirect();

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      toast("L'accès webcam (getUserMedia) n'est pas supporté par ce navigateur ou nécessite HTTPS / localhost.", "err");
      return;
    }

    try {
      const constraints = {
        video: {
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      };

      // Tente d'associer le deviceId correspondant à l'option sélectionnée si disponible
      try {
        const devices = await navigator.mediaDevices.enumerateDevices();
        const videoDevices = devices.filter((d) => d.kind === "videoinput");
        const selectedIdx = select && select.selectedIndex >= 0 ? select.selectedIndex : 0;
        if (videoDevices[selectedIdx]?.deviceId) {
          constraints.video.deviceId = { ideal: videoDevices[selectedIdx].deviceId };
        }
      } catch (_) {}

      let stream;
      try {
        stream = await navigator.mediaDevices.getUserMedia(constraints);
      } catch (err) {
        console.warn("Échec contraintes idéales, repli sur { video: true } :", err);
        stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      }

      jsWebcamStream = stream;

      // Configuration du flux direct pour lecture en continu
      video.muted = true;
      video.defaultMuted = true;
      video.playsInline = true;
      video.setAttribute("playsinline", "");
      video.setAttribute("muted", "");
      video.srcObject = stream;

      // Rendre le conteneur visible avant la lecture pour que le navigateur initialise le rendu
      container.hidden = false;

      // Démarrer la lecture continue de la vidéo
      try {
        await video.play();
      } catch (playErr) {
        console.warn("video.play() auto error :", playErr);
      }

      video.onloadedmetadata = () => {
        video.play().catch((e) => console.warn("play on loadedmetadata :", e));
      };

      video.onplaying = () => {
        if (hint) {
          hint.textContent = `Direct actif (${video.videoWidth || 1280}x${video.videoHeight || 720})`;
          hint.className = "result";
        }
      };

      toggleBtn.textContent = "■ Arrêter le direct (JS)";
      toggleBtn.classList.remove("btn-primary-soft");
      toggleBtn.classList.add("danger");
      toast("Direct vidéo JS activé (cadrage en direct).");
    } catch (err) {
      toast("Impossible d'accéder à la webcam en JS : " + err.message, "err");
      stopDirect();
    }
  }

  function stopDirect() {
    if (jsWebcamStream) {
      jsWebcamStream.getTracks().forEach((track) => {
        try { track.stop(); } catch (_) {}
      });
      jsWebcamStream = null;
    }
    if (video) {
      try { video.pause(); } catch (_) {}
      video.srcObject = null;
    }
    container.hidden = true;
    toggleBtn.textContent = "👁 Voir le direct (JS)";
    toggleBtn.classList.remove("danger");
    toggleBtn.classList.add("btn-primary-soft");
    if (hint && hint.textContent.startsWith("Direct actif")) {
      hint.textContent = "";
    }
  }

  // Rendu accessible globalement pour couper la webcam avant qu'OpenCV n'enregistre
  window.stopJsWebcam = stopDirect;

  toggleBtn.addEventListener("click", () => {
    if (container.hidden) {
      startDirect();
    } else {
      stopDirect();
    }
  });

  if (closeBtn) {
    closeBtn.addEventListener("click", stopDirect);
  }

  if (select) {
    select.addEventListener("change", async () => {
      if (!container.hidden) {
        stopDirect();
        await new Promise((resolve) => setTimeout(resolve, 200));
        await startDirect();
      }
    });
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

    // Charge immédiatement les images pour chaque projet visible !
    infos.forEach((p) => {
      const root = document.querySelector(`.project[data-project="${CSS.escape(p.name)}"]`);
      if (root) {
        loadGallery(p.name, root);
      }
    });
  } catch (err) {
    list.innerHTML = '<p class="empty">Impossible de charger les projets.</p>';
    toast(err.message, "err");
  }
}

function cardHTML(p) {
  return `
  <div class="project" data-project="${esc(p.name)}">
    <div class="project-head">
      <div>
        <h3>${esc(p.name)}</h3>
        <span class="meta" data-role="project-meta">
          <span data-role="meta-frames">${p.frame_count} frames</span> · 
          <span data-role="meta-labels">${p.label_count} labels</span>
          ${p.has_video ? ' · <span class="badge-video">vidéo</span>' : ''}
        </span>
      </div>
      <div class="project-head-actions">
        ${p.has_video ? `<button data-action="view-video" class="btn-sm" title="Visionner la vidéo enregistrée">🎬 Voir la vidéo</button>` : ''}
        <button data-action="toggle-gallery" data-role="toggle-gallery-head" class="btn-sm btn-primary-soft" title="Afficher/masquer la galerie">
          🖼 Images (<span data-role="head-frame-count">${p.frame_count}</span>)
        </button>
      </div>
    </div>

    <!-- Galerie d'images enregistrées (visible immédiatement) -->
    <div class="gallery-drawer" data-role="gallery-drawer">
      <div class="gallery-header">
        <div class="gallery-title-wrap">
          <span class="gallery-title">🖼 Images enregistrées</span>
          <div class="gallery-tabs">
            <button type="button" class="tab-btn active" data-action="tab-source" data-source="frames">
              Frames (<span data-role="tab-frames-count">${p.frame_count}</span>)
            </button>
            <button type="button" class="tab-btn" data-action="tab-source" data-source="autolabel">
              Auto-label
            </button>
          </div>
        </div>
        <div class="gallery-tools">
          <button type="button" class="btn-sm" data-action="download-frames-zip" title="Télécharger toutes les images de cet onglet au format .zip pour Make-Sense">
            ⬇ Télécharger .zip
          </button>
          <button type="button" class="btn-sm danger" data-action="delete-all-frames" title="Supprimer définitivement toutes les images de cet onglet">
            🗑 Tout supprimer
          </button>
          <button type="button" class="btn-sm" data-action="refresh-gallery" title="Rafraîchir les images">
            ↻
          </button>
          <button type="button" class="btn-sm" data-action="toggle-gallery" data-role="toggle-btn-label" title="Masquer / Afficher">
            Masquer
          </button>
        </div>
      </div>

      <div class="gallery-filters" data-role="gallery-filters">
        <span class="filter-label">Filtre :</span>
        <button type="button" class="filter-chip active" data-action="filter-chip" data-filter="all">
          Toutes (<span data-role="count-filter-all">0</span>)
        </button>
        <button type="button" class="filter-chip" data-action="filter-chip" data-filter="labeled">
          Annotées (<span data-role="count-filter-labeled">0</span>)
        </button>
        <button type="button" class="filter-chip" data-action="filter-chip" data-filter="unlabeled">
          Non annotées (<span data-role="count-filter-unlabeled">0</span>)
        </button>
      </div>

      <div class="gallery-grid" data-role="gallery-grid">
        <p class="gallery-loading">Chargement des images…</p>
      </div>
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
      <button type="button" class="btn-sm danger" data-action="delete-all-frames" title="Supprimer toutes les frames extraites">🗑 Vider les frames</button>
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

function updateProjectMeta(root, p) {
  const headCount = root.querySelector('[data-role="head-frame-count"]');
  if (headCount) headCount.textContent = p.frame_count;

  const tabCount = root.querySelector('[data-role="tab-frames-count"]');
  if (tabCount) tabCount.textContent = p.frame_count;

  const metaEl = root.querySelector('[data-role="project-meta"]');
  if (metaEl) {
    metaEl.innerHTML = `
      <span data-role="meta-frames">${p.frame_count} frames</span> · 
      <span data-role="meta-labels">${p.label_count} labels</span>
      ${p.has_video ? ' · <span class="badge-video">vidéo</span>' : ''}
    `;
  }
}

function bindCard(p) {
  const root = document.querySelector(`.project[data-project="${CSS.escape(p.name)}"]`);
  if (!root) return;

  root.querySelectorAll("button[data-action]").forEach((btn) => {
    btn.addEventListener("click", () => handleAction(p.name, btn.dataset.action, root, btn));
  });
}

// ---------------------------------------------------------------------------
// Gestion de la Galerie d'images
// ---------------------------------------------------------------------------
function getGalleryState(name) {
  if (!galleryState.has(name)) {
    galleryState.set(name, {
      source: "frames",
      filter: "all",
      frames: [],
    });
  }
  return galleryState.get(name);
}

async function openGallery(name, root, forceOpen = false) {
  const drawer = root.querySelector('[data-role="gallery-drawer"]');
  if (!drawer) return;

  const toggleBtn = root.querySelector('[data-role="toggle-btn-label"]');

  if (forceOpen || drawer.hidden) {
    drawer.hidden = false;
    if (toggleBtn) toggleBtn.textContent = "Masquer";
    await loadGallery(name, root);
  } else {
    drawer.hidden = true;
    if (toggleBtn) toggleBtn.textContent = "Afficher";
  }
}

async function loadGallery(name, root) {
  const state = getGalleryState(name);
  const grid = root.querySelector('[data-role="gallery-grid"]');
  if (!grid) return;

  grid.innerHTML = '<p class="gallery-loading">Chargement des images…</p>';

  try {
    const data = await api(`/projects/${encodeURIComponent(name)}/frames?source=${state.source}`);
    state.frames = data.frames || [];
    renderGalleryGrid(name, root);

    // Mettre à jour le badge de l'onglet actif si source = frames
    if (state.source === "frames") {
      const tabFramesCount = root.querySelector('[data-role="tab-frames-count"]');
      if (tabFramesCount) tabFramesCount.textContent = state.frames.length;
      const headCount = root.querySelector('[data-role="head-frame-count"]');
      if (headCount) headCount.textContent = state.frames.length;
    }
  } catch (err) {
    grid.innerHTML = `<p class="gallery-empty result err">Erreur : ${esc(err.message)}</p>`;
    toast(err.message, "err");
  }
}

function renderGalleryGrid(name, root) {
  const state = getGalleryState(name);
  const grid = root.querySelector('[data-role="gallery-grid"]');
  if (!grid) return;

  const total = state.frames.length;
  const labeled = state.frames.filter((f) => f.has_label).length;
  const unlabeled = total - labeled;

  // Mise à jour des compteurs de filtres
  const countAll = root.querySelector('[data-role="count-filter-all"]');
  const countLabeled = root.querySelector('[data-role="count-filter-labeled"]');
  const countUnlabeled = root.querySelector('[data-role="count-filter-unlabeled"]');
  if (countAll) countAll.textContent = total;
  if (countLabeled) countLabeled.textContent = labeled;
  if (countUnlabeled) countUnlabeled.textContent = unlabeled;

  // Filtrage
  let visibleFrames = state.frames;
  if (state.filter === "labeled") {
    visibleFrames = state.frames.filter((f) => f.has_label);
  } else if (state.filter === "unlabeled") {
    visibleFrames = state.frames.filter((f) => !f.has_label);
  }

  if (visibleFrames.length === 0) {
    if (total === 0) {
      grid.innerHTML = `
        <div class="gallery-empty">
          <p>Aucune image enregistrée pour le moment dans <code>${esc(state.source)}/</code>.</p>
          ${state.source === "frames" ? "<p><small>👉 Enregistrez une vidéo puis cliquez sur « Extraire » à l'étape 2.</small></p>" : ""}
        </div>
      `;
    } else {
      grid.innerHTML = `<div class="gallery-empty"><p>Aucune image ne correspond au filtre sélectionné.</p></div>`;
    }
    return;
  }

  grid.innerHTML = visibleFrames
    .map((f) => {
      const fullIndex = state.frames.indexOf(f);
      return `
      <div class="thumb-card" data-filename="${esc(f.name)}" data-index="${fullIndex}" title="Cliquer pour agrandir ${esc(f.name)}">
        <button type="button" class="thumb-delete-btn" title="Supprimer cette frame" data-action="delete-single-frame" data-filename="${esc(f.name)}">✕</button>
        <div class="thumb-img-wrap">
          <img class="thumb-img" src="${f.url}" loading="lazy" alt="${esc(f.name)}" />
        </div>
        <div class="thumb-info">
          <span class="thumb-name" title="${esc(f.name)}">${esc(f.name)}</span>
          ${f.has_label
            ? `<span class="badge-labeled" title="${f.boxes.length} annotation(s)">✓ ${f.boxes.length}</span>`
            : `<span class="badge-unlabeled">Non annotée</span>`}
        </div>
      </div>`;
    })
    .join("");

  // Événements sur les miniatures
  grid.querySelectorAll(".thumb-card").forEach((card) => {
    card.addEventListener("click", (e) => {
      // Ignorer si clic sur le bouton de suppression
      if (e.target.closest(".thumb-delete-btn")) return;
      const index = Number(card.dataset.index);
      openLightbox(name, state.source, state.frames, index);
    });
  });

  // Événements sur le bouton supprimer de chaque miniature
  grid.querySelectorAll(".thumb-delete-btn").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const filename = btn.dataset.filename;
      await deleteSingleFrame(name, root, filename, state.source);
    });
  });
}

async function deleteSingleFrame(name, root, filename, source) {
  if (!confirm(`Supprimer définitivement l'image « ${filename} » ?`)) return;

  const id = encodeURIComponent(name);
  try {
    await api(`/projects/${id}/frames/${encodeURIComponent(filename)}?source=${source}`, {
      method: "DELETE",
    });
    toast(`Image ${filename} supprimée.`);

    // Rafraîchir les infos projet
    const updated = await api(`/projects/${id}`);
    updateProjectMeta(root, updated);

    // Rafraîchir la galerie
    await loadGallery(name, root);

    // Si la modale est ouverte sur cette image, la mettre à jour
    if (modalState.project === name && modalState.source === source) {
      modalState.frames = modalState.frames.filter((f) => f.name !== filename);
      if (modalState.frames.length === 0) {
        closeLightbox();
      } else {
        modalState.index = Math.min(modalState.index, modalState.frames.length - 1);
        renderLightbox();
      }
    }
  } catch (err) {
    toast(err.message, "err");
  }
}

// ---------------------------------------------------------------------------
// Modale Visionneuse d'Image (Lightbox)
// ---------------------------------------------------------------------------
function openLightbox(project, source, frames, index) {
  if (!frames || frames.length === 0) return;

  modalState.project = project;
  modalState.source = source;
  modalState.frames = frames;
  modalState.index = Math.max(0, Math.min(index, frames.length - 1));

  const modal = document.getElementById("image-modal");
  modal.hidden = false;
  renderLightbox();
}

function renderLightbox() {
  const f = modalState.frames[modalState.index];
  if (!f) return;

  const titleEl = document.getElementById("modal-image-title");
  const metaEl = document.getElementById("modal-image-meta");
  const imgEl = document.getElementById("modal-image");
  const counterEl = document.getElementById("modal-counter");
  const downloadBtn = document.getElementById("modal-download-btn");
  const toggleWrap = document.getElementById("modal-bbox-toggle-label");
  const bboxLayer = document.getElementById("modal-bbox-layer");
  const legendEl = document.getElementById("modal-legend");

  titleEl.textContent = f.name;
  metaEl.textContent = `${(f.size / 1024).toFixed(1)} Ko${f.has_label ? ` · ${f.boxes.length} annotation(s)` : " · Sans annotation"}`;
  imgEl.src = f.url;
  downloadBtn.href = f.url;
  downloadBtn.download = f.name;
  counterEl.textContent = `${modalState.index + 1} / ${modalState.frames.length}`;

  // Rendu des bounding boxes
  bboxLayer.innerHTML = "";
  if (f.boxes && f.boxes.length > 0) {
    toggleWrap.style.display = "inline-flex";
    f.boxes.forEach((box) => {
      const cls = `class-${box.class_id % 2}`;
      const left = (box.x - box.w / 2) * 100;
      const top = (box.y - box.h / 2) * 100;
      const width = box.w * 100;
      const height = box.h * 100;

      const bDiv = document.createElement("div");
      bDiv.className = `bbox ${cls}`;
      bDiv.style.left = `${left}%`;
      bDiv.style.top = `${top}%`;
      bDiv.style.width = `${width}%`;
      bDiv.style.height = `${height}%`;

      const tag = document.createElement("span");
      tag.className = "bbox-tag";
      tag.textContent = box.class_name;
      bDiv.appendChild(tag);

      bboxLayer.appendChild(bDiv);
    });
  } else {
    toggleWrap.style.display = "none";
  }

  // Légende des classes
  legendEl.innerHTML = `
    <span class="legend-item"><span class="legend-dot class-0"></span> agv_croix (0)</span>
    <span class="legend-item"><span class="legend-dot class-1"></span> agv_carre (1)</span>
  `;
}

function navigateLightbox(dir) {
  if (modalState.frames.length <= 1) return;
  modalState.index = (modalState.index + dir + modalState.frames.length) % modalState.frames.length;
  renderLightbox();
}

function closeLightbox() {
  const modal = document.getElementById("image-modal");
  modal.hidden = true;
  document.getElementById("modal-image").src = "";
  modalState.frames = [];
}

// ---------------------------------------------------------------------------
// Modale Lecteur Vidéo
// ---------------------------------------------------------------------------
function openVideoModal(name) {
  const modal = document.getElementById("video-modal");
  const title = document.getElementById("modal-video-title");
  const player = document.getElementById("modal-video-element");

  title.textContent = `Vidéo enregistrée — ${name}`;
  player.src = `${API}/projects/${encodeURIComponent(name)}/video`;
  modal.hidden = false;
  player.play().catch(() => {});
}

function closeVideoModal() {
  const modal = document.getElementById("video-modal");
  const player = document.getElementById("modal-video-element");
  player.pause();
  player.src = "";
  modal.hidden = true;
}

// ---------------------------------------------------------------------------
// Initialisation des modales & touches clavier
// ---------------------------------------------------------------------------
function initModals() {
  // Lightbox événements
  document.getElementById("modal-close-btn").addEventListener("click", closeLightbox);
  document.getElementById("modal-image-backdrop").addEventListener("click", closeLightbox);
  document.getElementById("modal-prev-btn").addEventListener("click", () => navigateLightbox(-1));
  document.getElementById("modal-next-btn").addEventListener("click", () => navigateLightbox(1));

  // Toggle annotations
  const bboxToggle = document.getElementById("modal-bbox-toggle");
  bboxToggle.addEventListener("change", () => {
    const layer = document.getElementById("modal-bbox-layer");
    layer.classList.toggle("hidden-boxes", !bboxToggle.checked);
  });

  // Suppression depuis la lightbox
  document.getElementById("modal-delete-btn").addEventListener("click", async () => {
    const f = modalState.frames[modalState.index];
    if (!f) return;
    const project = modalState.project;
    const source = modalState.source;
    const root = document.querySelector(`.project[data-project="${CSS.escape(project)}"]`);
    await deleteSingleFrame(project, root, f.name, source);
  });

  // Vidéo événements
  document.getElementById("modal-video-close-btn").addEventListener("click", closeVideoModal);
  document.getElementById("modal-video-backdrop").addEventListener("click", closeVideoModal);

  // Écoute clavier globale
  window.addEventListener("keydown", (e) => {
    const imageModal = document.getElementById("image-modal");
    const videoModal = document.getElementById("video-modal");

    if (!imageModal.hidden) {
      if (e.key === "Escape") closeLightbox();
      else if (e.key === "ArrowLeft") navigateLightbox(-1);
      else if (e.key === "ArrowRight") navigateLightbox(1);
      else if (e.key === "b" || e.key === "B") {
        bboxToggle.checked = !bboxToggle.checked;
        document.getElementById("modal-bbox-layer").classList.toggle("hidden-boxes", !bboxToggle.checked);
      }
    } else if (!videoModal.hidden) {
      if (e.key === "Escape") closeVideoModal();
    }
  });
}

// ---------------------------------------------------------------------------
// Actions du projet
// ---------------------------------------------------------------------------
async function handleAction(name, action, root, triggerBtn) {
  const set = (role, msg, cls = "") => {
    const el = root.querySelector(`[data-role="${role}"]`);
    if (!el) return;
    el.textContent = msg;
    el.className = "result " + cls;
  };
  const id = encodeURIComponent(name);

  try {
    switch (action) {
      case "toggle-gallery":
        await openGallery(name, root);
        break;

      case "view-video":
        openVideoModal(name);
        break;

      case "tab-source": {
        const source = triggerBtn.dataset.source;
        const state = getGalleryState(name);
        state.source = source;

        // Mise à jour visuelle des onglets
        root.querySelectorAll('[data-action="tab-source"]').forEach((b) => {
          b.classList.toggle("active", b.dataset.source === source);
        });

        await loadGallery(name, root);
        break;
      }

      case "filter-chip": {
        const filter = triggerBtn.dataset.filter;
        const state = getGalleryState(name);
        state.filter = filter;

        // Mise à jour visuelle des puces
        root.querySelectorAll('[data-action="filter-chip"]').forEach((b) => {
          b.classList.toggle("active", b.dataset.filter === filter);
        });

        renderGalleryGrid(name, root);
        break;
      }

      case "refresh-gallery":
        await loadGallery(name, root);
        toast("Images rafraîchies.");
        break;

      case "download-frames-zip": {
        const state = getGalleryState(name);
        window.location = `${API}/projects/${id}/frames.zip?source=${state.source}`;
        break;
      }

      case "delete-all-frames": {
        const state = getGalleryState(name);
        const count = state.frames.length;
        if (count === 0) {
          toast("Aucune image enregistrée à supprimer.", "warn");
          return;
        }
        if (!confirm(`Supprimer définitivement TOUTES les images (${count} frames) du projet « ${name} » ?\nCette action est irréversible.`)) {
          return;
        }
        const r = await api(`/projects/${id}/frames?source=${state.source}`, { method: "DELETE" });
        toast(`${r.deleted} frame(s) supprimée(s).`);

        closeLightbox();

        const updated = await api(`/projects/${id}`);
        updateProjectMeta(root, updated);
        await loadGallery(name, root);
        break;
      }

      case "record-start":
        // Couper le direct JS pour libérer la caméra avant qu'OpenCV ne l'ouvre
        if (typeof window.stopJsWebcam === "function") {
          window.stopJsWebcam();
          // Laisser un court délai pour que le système libère le descripteur vidéo
          await new Promise((r) => setTimeout(r, 300));
        }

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
        // Rafraîchir les infos projet pour afficher le bouton vidéo
        {
          const updated = await api(`/projects/${id}`);
          updateProjectMeta(root, updated);
          loadProjects();
        }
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

        // Mettre à jour les compteurs et ouvrir/rafraîchir la galerie
        const updated = await api(`/projects/${id}`);
        updateProjectMeta(root, updated);
        await openGallery(name, root, true);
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

        // Mettre à jour les métadonnées et recharger la galerie si ouverte
        const updated = await api(`/projects/${id}`);
        updateProjectMeta(root, updated);
        const drawer = root.querySelector('[data-role="gallery-drawer"]');
        if (drawer && !drawer.hidden) {
          await loadGallery(name, root);
        }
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

        // Basculer la galerie sur l'onglet auto-label pour voir les résultats
        const state = getGalleryState(name);
        state.source = "autolabel";
        root.querySelectorAll('[data-action="tab-source"]').forEach((b) => {
          b.classList.toggle("active", b.dataset.source === "autolabel");
        });
        await openGallery(name, root, true);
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

initModals();
initJsWebcam();
loadCameras();
loadProjects();
