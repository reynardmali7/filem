(() => {
  "use strict";

  const videoEl = document.getElementById("videoPlayer");
  const statusEl = document.getElementById("playerStatus");
  const clipCountBadge = document.getElementById("clipCountBadge");
  const clipTitleEl = document.getElementById("clipTitle");
  const clipDescEl = document.getElementById("clipDescription");
  const metaResolutionEl = document.getElementById("metaResolution");
  const metaDurationEl = document.getElementById("metaDuration");
  const metaSegmentsEl = document.getElementById("metaSegments");
  const metaSizeEl = document.getElementById("metaSize");
  const metaSourceEl = document.getElementById("metaSource");
  const clipTagsEl = document.getElementById("clipTags");
  const playlistEl = document.getElementById("playlistContainer");
  const searchInput = document.getElementById("searchInput");
  const prevBtn = document.getElementById("prevBtn");
  const nextBtn = document.getElementById("nextBtn");
  const autoNextToggle = document.getElementById("autoNextToggle");
  const qualitySelect = document.getElementById("qualitySelect");
  const copyLinkBtn = document.getElementById("copyLinkBtn");
  const protocolWarning = document.getElementById("protocolWarning");

  let allClips = [];
  let filteredClips = [];
  let activeClipId = null;
  let hlsInstance = null;

  if (window.location.protocol === "file:") {
    protocolWarning.classList.remove("hidden");
  }

  function showStatus(message, isError = false) {
    if (!message) {
      statusEl.classList.add("hidden");
      statusEl.classList.remove("error");
      statusEl.textContent = "";
      return;
    }
    statusEl.textContent = message;
    statusEl.classList.toggle("error", isError);
    statusEl.classList.remove("hidden");
  }

  function destroyHls() {
    if (hlsInstance) {
      hlsInstance.destroy();
      hlsInstance = null;
    }
    qualitySelect.classList.add("hidden");
    qualitySelect.innerHTML = "";
  }

  function encodeRelativePath(relPath) {
    return "./" + relPath.replace(/^\/+/, "").split("/").map(encodeURIComponent).join("/");
  }

  function updateNavButtons() {
    const idx = allClips.findIndex((c) => c.id === activeClipId);
    prevBtn.disabled = idx <= 0;
    nextBtn.disabled = idx === -1 || idx >= allClips.length - 1;
  }

  function updateUrlParam(clipId) {
    try {
      const url = new URL(window.location.href);
      url.searchParams.set("clip", clipId);
      window.history.replaceState({}, "", url.toString());
    } catch {
      // Ignore if history API unavailable
    }
  }

  function renderTags(tags) {
    clipTagsEl.innerHTML = "";
    if (!Array.isArray(tags) || tags.length === 0) return;
    for (const tag of tags) {
      const span = document.createElement("span");
      span.className = "tag";
      span.textContent = `#${tag}`;
      clipTagsEl.appendChild(span);
    }
  }

  function populateQualitySelect(levels) {
    if (!hlsInstance || !Array.isArray(levels) || levels.length <= 1) {
      qualitySelect.classList.add("hidden");
      return;
    }
    qualitySelect.innerHTML = "";
    const autoOpt = document.createElement("option");
    autoOpt.value = "-1";
    autoOpt.textContent = "Kualitas: Auto";
    qualitySelect.appendChild(autoOpt);

    levels.forEach((lvl, idx) => {
      const opt = document.createElement("option");
      opt.value = String(idx);
      const label = lvl.height ? `${lvl.height}p` : `Level ${idx + 1}`;
      const kbps = lvl.bitrate ? ` (${Math.round(lvl.bitrate / 1000)} kbps)` : "";
      opt.textContent = `${label}${kbps}`;
      qualitySelect.appendChild(opt);
    });

    qualitySelect.value = "-1";
    qualitySelect.classList.remove("hidden");
  }

  function loadClip(clip, { autoplay = false } = {}) {
    if (!clip) return;
    activeClipId = clip.id;
    updateUrlParam(clip.id);
    updateNavButtons();
    highlightActivePlaylistItem();

    clipTitleEl.textContent = clip.title || clip.id;
    clipDescEl.textContent = clip.description || `Folder clip: clips/${clip.id}/`;
    metaResolutionEl.textContent = "Resolusi: —";
    metaDurationEl.textContent = `Durasi: ${clip.durationLabel || "—"}`;
    metaSegmentsEl.textContent = `Segmen: ${clip.segments ?? 0} (.ts)`;
    metaSizeEl.textContent = `Ukuran: ${clip.sizeMB ?? 0} MB`;
    metaSourceEl.textContent = clip.src;
    renderTags(clip.tags);

    if (clip.thumbnail) {
      videoEl.poster = encodeRelativePath(clip.thumbnail);
    } else {
      videoEl.removeAttribute("poster");
    }

    const streamUrl = encodeRelativePath(clip.src);
    destroyHls();
    showStatus("Memuat stream HLS...");

    if (window.Hls && window.Hls.isSupported()) {
      hlsInstance = new window.Hls({
        enableWorker: true,
        lowLatencyMode: false,
      });

      hlsInstance.loadSource(streamUrl);
      hlsInstance.attachMedia(videoEl);

      hlsInstance.on(window.Hls.Events.MANIFEST_PARSED, (_event, data) => {
        showStatus("");
        populateQualitySelect(data.levels);
        if (autoplay) {
          videoEl.play().catch(() => {});
        }
      });

      hlsInstance.on(window.Hls.Events.ERROR, (_event, data) => {
        if (data.fatal) {
          if (data.type === window.Hls.ErrorTypes.NETWORK_ERROR) {
            showStatus("Error jaringan saat memuat HLS (.m3u8/.ts).", true);
          } else if (data.type === window.Hls.ErrorTypes.MEDIA_ERROR) {
            showStatus("Mencoba memulihkan error media...", true);
            hlsInstance.recoverMediaError();
          } else {
            showStatus(`Gagal memutar HLS: ${data.details}`, true);
            destroyHls();
          }
        }
      });
    } else if (videoEl.canPlayType("application/vnd.apple.mpegurl")) {
      // Safari / iOS native HLS
      videoEl.src = streamUrl;
      videoEl.addEventListener(
        "loadedmetadata",
        () => {
          showStatus("");
          if (autoplay) {
            videoEl.play().catch(() => {});
          }
        },
        { once: true }
      );
    } else {
      showStatus("Browser ini tidak mendukung pemutaran HLS.", true);
    }
  }

  function highlightActivePlaylistItem() {
    const items = playlistEl.querySelectorAll(".clip-item");
    items.forEach((btn) => {
      const isCurrent = btn.dataset.clipId === activeClipId;
      btn.classList.toggle("active", isCurrent);
      if (isCurrent) {
        btn.setAttribute("aria-current", "true");
      } else {
        btn.removeAttribute("aria-current");
      }
    });
  }

  function renderPlaylist(clips) {
    playlistEl.innerHTML = "";
    if (!clips.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.innerHTML = allClips.length
        ? "Tidak ada clip yang cocok dengan pencarian."
        : "Belum ada clip di folder <code>clips/</code>.<br/>Jalankan <code>python manage.py convert video.mp4</code> lalu <code>python manage.py scan</code>.";
      playlistEl.appendChild(empty);
      return;
    }

    for (const clip of clips) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "clip-item";
      btn.dataset.clipId = clip.id;
      btn.setAttribute("role", "listitem");

      const thumbWrap = document.createElement("div");
      thumbWrap.className = "thumb-wrap";

      if (clip.thumbnail) {
        const img = document.createElement("img");
        img.src = encodeRelativePath(clip.thumbnail);
        img.alt = clip.title || clip.id;
        img.loading = "lazy";
        thumbWrap.appendChild(img);
      } else {
        const fallback = document.createElement("span");
        fallback.className = "thumb-fallback";
        fallback.textContent = "▶";
        thumbWrap.appendChild(fallback);
      }

      const dur = document.createElement("span");
      dur.className = "thumb-duration";
      dur.textContent = clip.durationLabel || "00:00";
      thumbWrap.appendChild(dur);

      const body = document.createElement("div");
      body.className = "clip-item-body";

      const title = document.createElement("div");
      title.className = "clip-item-title";
      title.textContent = clip.title || clip.id;

      const meta = document.createElement("div");
      meta.className = "clip-item-meta";
      meta.textContent = `${clip.segments ?? 0} segmen • ${clip.sizeMB ?? 0} MB`;

      body.appendChild(title);
      body.appendChild(meta);

      btn.appendChild(thumbWrap);
      btn.appendChild(body);
      btn.addEventListener("click", () => loadClip(clip, { autoplay: true }));

      playlistEl.appendChild(btn);
    }

    highlightActivePlaylistItem();
  }

  function stepClip(delta) {
    const idx = allClips.findIndex((c) => c.id === activeClipId);
    const nextIdx = idx + delta;
    if (nextIdx >= 0 && nextIdx < allClips.length) {
      loadClip(allClips[nextIdx], { autoplay: true });
    }
  }

  videoEl.addEventListener("loadedmetadata", () => {
    if (videoEl.videoWidth && videoEl.videoHeight) {
      metaResolutionEl.textContent = `Resolusi: ${videoEl.videoWidth}×${videoEl.videoHeight}`;
    }
  });

  videoEl.addEventListener("ended", () => {
    if (autoNextToggle.checked) {
      stepClip(1);
    }
  });

  prevBtn.addEventListener("click", () => stepClip(-1));
  nextBtn.addEventListener("click", () => stepClip(1));

  qualitySelect.addEventListener("change", () => {
    if (hlsInstance) {
      hlsInstance.currentLevel = Number(qualitySelect.value);
    }
  });

  searchInput.addEventListener("input", () => {
    const q = searchInput.value.trim().toLowerCase();
    if (!q) {
      filteredClips = [...allClips];
    } else {
      filteredClips = allClips.filter((c) => {
        const hay = [
          c.id,
          c.title,
          c.description,
          ...(Array.isArray(c.tags) ? c.tags : []),
        ]
          .join(" ")
          .toLowerCase();
        return hay.includes(q);
      });
    }
    renderPlaylist(filteredClips);
  });

  copyLinkBtn.addEventListener("click", async () => {
    const url = window.location.href;
    try {
      await navigator.clipboard.writeText(url);
      const old = copyLinkBtn.textContent;
      copyLinkBtn.textContent = "Tersalin ✓";
      setTimeout(() => {
        copyLinkBtn.textContent = old;
      }, 1600);
    } catch {
      window.prompt("Salin tautan clip:", url);
    }
  });

  document.addEventListener("keydown", (e) => {
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;

    if (e.key === "n" || e.key === "N") {
      stepClip(1);
    } else if (e.key === "p" || e.key === "P") {
      stepClip(-1);
    } else if (e.key === "m" || e.key === "M") {
      videoEl.muted = !videoEl.muted;
    } else if (e.key === "f" || e.key === "F") {
      if (document.fullscreenElement) {
        document.exitFullscreen().catch(() => {});
      } else {
        videoEl.requestFullscreen?.().catch(() => {});
      }
    }
  });

  async function init() {
    try {
      const resp = await fetch("./clips.json", { cache: "no-store" });
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`);
      }
      const data = await resp.json();
      allClips = Array.isArray(data.clips) ? data.clips : [];
      filteredClips = [...allClips];

      clipCountBadge.textContent = `${allClips.length} Clip`;
      renderPlaylist(filteredClips);

      if (allClips.length > 0) {
        const params = new URLSearchParams(window.location.search);
        const requestedId = params.get("clip");
        const initial =
          allClips.find((c) => c.id === requestedId) || allClips[0];
        loadClip(initial, { autoplay: false });
      } else {
        showStatus("Belum ada clip HLS di clips.json");
        updateNavButtons();
      }
    } catch (err) {
      clipCountBadge.textContent = "Error";
      showStatus(`Gagal memuat clips.json (${err.message})`, true);
      playlistEl.innerHTML =
        '<div class="empty-state">Gagal membaca <code>clips.json</code>. Pastikan dijalankan lewat server HTTP (<code>python manage.py serve</code>).</div>';
    }
  }

  init();
})();
