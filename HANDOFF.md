# HANDOFF — Catatan Pengembangan `reynardmali7/filem`

Dokumen ini merangkum seluruh arsitektur, keputusan teknis, perilaku penting, kendala yang sudah dipecahkan, serta panduan lanjut kerja di komputer atau sesi lain.

---

## 1. Gambaran Proyek & Status Terakhir

- **Repo utama (Player + Toolkit Python):** https://github.com/reynardmali7/filem (branch `main`, publik)
- **Live Player (GitHub Pages):** https://reynardmali7.github.io/filem/
- **Akun GitHub aktif:** `reynardmali7` (autentikasi via `gh auth login` + `gh auth setup-git`)
- **Identitas Git lokal repo:** `user.name = reynardmali7`, `user.email = 242872021+reynardmali7@users.noreply.github.com`
- **Seluruh tooling menggunakan Python murni** (standard library, tanpa `pip install` eksternal) + `ffmpeg` / `ffprobe` + `git` + `gh` CLI.

### Repo Penyimpanan Video (Multi-Repo Data)
Video HLS (`.m3u8`, `.ts`, `thumb.jpg`, `meta.json`) **tidak** disimpan di repo utama `filem`, melainkan di repo data terpisah agar repo player tetap super ringan (< 5 MB) dan hardisk lokal tetap kosong:

| Repo | Status Saat Ini | Isi |
|---|---|---|
| `reynardmali7/filem` | Aktif (GitHub Pages) | `index.html`, `assets/`, `scripts/`, `manage.py`, `clips.json`, `sample-clip/` |
| `reynardmali7/filem-data-1` | Kosong (~0.17 MB) | Siap dipakai jika dipanggil manual dengan `--repo filem-data-1` |
| `reynardmali7/filem-data-2` | Terisi (~9.7 GB di GitHub) | `j3332/` (`2:44:21`, 1.210 segmen `.ts`, 12.28 GB — teruji streaming lancar!) |

> **Catatan:** Auto-selector (`select_or_create_data_repo`, `always_new=True`) **selalu otomatis membuat repo `filem-data-N` baru untuk setiap film baru** (`filem-data-3`, `filem-data-4`, dst.). Resume upload terhenti tetap melanjutkan ke repo terkunci (`.upload_state.json`), dan override manual tetap bisa pakai `--repo <nama>`.

---

## 2. Setup Cepat di Komputer Baru

Prasyarat di komputer baru:
1. **Python 3.10+** (diuji di Python 3.14)
2. **Git** + **GitHub CLI (`gh`)**
3. **FFmpeg & FFprobe** (diuji di FFmpeg 6.0; script otomatis menghindari `ffmpeg` lama bawaan ImageMagick jika ada di PATH)

Langkah setup:
```powershell
# 1. Login GitHub CLI sebagai reynardmali7 & hubungkan ke Git
gh auth login -h github.com -p https -w
gh auth setup-git

# 2. Clone repo utama (sangat ringan, hanya beberapa MB)
git clone https://github.com/reynardmali7/filem.git
cd filem

# 3. Set identitas commit lokal agar cocok dengan akun reynardmali7
git config --local user.name "reynardmali7"
git config --local user.email "242872021+reynardmali7@users.noreply.github.com"

# 4. Cek status semua repo data & daftar video
python manage.py status
python manage.py list
```

---

## 3. Struktur File Penting

