(() => {
  "use strict";

  const MAIN_REPO_FULL = "reynardmali7/filem";
  const DEFAULT_REPO_RAW_BASE =
    "https://raw.githubusercontent.com/reynardmali7/filem/main/";
  const BASE_PAGE_TITLE = "FILEM — Video Player";

  const brandHome = document.getElementById("brandHome");
  const backToGalleryBtn = document.getElementById("backToGalleryBtn");
  const galleryViewEl = document.getElementById("galleryView");
  const galleryGridEl = document.getElementById("galleryGrid");
  const gallerySearchInput = document.getElementById("gallerySearchInput");
  const playerViewEl = document.getElementById("playerView");

  const videoEl = document.getElementById("videoPlayer");
  const statusEl = document.getElementById("playerStatus");
  const clipCountBadge = document.getElementById("clipCountBadge");
  const clipTitleEl = document.getElementById("clipTitle");
  const clipDescEl = document.getElementById("clipDescription");
  const metaDurationEl = document.getElementById("metaDuration");
  const clipTagsEl = document.getElementById("clipTags");
  const playlistEl = document.getElementById("playlistContainer");
  const searchInput = document.getElementById("searchInput");
  const prevBtn = document.getElementById("prevBtn");
  const nextBtn = document.getElementById("nextBtn");
  const autoNextToggle = document.getElementById("autoNextToggle");
  const qualitySelect = document.getElementById("qualitySelect");
  const copyLinkBtn = document.getElementById("copyLinkBtn");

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

  function withCacheBust(url) {
    const sep = url.includes("?") ? "&" : "?";
    return `${url}${sep}t=${Date.now()}`;
  }

  function isPlayerOpen() {
    return !playerViewEl.classList.contains("hidden");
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

  function stopPlayback() {
    loadToken++;
    destroyHls();
    try {
      videoEl.pause();
    } catch {
      // Ignore
    }
    videoEl.removeAttribute("src");
    videoEl.removeAttribute("poster");
    try {
      videoEl.load();
    } catch {
      // Ignore
    }
    showStatus("");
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

  async function resolveStream(clip) {
    const localUrl = toLocalUrl(clip.src);
    const remoteUrl = getRemoteStreamUrl(clip);

    if (isFileProtocol) {
      return remoteUrl;
    }

    if (isLocalHost) {
      if (await urlExists(localUrl)) {
        return localUrl;
      }
      return remoteUrl;
    }

    if (isExternalDataRepo(clip)) {
      return remoteUrl;
    }

    if (await urlExists(localUrl)) {
      return localUrl;
    }
    return remoteUrl;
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

  function updateUrlParam(clipId, { pushHistory = false } = {}) {
    if (isFileProtocol) return;
    try {
      const url = new URL(window.location.href);
      const current = url.searchParams.get("clip");
      if (clipId) {
        if (current === clipId) return;
        url.searchParams.set("clip", clipId);
      } else {
        if (current === null) return;
        url.searchParams.delete("clip");
      }
      if (pushHistory) {
        window.history.pushState({ clip: clipId || null }, "", url.toString());
      } else {
        window.history.replaceState({ clip: clipId || null }, "", url.toString());
      }
    } catch {
      // Ignore
    }
  }

  function openGallery({ syncUrl = true, pushHistory = true } = {}) {
    stopPlayback();
    activeClipId = null;
    playerViewEl.classList.add("hidden");
    galleryViewEl.classList.remove("hidden");
    backToGalleryBtn.classList.add("hidden");
    document.title = BASE_PAGE_TITLE;
    highlightActivePlaylistItem();
    updateNavButtons();
    if (syncUrl) {
      updateUrlParam(null, { pushHistory });
    }
  }

  function openPlayer(clip, { autoplay = true, syncUrl = true, pushHistory = true } = {}) {
    if (!clip) return;
    const wasGallery = !isPlayerOpen();
    galleryViewEl.classList.add("hidden");
    playerViewEl.classList.remove("hidden");
    backToGalleryBtn.classList.remove("hidden");
    if (wasGallery) {
      window.scrollTo({ top: 0, behavior: "instant" });
    }
    loadClip(clip, { autoplay, syncUrl, pushHistory });
  }

  function renderTags(tags) {
    clipTagsEl.innerHTML = "";
    if (!Array.isArray(tags) || tags.length === 0) {
      clipTagsEl.classList.add("hidden");
      return;
    }
    for (const tag of tags) {
      const span = document.createElement("span");
      span.className = "tag";
      span.textContent = `#${tag}`;
      clipTagsEl.appendChild(span);
    }
    clipTagsEl.classList.remove("hidden");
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
      opt.textContent = lvl.height ? `${lvl.height}p` : `Level ${idx + 1}`;
      qualitySelect.appendChild(opt);
    });

    qualitySelect.value = "-1";
    qualitySelect.classList.remove("hidden");
  }

  async function loadClip(clip, { autoplay = false, syncUrl = true, pushHistory = false } = {}) {
    if (!clip) return;
    const myToken = ++loadToken;
    activeClipId = clip.id;
    if (syncUrl) {
      updateUrlParam(clip.id, { pushHistory });
    }
    updateNavButtons();
    highlightActivePlaylistItem();

    const displayTitle = clip.title || clip.id;
    document.title = `${displayTitle} — FILEM`;
    clipTitleEl.textContent = displayTitle;
    const desc = (clip.description || "").trim();
    if (desc) {
      clipDescEl.textContent = desc;
      clipDescEl.classList.remove("hidden");
    } else {
      clipDescEl.textContent = "";
      clipDescEl.classList.add("hidden");
    }
    metaDurationEl.textContent = `Durasi: ${clip.durationLabel || "—"}`;
    renderTags(clip.tags);

    const posterUrl = resolveThumbnailUrl(clip);
    if (posterUrl) {
      videoEl.poster = posterUrl;
    } else {
      videoEl.removeAttribute("poster");
    }

    destroyHls();
    showStatus("Memuat video...");

    const streamUrl = await resolveStream(clip);
    if (myToken !== loadToken) return;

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

      hlsInstance.loadSource(withCacheBust(streamUrl));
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
            showStatus("Gangguan jaringan saat memuat video.", true);
          } else if (data.type === window.Hls.ErrorTypes.MEDIA_ERROR) {
            showStatus("Memulihkan pemutaran...", true);
            hlsInstance.recoverMediaError();
          } else {
            showStatus("Gagal memutar video.", true);
            destroyHls();
          }
        }
      });
    } else if (videoEl.canPlayType("application/vnd.apple.mpegurl")) {
      videoEl.src = withCacheBust(streamUrl);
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
      showStatus("Browser ini tidak mendukung pemutaran video.", true);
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

  function createThumbImage(clip) {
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
      return img;
    }
    const fallback = document.createElement("span");
    fallback.className = "thumb-fallback";
    fallback.textContent = "▶";
    return fallback;
  }

  function renderGallery(clips) {
    galleryGridEl.innerHTML = "";
    if (!clips.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = allClips.length
        ? "Tidak ada video yang cocok dengan pencarian."
        : "Belum ada video.";
      galleryGridEl.appendChild(empty);
      return;
    }

    for (const clip of clips) {
      const card = document.createElement("button");
      card.type = "button";
      card.className = "tile-card";
      card.dataset.clipId = clip.id;
      card.setAttribute("role", "listitem");

      const thumb = document.createElement("div");
      thumb.className = "tile-thumb";
      thumb.appendChild(createThumbImage(clip));

      const playOverlay = document.createElement("div");
      playOverlay.className = "tile-play-badge";
      playOverlay.setAttribute("aria-hidden", "true");
      const playCircle = document.createElement("span");
      playCircle.textContent = "▶";
      playOverlay.appendChild(playCircle);
      thumb.appendChild(playOverlay);

      const dur = document.createElement("span");
      dur.className = "thumb-duration";
      dur.textContent = clip.durationLabel || "00:00";
      thumb.appendChild(dur);

      const body = document.createElement("div");
      body.className = "tile-body";

      const title = document.createElement("div");
      title.className = "tile-title";
      title.textContent = clip.title || clip.id;

      body.appendChild(title);
      card.appendChild(thumb);
      card.appendChild(body);
      card.addEventListener("click", () =>
        openPlayer(clip, { autoplay: true, syncUrl: true, pushHistory: true })
      );

      galleryGridEl.appendChild(card);
    }
  }

  function renderPlaylist(clips) {
    playlistEl.innerHTML = "";
    if (!clips.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = allClips.length
        ? "Tidak ada video yang cocok dengan pencarian."
        : "Belum ada video.";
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
      thumbWrap.appendChild(createThumbImage(clip));

      const dur = document.createElement("span");
      dur.className = "thumb-duration";
      dur.textContent = clip.durationLabel || "00:00";
      thumbWrap.appendChild(dur);

      const body = document.createElement("div");
      body.className = "clip-item-body";

      const title = document.createElement("div");
      title.className = "clip-item-title";
      title.textContent = clip.title || clip.id;

      body.appendChild(title);
      btn.appendChild(thumbWrap);
      btn.appendChild(body);
      btn.addEventListener("click", () =>
        openPlayer(clip, { autoplay: true, syncUrl: true, pushHistory: false })
      );

      playlistEl.appendChild(btn);
    }

    highlightActivePlaylistItem();
  }

  function applyFilter(queryText) {
    const q = (queryText || "").trim().toLowerCase();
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
    renderGallery(filteredClips);
    renderPlaylist(filteredClips);
  }

  function stepClip(delta) {
    const idx = allClips.findIndex((c) => c.id === activeClipId);
    const nextIdx = idx + delta;
    if (nextIdx >= 0 && nextIdx < allClips.length) {
      openPlayer(allClips[nextIdx], { autoplay: true, syncUrl: true, pushHistory: false });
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

  videoEl.addEventListener("seeking", () => {
    const t = videoEl.currentTime || 0;
    if (!isTimeBuffered(t)) {
      showStatus(`Melompat ke ${formatTimestamp(t)}...`);
    }
  });

  videoEl.addEventListener("seeked", () => {
    showStatus("");
  });

  videoEl.addEventListener("playing", () => {
    showStatus("");
  });

  videoEl.addEventListener("waiting", () => {
    if (!videoEl.seeking) {
      showStatus("Buffering...");
    }
  });

  videoEl.addEventListener("ended", () => {
    if (autoNextToggle.checked) {
      stepClip(1);
    }
  });

  brandHome.addEventListener("click", (e) => {
    e.preventDefault();
    if (isPlayerOpen()) {
      openGallery({ syncUrl: true, pushHistory: true });
    }
  });

  backToGalleryBtn.addEventListener("click", () => {
    openGallery({ syncUrl: true, pushHistory: true });
  });

  prevBtn.addEventListener("click", () => stepClip(-1));
  nextBtn.addEventListener("click", () => stepClip(1));

  qualitySelect.addEventListener("change", () => {
    if (hlsInstance) {
      hlsInstance.currentLevel = Number(qualitySelect.value);
    }
  });

  gallerySearchInput.addEventListener("input", () => {
    if (searchInput.value !== gallerySearchInput.value) {
      searchInput.value = gallerySearchInput.value;
    }
    applyFilter(gallerySearchInput.value);
  });

  searchInput.addEventListener("input", () => {
    if (gallerySearchInput.value !== searchInput.value) {
      gallerySearchInput.value = searchInput.value;
    }
    applyFilter(searchInput.value);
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
      window.prompt("Salin tautan video:", url);
    }
  });

  window.addEventListener("popstate", () => {
    const requestedId = new URLSearchParams(window.location.search).get("clip");
    if (requestedId) {
      const found = allClips.find((c) => c.id === requestedId);
      if (found) {
        openPlayer(found, { autoplay: false, syncUrl: false, pushHistory: false });
        return;
      }
    }
    openGallery({ syncUrl: false, pushHistory: false });
  });

  document.addEventListener("keydown", (e) => {
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (!isPlayerOpen()) return;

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

      clipCountBadge.textContent = `${allClips.length} Video`;
      renderGallery(filteredClips);
      renderPlaylist(filteredClips);

      const params = new URLSearchParams(window.location.search);
      const requestedId = params.get("clip");
      const matched = requestedId
        ? allClips.find((c) => c.id === requestedId)
        : null;

      if (matched) {
        openPlayer(matched, { autoplay: false, syncUrl: false, pushHistory: false });
      } else {
        openGallery({ syncUrl: false, pushHistory: false });
      }
    } catch {
      clipCountBadge.textContent = "Error";
      showStatus("Gagal memuat daftar video.", true);
      galleryGridEl.innerHTML =
        '<div class="empty-state">Gagal memuat daftar video.</div>';
      playlistEl.innerHTML =
        '<div class="empty-state">Gagal memuat daftar video.</div>';
    }
  }

  init();
})();
