(() => {
  "use strict";

  const MAIN_REPO_FULL = "reynardmali7/filem";
  const DEFAULT_REPO_RAW_BASE =
    "https://raw.githubusercontent.com/reynardmali7/filem/main/";

  const videoEl = document.getElementById("videoPlayer");
  const statusEl = document.getElementById("playerStatus");
  const sourceModeBadge = document.getElementById("sourceModeBadge");
  const clipCountBadge = document.getElementById("clipCountBadge");
  const clipTitleEl = document.getElementById("clipTitle");
  const clipDescEl = document.getElementById("clipDescription");
  const metaSourceModeEl = document.getElementById("metaSourceMode");
  const metaBufferEl = document.getElementById("metaBuffer");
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
  const protocolNotice = document.getElementById("protocolNotice");

  const isFileProtocol = window.location.protocol === "file:";
  const host = window.location.hostname;
  const isLocalHost =
    !isFileProtocol &&
    (host === "localhost" ||
      host === "127.0.0.1" ||
      host === "::1" ||
      host.startsWith("192.168.") ||
      host.startsWith("10.") ||
      host.endsWith(".local"));

  let repoRawBase = DEFAULT_REPO_RAW_BASE;
  let allClips = [];
  let filteredClips = [];
  let activeClipId = null;
  let hlsInstance = null;
  let loadToken = 0;

  if (isFileProtocol) {
    protocolNotice.classList.remove("hidden");
  }

  function encodePath(relPath) {
    return relPath
      .replace(/^\/+/, "")
      .split("/")
      .map(encodeURIComponent)
      .join("/");
  }

  function toLocalUrl(relPath) {
    return "./" + encodePath(relPath);
  }

  function toRepoRawUrl(relPath) {
    return repoRawBase + encodePath(relPath);
  }

  function getRemoteStreamUrl(clip) {
    return clip.remoteUrl || toRepoRawUrl(clip.src);
  }

  function getRemoteThumbUrl(clip) {
    if (clip.remoteThumbnail) return clip.remoteThumbnail;
    return clip.thumbnail ? toRepoRawUrl(clip.thumbnail) : null;
  }

  function isExternalDataRepo(clip) {
    return Boolean(clip.repo && clip.repo.toLowerCase() !== MAIN_REPO_FULL.toLowerCase());
  }

  function setModeBadge(mode, detail = "") {
    const isLocal = mode === "LOKAL";
    sourceModeBadge.textContent = isLocal ? "● LOKAL" : "● REPO";
    sourceModeBadge.classList.toggle("mode-local", isLocal);
    sourceModeBadge.classList.toggle("mode-repo", !isLocal);
    metaSourceModeEl.textContent = `Sumber: ${detail || mode}`;
  }

  function withCacheBust(url) {
    const sep = url.includes("?") ? "&" : "?";
    return `${url}${sep}t=${Date.now()}`;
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

  async function urlExists(url) {
    try {
      const resp = await fetch(url, { method: "HEAD", cache: "no-store" });
      if (resp.ok) return true;
      if (resp.status === 405) {
        const getResp = await fetch(url, { cache: "no-store" });
        return getResp.ok;
      }
      return false;
    } catch {
      return false;
    }
  }

  /**
   * Cek sumber stream (mendukung multi-repo filem-data-1, filem-data-2, ...):
   * - Jika dijalankan lokal (localhost/LAN) dan file lokal ada -> play LOKAL
   * - Jika file lokal sudah dihapus / dijalankan di GitHub Pages / file:// -> play dari REPO (remoteUrl)
   */
  async function resolveStream(clip) {
    const localUrl = toLocalUrl(clip.src);
    const remoteUrl = getRemoteStreamUrl(clip);
    const repoLabel = clip.repo || MAIN_REPO_FULL;

    if (isFileProtocol) {
      return { url: remoteUrl, mode: "REPO", detail: `Repo (${repoLabel})` };
    }

    if (isLocalHost) {
      if (await urlExists(localUrl)) {
        return { url: localUrl, mode: "LOKAL", detail: "Lokal (server lokal)" };
      }
      return { url: remoteUrl, mode: "REPO", detail: `Repo (${repoLabel})` };
    }

    // Dijalankan di GitHub Pages / web hosting
    if (isExternalDataRepo(clip)) {
      return { url: remoteUrl, mode: "REPO", detail: `Repo (${repoLabel})` };
    }

    if (await urlExists(localUrl)) {
      return { url: localUrl, mode: "REPO", detail: `Repo Pages (${repoLabel})` };
    }
    return { url: remoteUrl, mode: "REPO", detail: `Repo (${repoLabel})` };
  }

  function resolveThumbnailUrl(clip) {
    const remoteThumb = getRemoteThumbUrl(clip);
    if (!clip.thumbnail && !remoteThumb) return null;
    if (isFileProtocol) return remoteThumb;
    if (isLocalHost) return clip.thumbnail ? toLocalUrl(clip.thumbnail) : remoteThumb;
    if (isExternalDataRepo(clip)) return remoteThumb;
    return clip.thumbnail ? toLocalUrl(clip.thumbnail) : remoteThumb;
  }

  function updateNavButtons() {
    const idx = allClips.findIndex((c) => c.id === activeClipId);
    prevBtn.disabled = idx <= 0;
    nextBtn.disabled = idx === -1 || idx >= allClips.length - 1;
  }

  function updateUrlParam(clipId) {
    if (isFileProtocol) return;
    try {
      const url = new URL(window.location.href);
      url.searchParams.set("clip", clipId);
      window.history.replaceState({}, "", url.toString());
    } catch {
      // Ignore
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

  async function loadClip(clip, { autoplay = false, syncUrl = true } = {}) {
    if (!clip) return;
    const myToken = ++loadToken;
    activeClipId = clip.id;
    if (syncUrl) {
      updateUrlParam(clip.id);
    }
    updateNavButtons();
    highlightActivePlaylistItem();

    clipTitleEl.textContent = clip.title || clip.id;
    clipDescEl.textContent =
      clip.description || `Folder: ${clip.folder || clip.id}/ (${clip.repo || MAIN_REPO_FULL})`;
    metaResolutionEl.textContent = "Resolusi: —";
    metaDurationEl.textContent = `Durasi: ${clip.durationLabel || "—"}`;
    metaSegmentsEl.textContent = `Segmen: ${clip.segments ?? 0} (.ts)`;
    metaSizeEl.textContent = `Ukuran: ${clip.sizeMB ?? 0} MB`;
    metaSourceEl.textContent = `${clip.repo || MAIN_REPO_FULL}/${clip.src}`;
    renderTags(clip.tags);

    const posterUrl = resolveThumbnailUrl(clip);
    if (posterUrl) {
      videoEl.poster = posterUrl;
    } else {
      videoEl.removeAttribute("poster");
    }

    destroyHls();
    showStatus("Mengecek sumber (lokal / repo)...");

    const resolved = await resolveStream(clip);
    if (myToken !== loadToken) return;

    setModeBadge(resolved.mode, resolved.detail);
    showStatus(`Memuat stream (${resolved.mode})...`);

    if (window.Hls && window.Hls.isSupported()) {
      hlsInstance = new window.Hls({
        enableWorker: true,
        lowLatencyMode: false,
        autoStartLoad: true,
        startFragPrefetch: true,
        maxBufferLength: 90,
        maxMaxBufferLength: 180,
        maxBufferSize: 120 * 1000 * 1000,
        backBufferLength: 30,
        frontBufferFlushThreshold: 180,
        maxBufferHole: 0.5,
        maxFragLookUpTolerance: 0.25,
        nudgeOffset: 0.1,
        nudgeMaxRetry: 5,
        fragLoadingTimeOut: 45000,
        fragLoadingMaxRetry: 6,
        fragLoadingRetryDelay: 1000,
      });

      hlsInstance.loadSource(withCacheBust(resolved.url));
      hlsInstance.attachMedia(videoEl);

      hlsInstance.on(window.Hls.Events.FRAG_BUFFERED, () => {
        updateBufferAhead();
      });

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
            showStatus(`Error jaringan saat memuat HLS (${resolved.detail}).`, true);
          } else if (data.type === window.Hls.ErrorTypes.MEDIA_ERROR) {
            showStatus("Memulihkan error media...", true);
            hlsInstance.recoverMediaError();
          } else {
            showStatus(`Gagal memutar HLS: ${data.details}`, true);
            destroyHls();
          }
        }
      });
    } else if (videoEl.canPlayType("application/vnd.apple.mpegurl")) {
      videoEl.src = withCacheBust(resolved.url);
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
        : 'Belum ada clip.<br/>Jalankan <code>python manage.py "video.mp4" -f "nama folder"</code>.';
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

      const thumbUrl = resolveThumbnailUrl(clip);
      const remoteThumb = getRemoteThumbUrl(clip);
      if (thumbUrl) {
        const img = document.createElement("img");
        img.src = thumbUrl;
        img.alt = clip.title || clip.id;
        img.loading = "lazy";
        img.onerror = () => {
          if (remoteThumb && img.src !== remoteThumb) {
            img.src = remoteThumb;
          }
        };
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

      const repoShort = (clip.repo || MAIN_REPO_FULL).split("/").pop();
      const meta = document.createElement("div");
      meta.className = "clip-item-meta";
      meta.textContent = `${repoShort} • ${clip.segments ?? 0} seg • ${clip.sizeMB ?? 0} MB`;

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

  function formatTimestamp(sec) {
    const total = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
  }

  function isTimeBuffered(t) {
    const buf = videoEl.buffered;
    for (let i = 0; i < buf.length; i++) {
      if (buf.start(i) <= t + 0.25 && buf.end(i) >= t) {
        return true;
      }
    }
    return false;
  }

  function updateBufferAhead() {
    if (!metaBufferEl) return;
    try {
      const t = videoEl.currentTime || 0;
      const buf = videoEl.buffered;
      let ahead = 0;
      for (let i = 0; i < buf.length; i++) {
        if (buf.start(i) <= t + 0.5 && buf.end(i) >= t) {
          ahead = Math.max(0, buf.end(i) - t);
          break;
        }
      }
      metaBufferEl.textContent = `Buffer: +${Math.round(ahead)} dtk`;
    } catch {
      metaBufferEl.textContent = "Buffer: —";
    }
  }

  videoEl.addEventListener("seeking", () => {
    const t = videoEl.currentTime || 0;
    if (!isTimeBuffered(t)) {
      showStatus(`Melompat ke ${formatTimestamp(t)}...`);
    }
  });

  videoEl.addEventListener("seeked", () => {
    showStatus("");
    updateBufferAhead();
  });

  videoEl.addEventListener("playing", () => {
    showStatus("");
    updateBufferAhead();
  });

  videoEl.addEventListener("waiting", () => {
    if (!videoEl.seeking) {
      showStatus("Buffering segmen...");
    }
  });

  videoEl.addEventListener("progress", updateBufferAhead);
  videoEl.addEventListener("timeupdate", updateBufferAhead);

  videoEl.addEventListener("loadedmetadata", () => {
    if (videoEl.videoWidth && videoEl.videoHeight) {
      metaResolutionEl.textContent = `Resolusi: ${videoEl.videoWidth}×${videoEl.videoHeight}`;
    }
    updateBufferAhead();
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
          c.folder,
          c.title,
          c.description,
          c.repo,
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

  async function fetchManifest() {
    if (!isFileProtocol) {
      try {
        const resp = await fetch(withCacheBust("./clips.json"), { cache: "no-store" });
        if (resp.ok) {
          return await resp.json();
        }
      } catch {
        // fallback ke repo
      }
    }

    const repoResp = await fetch(withCacheBust(DEFAULT_REPO_RAW_BASE + "clips.json"), {
      cache: "no-store",
    });
    if (!repoResp.ok) {
      throw new Error(`HTTP ${repoResp.status}`);
    }
    return await repoResp.json();
  }

  async function fetchOptionalPreviews() {
    const urls = isFileProtocol
      ? [DEFAULT_REPO_RAW_BASE + "live_previews.json"]
      : ["./live_previews.json", DEFAULT_REPO_RAW_BASE + "live_previews.json"];
    for (const u of urls) {
      try {
        const resp = await fetch(withCacheBust(u), { cache: "no-store" });
        if (resp.ok) {
          const parsed = await resp.json();
          if (Array.isArray(parsed.clips)) return parsed.clips;
        }
      } catch {
        // Optional file, ignore if absent
      }
    }
    return [];
  }

  async function init() {
    try {
      const data = await fetchManifest();
      if (data.repo && data.repo.rawUrl) {
        repoRawBase = data.repo.rawUrl;
      }

      const mainClips = Array.isArray(data.clips) ? data.clips : [];
      const previewClips = await fetchOptionalPreviews();
      const existingIds = new Set(mainClips.map((c) => c.id));
      const merged = [
        ...mainClips,
        ...previewClips.filter((p) => p && p.id && !existingIds.has(p.id)),
      ].sort((a, b) => {
        const aSample = a.id === "sample-clip" ? 1 : 0;
        const bSample = b.id === "sample-clip" ? 1 : 0;
        if (aSample !== bSample) return aSample - bSample;
        return String(b.createdAt || "").localeCompare(String(a.createdAt || ""));
      });

      allClips = merged;
      filteredClips = [...allClips];

      clipCountBadge.textContent = `${allClips.length} Clip`;
      setModeBadge(isLocalHost ? "LOKAL" : "REPO");
      renderPlaylist(filteredClips);

      if (allClips.length > 0) {
        const params = new URLSearchParams(window.location.search);
        const requestedId = params.get("clip");
        const initial =
          allClips.find((c) => c.id === requestedId) || allClips[0];
        loadClip(initial, { autoplay: false, syncUrl: Boolean(requestedId) });
      } else {
        showStatus("Belum ada clip HLS di clips.json");
        updateNavButtons();
      }
    } catch (err) {
      clipCountBadge.textContent = "Error";
      showStatus(`Gagal memuat clips.json (${err.message})`, true);
      playlistEl.innerHTML =
        '<div class="empty-state">Gagal membaca <code>clips.json</code>.</div>';
    }
  }

  init();
})();