```text
.
├── index.html                  # UI player bersih (tanpa detail teknis)
├── clips.json                  # Registry seluruh video lintas multi-repo (single source of truth)
├── live_previews.json          # Registry opsional untuk preview video yang sedang di-upload
├── manage.py                   # CLI Python utama (entry point semua operasi)
├── README.md                   # Ringkasan pemakaian harian
├── HANDOFF.md                  # Catatan pengembangan lengkap (file ini)
├── .gitignore                  # Mengabaikan *.ts, *.m3u8 (kecuali previews/), state files, raw_videos/
├── .nojekyll                   # Nonaktifkan Jekyll di GitHub Pages agar deploy cepat
├── assets/
│   ├── style.css               # Dark cinema UI responsif
│   └── player.js               # Controller hls.js (preload, smart seek, lokal/repo auto-detect, cache-bust)
├── previews/                   # Folder opsional .m3u8 preview live (kosong jika tidak ada upload berjalan)
└── scripts/
    ├── convert_to_hls.py       # Stream-copy (-c copy) / re-encode adaptif, progress/ETA, & FFmpeg auto-resume
    ├── turbo_upload.py         # Upload Mode Turbo: shallow blobless git push biner per batch
    ├── github_api.py           # Client REST GitHub API (multi-repo selector, batched blobs, retry/backoff)
    ├── build_manifest.py       # Registry clips.json (merge remote + lokal tanpa menghapus clip remote)
    ├── deploy_git.py           # push-player dengan allowlist ketat (0 file video ikut ter-push) & GitHub Pages
    └── serve.py                # Local HTTP server dengan MIME HLS (.m3u8, .ts) & CORS
```

---

## 4. Arsitektur & Keputusan Teknis Utama

### A. Konversi Video ke HLS (`scripts/convert_to_hls.py`)
- **Default = Stream Copy (`-c copy -bsf:v h264_mp4toannexb`)**: memotong video H.264/AAC langsung tanpa re-encode (~30x–500x realtime, film 12.2 GB selesai ~5.5 menit!).
  - Jika video `h264` tapi audio non-AAC/MP3 → `-c:v copy -c:a aac`.
  - Re-encode (`libx264`) hanya aktif jika codec video bukan `h264` (misal HEVC/VP9/AV1) atau user secara eksplisit memberi `--reencode` / `--crf` / `--max-height`.
- **Target ukuran chunk `--chunk-mb 3`** (default 3 MB, clamp 2–10 detik dari bitrate `ffprobe`). Bisa dioverride dengan `--chunk-mb <MB>` atau `--segment-time <detik>`. *(Pada `-c copy`, titik potong mengikuti keyframe asli video.)*
- **Progress & ETA live**: tampil pertama kali di **1 `.ts`**, lalu tiap **10 `.ts`** (`1, 10, 20, ...`), lengkap dengan persen, kecepatan `x`, Elapsed, ETA, dan total MB.
- **FFmpeg Auto-Resume per segmen**:
  - Menyimpan `.convert_state.json`. Jika di-Ctrl+C di tengah FFmpeg, segmen selesai disimpan ke `index.m3u8` (tanpa `#EXT-X-ENDLIST`) dan 1 file `.ts` terakhir yang setengah tertulis dihapus.
  - Saat dijalankan ulang dengan perintah yang sama, FFmpeg otomatis melanjutkan dari `-ss <durasi_selesai>` + `-start_number <next>` ke `part.m3u8`, lalu Python menggabungkan ke `index.m3u8` bersih dengan `#EXT-X-DISCONTINUITY` (tanpa bug `append_list` bawaan FFmpeg!).
  - Gunakan `--force-convert` hanya jika memang sengaja ingin mengulang dari nol.

### B. Upload Multi-Repo & Zero-Local-Bloat (`scripts/turbo_upload.py` & `scripts/github_api.py`)
- **Mode Turbo (Default, `--upload-mode turbo`):**
  - Menggunakan `git clone --depth=1 --filter=blob:none --no-checkout` + `git read-tree HEAD` di `%TEMP%\filem_turbo_*` → **0 MB download video lama**, file lama di repo 100% tetap terjaga.
  - Push biner langsung (tanpa +33% base64), dengan `core.compression=0`, `pack.compression=0`, `pack.window=0`, `pack.depth=0`, `http.postBuffer=524288000`, `http.version=HTTP/1.1`.
  - Memakai **hardlink NTFS** (`os.link`, 0 MB ruang ekstra) dan mereset workspace temp setiap **3 batch** (`TURBO_REFRESH_EVERY = 3`) + `_rmtree_force` (membersihkan file read-only `.git/objects/pack` di Windows) sehingga `%TEMP%` selalu bersih 100%.
  - Batas aman default per batch: **≤ 50 file** DAN **≤ 150 MB**, serta validasi ketat **< 95 MB per file** (di bawah hard limit 100 MB GitHub).
  - Menampilkan kecepatan `MB/s` dan **ETA** per batch.
