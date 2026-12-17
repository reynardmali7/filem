# FILEM — Simple HLS Video Clip Player (Python)

Player HLS (`.m3u8` + `.ts`) sederhana. Setiap video clip tersimpan langsung di subfolder root repo (`<nama folder>/`).

## Cara Pakai (1 Perintah)

Konversi video ke HLS di `<nama folder>/`, perbarui `clips.json`, dan langsung upload ke `https://github.com/reynardmali7/filem/<nama folder>`:

```powershell
python manage.py "video.mp4" -f "nama folder"
```

Opsi tambahan:
- `--title "Judul Clip"` — atur judul yang tampil di player
- `--no-push` — konversi lokal saja tanpa upload ke GitHub
- `--max-height 1080` — ubah resolusi maksimal (default `720`, isi `0` untuk ukuran asli)

## Preview Lokal vs Repo (Otomatis)

Player di `index.html` otomatis mendeteksi sumbernya:
- **Lokal** (`python manage.py serve`): jika folder clip ada di lokal, langsung putar dari **LOKAL** (`● LOKAL`).
- **Repo / GitHub Pages** (`https://reynardmali7.github.io/filem/`) atau dibuka langsung via `file://`: otomatis putar dari **REPO** (`● REPO`).

```powershell
# Preview di lokal (otomatis buka browser & putar lokal)
python manage.py serve
```

## Perintah Tambahan

```powershell
python manage.py scan                  # Scan ulang semua folder .m3u8 -> clips.json
python manage.py push -m "pesan"       # Upload perubahan ke GitHub
python manage.py sample -f "tes-clip"  # Buat clip uji coba HLS
python manage.py pages                 # Cek status GitHub Pages
```
