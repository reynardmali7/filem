# FILEM — HLS Video Clip Player (Python Toolkit)

Player video clip berbasis **HLS (`.m3u8` + `.ts`)** dengan `index.html` di root repo dan data video clip tersimpan rapi di subfolder `clips/<nama-clip>/`. Seluruh workflow konversi video, scan playlist, preview server lokal, dan deploy Git dikelola dengan **Python**.

## Struktur Folder

```text
.
├── index.html               # Halaman utama HLS Video Clip Player
├── clips.json               # Manifest playlist otomatis (dibuat oleh Python)
├── manage.py                # CLI Python utama
├── assets/
│   ├── style.css            # Styling dark cinema UI
│   └── player.js            # Kontrol player (hls.js + fallback Safari)
├── scripts/
│   ├── convert_to_hls.py    # Convert video (.mp4/.mkv/dll) -> .m3u8 + .ts + thumb.jpg
│   ├── build_manifest.py    # Auto-scan clips/*/*.m3u8 -> clips.json
│   ├── serve.py             # Local HTTP server dengan MIME HLS & CORS
│   └── deploy_git.py        # Cek ukuran file (<100MB), commit, push, & GitHub Pages
└── clips/
    └── <nama-clip>/
        ├── index.m3u8       # Playlist HLS
        ├── seg_000.ts       # Segmen video HLS
        ├── thumb.jpg        # Thumbnail otomatis (opsional)
        └── meta.json        # Judul, deskripsi, tag (opsional)
```

## Perintah Python (`manage.py`)

1. **Konversi 1 file video menjadi HLS:**
   ```powershell
   python manage.py convert "path\ke\video.mp4" --title "Judul Clip" --desc "Deskripsi singkat" --tags "aksi,hd"
   ```

2. **Konversi semua video di satu folder sekaligus:**
   ```powershell
   python manage.py batch raw_videos
   ```

3. **Jika sudah punya folder `.m3u8` + `.ts` siap pakai:**
   Cukup taruh folder clip ke dalam `clips/<nama-clip>/`, lalu jalankan:
   ```powershell
   python manage.py scan
   ```
   Script akan otomatis membaca durasi, jumlah segmen `.ts`, dan thumbnail lalu memperbarui `clips.json`.

4. **Buat video sample uji coba:**
   ```powershell
   python manage.py sample --slug sample-clip --duration 12
   ```

5. **Preview lokal di browser:**
   ```powershell
   python manage.py serve --port 8000
   ```

6. **Commit & push ke GitHub (otomatis scan `clips.json` + cek limit 100 MB):**
   ```powershell
   python manage.py push -m "Tambah video clip baru"
   ```

7. **Aktifkan / cek URL GitHub Pages:**
   ```powershell
   python manage.py pages
   ```
