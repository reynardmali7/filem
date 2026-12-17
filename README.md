# FILEM — HLS Video Clip Player (Multi-Repo & Zero-Local-Bloat)

Player HLS (`.m3u8` + `.ts`) sederhana berbasis Python dengan penyimpanan **multi-repo otomatis** (`filem-data-1`, `filem-data-2`, ...) dan **upload via GitHub API per batch** agar komputer lokal tidak penuh.

## Cara Pakai (1 Perintah)

```powershell
python manage.py "video.mp4" -f "nama folder"
```

Yang dilakukan secara otomatis:
1. **Durasi segmen HLS adaptif** (`ffprobe` + `ffmpeg`): video panjang otomatis memakai segmen lebih panjang (6s / 10s / 15s / 20s) agar jumlah file `.ts` tetap ringkas dan setiap file jauh di bawah batas 100 MB GitHub.
2. **Multi-Repo otomatis**: cek kapasitas repo data aktif (`reynardmali7/filem-data-N`). Jika akan melewati **700 MB** atau **2.500 file**, otomatis membuat repo baru `filem-data-(N+1)`.
3. **Upload aman per batch** (via GitHub API, tanpa membengkakkan `.git` lokal): setiap batch dibatasi **≤ 25 file** dan **≤ 35 MB**, dengan retry/backoff otomatis dan skip file yang sudah identik (aman dilanjutkan bila koneksi putus).
4. **Update `clips.json`** di repo utama `reynardmali7/filem` secara otomatis.
5. **Auto-hapus folder lokal** setelah upload selesai agar hardisk PC tetap kosong (tambahkan `--keep-local` jika ingin tetap menyimpan salinan lokal).

### Opsi Tambahan
```powershell
python manage.py "video.mp4" -f "clip-hd" --keep-local
python manage.py "video.mp4" -f "clip-kecil" --crf 26 --max-height 480
python manage.py "video.mp4" -f "clip-besar" --batch-files 15 --batch-mb 25
python manage.py "video.mp4" -f "tes-lokal" --no-push
```

## Perintah Pengelolaan

```powershell
python manage.py serve                 # Preview lokal (otomatis play lokal jika ada, else dari repo)
python manage.py list                  # Lihat semua clip & repo penyimpanannya
python manage.py status                # Cek kapasitas semua repo filem-data-* & disk lokal
python manage.py sync                  # Tarik clips.json terbaru dari GitHub
python manage.py delete -f "nama"      # Hapus clip dari repo GitHub & clips.json
python manage.py cleanup               # Hapus sisa folder clip lokal yang sudah aman di GitHub
python manage.py push-player -m "msg"  # Push perubahan kode player/script ke repo utama
```

## Play Lokal vs Repo (Otomatis)
- **Server lokal (`python manage.py serve`)**: cek folder lokal dulu → jika ada langsung putar **LOKAL** (`● LOKAL`), jika sudah dihapus lokal otomatis putar dari **REPO** (`● REPO`).
- **GitHub Pages (`https://reynardmali7.github.io/filem/`)** atau double-click `index.html`: otomatis putar dari **REPO** masing-masing clip (`filem-data-1`, `filem-data-2`, dst.).