- **Mode API Fallback (`--upload-mode api`):**
  - Upload via REST `/git/blobs` per batch **≤ 25 file & ≤ 35 MB**, sudah dilengkapi auto-retry untuk `403` rate-limit, `408`, `429`, `5xx`, serta **HTML `400`** dari edge proxy GitHub.
- **Urutan Upload & Resume Aman:**
  - Urutan prioritas: `.ts` dulu (0) → `thumb.jpg` & `meta.json` (1) → `index.m3u8` paling akhir (2).
  - Setiap file dibandingkan Git blob SHA-nya dengan tree remote → file yang sudah ter-upload otomatis dilewati saat `python manage.py resume -f "<nama>"`.
  - `.upload_state.json` mengunci repo target saat upload dimulai (dan tidak pernah ikut ter-upload).
  - Sebelum `PUT clips.json` ke `reynardmali7/filem`, script selalu mengambil ulang `clips.json` & SHA terbaru agar aman dari HTTP 409 conflict.
  - Setelah tuntas, folder lokal otomatis dihapus (pakai `--keep-local` untuk mempertahankan lokal).

### C. Web Player (`index.html`, `assets/player.js`, `assets/style.css`)
- **Tampilan bersih tanpa detail teknis:** semua info teknis (`Sumber`, `Buffer`, `Segmen`, `Ukuran`, `URL .m3u8`, badge `LOKAL/REPO`, info repo di playlist) sudah disembunyikan sesuai permintaan user.
- **Deteksi otomatis Lokal vs Repo:**
  - Di `localhost` / LAN (`python manage.py serve`): cek file lokal dulu; jika ada putar lokal, jika sudah dihapus otomatis putar dari `remoteUrl` (`raw.githubusercontent.com` mengirim `Access-Control-Allow-Origin: *` & `video/mp2t`).
  - Di GitHub Pages (`reynardmali7.github.io/filem/`) atau `file://`: otomatis putar dari repo masing-masing clip.
- **Preload & Smart Seek (teruji lancar pada chunk ~10 MB):**
  - Mulai play instan begitu **chunk #1** selesai download (`autoStartLoad: true`).
  - Sambil diputar, preload otomatis 90–180 detik ke depan (`maxBufferLength: 90`, `maxMaxBufferLength: 180`, `maxBufferSize: 120 MB`, `startFragPrefetch: true`, `backBufferLength: 30`).
  - Saat slider digeser: abort download lama, fokus download chunk tujuan, plus `frontBufferFlushThreshold: 180`, `maxBufferHole: 0.5`, `nudgeMaxRetry: 5`.
- **Anti-Stale Cache:** query `?t=<timestamp>` ditambahkan khusus pada `clips.json`, `live_previews.json`, dan `.m3u8` (tidak pada `.ts` agar segmen video tetap ter-cache).
- **URL bersih & urutan clip:** mengunjungi root `/` tidak me-rewrite URL ke `?clip=...`; clip terbaru/asli selalu tampil di atas `sample-clip`.

---

## 5. Daftar Perintah Harian (`manage.py`)

```powershell
# Upload 1 video (potong cepat -c copy -> Upload Turbo -> update clips.json -> hapus lokal)
python manage.py "D:\path\video.mp4" -f "nama folder"

# Opsi populer:
python manage.py "video.mp4" -f "clip1" --chunk-mb 2 --batch-mb 100
python manage.py "video.mp4" -f "clip1" --repo filem-data-1
python manage.py "video.mp4" -f "clip1" --keep-local
python manage.py "video.mp4" -f "clip1" --reencode --crf 24 --max-height 720
python manage.py "video.mp4" -f "clip1" --upload-mode api

# Resume setelah Ctrl+C (baik setelah FFmpeg atau di tengah upload batch)
python manage.py resume -f "nama folder"

# Preview live saat upload video besar masih berjalan (read-only ke repo data)
python manage.py preview -f "nama folder"

# Pantau progress konversi FFmpeg dari terminal terpisah (read-only)
python manage.py watch -f "nama folder" --total 500

# Kelola & cek status
python manage.py serve                  # Preview lokal di http://127.0.0.1:8000/
python manage.py list                   # Daftar semua clip & repo penyimpanannya
python manage.py status                 # Kapasitas semua repo filem-data-* & disk lokal
python manage.py sync                   # Sinkronkan clips.json dari GitHub
python manage.py delete -f "nama"       # Hapus clip dari repo GitHub & clips.json
python manage.py cleanup                # Hapus sisa folder lokal yang sudah ada di GitHub
python manage.py push-player -m "pesan" # Push HANYA kode player/script (allowlist ketat, 0 video)
```

---

## 6. Jebakan (Pitfalls) yang Sudah Dipecahkan — Jangan Ulangi!

1. **`push-player` dilarang memakai `git add -A`:** sebelumnya sempat men-stage folder `.ts` lokal ke repo utama `filem`. Sekarang `push_player_only()` di `scripts/deploy_git.py` memakai `PLAYER_ALLOWLIST` ketat + guard anti-`.ts`/`.m3u8` + `.gitignore`.
2. **Jangan gabung `-hls_flags append_list` dengan `-start_number` di FFmpeg:** FFmpeg 6.0 menjumlahkan `start_number` di atas jumlah segmen lama sehingga penomoran melompat. Solusi yang sudah dipakai: tulis `part.m3u8` terpisah lalu merge bersih di Python.
3. **Selalu drain `stderr` saat membaca `stdout` FFmpeg `-progress pipe:1`:** mencegah deadlock pipe buffer di Windows.
4. **GitHub REST API kadang mengembalikan HTML `400 Bad Request` saat upload besar:** bukan bug kode melainkan edge proxy drop → sudah di-handle auto-retry di `scripts/github_api.py`.
5. **Packfile `.git/objects/pack` bersifat read-only di Windows:** selalu hapus temp clone memakai `_rmtree_force` (`os.chmod(..., stat.S_IWRITE)`).
6. **Jangan mengubah `clips.json` di repo utama saat proses upload lama masih berjalan** *(untuk script versi terbaru sudah aman karena `clips.json` diambil ulang SHA-nya tepat sebelum `PUT`)*.
7. **Setelah update `index.html` atau `assets/player.js`**, naikkan query `?v=N` di `index.html` agar browser tidak memakai cache JS/CSS lama.
8. **Dilarang memakai `git commit` pada shallow blobless clone (`--filter=blob:none`) di `scripts/turbo_upload.py`:** `git commit` memanggil `write-tree` tanpa `--missing-ok`, yang memicu promisor lazy-fetch dan mengunduh ulang seluruh `.ts` lama setiap kali workspace di-reset (menyebabkan timeout 180s mulai batch ke-10). Wajib gunakan plumbing `git write-tree --missing-ok` + `git commit-tree` + `git update-ref` dengan `GIT_NO_LAZY_FETCH=1`.

---

## 7. Ide Pengembangan Lanjutan (Backlog Opsional)

- **Batch folder / antrian multi-video:** `python manage.py batch "D:\folder_video"` untuk memproses beberapa `.mp4` berurutan secara otomatis dengan Mode Turbo + auto-cleanup tiap selesai 1 video.
- **Edit metadata / judul / poster / kategori (tags) & filter kategori di UI:** agar mudah mengelompokkan koleksi video yang makin banyak.
- **Hapus `sample-clip`** dari `reynardmali7/filem` jika sudah tidak diperlukan lagi (`python manage.py delete -f sample-clip`).
- **Ingat posisi terakhir ditonton (`localStorage`):** otomatis lanjut di menit terakhir per video saat halaman dibuka ulang.
- **Mode pemilihan repo kosong otomatis:** opsi agar `select_or_create_data_repo` juga mengecek repo lama yang masih kosong (seperti `filem-data-1`) sebelum membuat `filem-data-3`.
- **Proteksi akses / PIN sederhana (client-side) atau tampilan grid kartu** jika koleksi sudah puluhan video.
