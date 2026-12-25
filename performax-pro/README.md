# Performax Pro · pilot web
> Untuk fitur tambahan, konfigurasi notifikasi, dan status pengujian baca [RELEASE.md](RELEASE.md).

Jalankan hanya folder ini sebagai aplikasi terpisah. Folder Android, database, dan fungsi di luar folder ini adalah milik versi lama. Jangan jalankan skrip rilis lama. Tidak ada sinkronisasi, impor akun, atau perubahan data produksi.

## Menjalankan
Gunakan Python 3.12, paket Debian libjs-leaflet, dan virtualenv. Pasang dependensi dengan `pip install -r requirements.txt`. Uji dengan `python -m unittest -v` tanpa kredensial. Gunakan direktori data privat di luar web root, umask 077. Pasang variabel lewat pengelola rahasia, jangan simpan di Git.

- PRO_DB menunjuk file SQLite baru, contoh /srv/performax-pro/data/team.db. Pilot satu perusahaan dan satu worker.
- PRO_OWNER berupa alamat Gmail atau Google Workspace pemilik. Dibaca hanya saat membuat akun pertama pada basis data kosong.
- PRO_ORIGIN berupa origin HTTPS khusus tanpa path. Daftarkan origin ditambah /callback sebagai redirect URI di klien Google OAuth jenis Web.
- GOOGLE_CLIENT_ID dan GOOGLE_CLIENT_SECRET khusus Pro. Jangan gunakan kunci aplikasi lama.

Jalankan `uvicorn api:app --host 127.0.0.1 --port 8321 --workers 1 --no-access-log` di lingkungan uji terpisah. Gunakan reverse proxy HTTPS dengan buffering SSE mati, timeout lebih dari 30 detik, pembatasan permintaan, dan tanpa pencatatan query OAuth. Data sesi berada di server, cookie Secure wajib HTTPS. Peta memakai tile OpenStreetMap. Permintaan tile mengungkap area tampilan dan IP admin kepada penyedia. Evaluasi penyedia tile internal sebelum produksi.

## Uji penerimaan
1. Pemilik masuk, mendaftarkan email. Akun yang tidak terdaftar harus ditolak. Login pertama mengikat sub Google. Akun Google dengan email pihak ketiga di luar Gmail dan Workspace belum didukung.
2. Karyawan mulai shift lalu centang izin berbagi. Periksa waktu, titik dan akurasi di peta pemilik. Geser lokasi perangkat uji. Browser mengirim saat ada perubahan maksimal sekali per lima detik. SSE memberi tahu admin, pemeriksaan tambahan setiap 15 detik.
3. Putuskan jaringan, cabut izin, dan kunci layar pada perangkat uji. Data lebih dari 60 detik ditandai lama pada pembaruan berikutnya. Browser tidak bisa membedakan semua penyebab sinyal hilang. Koneksi terputus atau tab tertutup tidak otomatis mengakhiri shift.
4. Hentikan berbagi atau akhiri shift untuk menghapus titik. Keluar juga mengakhiri shift. Riwayat 100 shift terakhir menampilkan waktu. Riwayat rute opsional disimpan hingga tujuh hari di database aktif. Salinan cadangan dapat bertahan lebih lama. Jika pekerja lupa keluar, titik terakhir bisa tersimpan sampai shift diakhiri atau akun dicabut.
5. Cabut akses lewat admin. Akun ditandai nonaktif agar email tidak bisa otomatis didaftarkan lagi. Sesi dicabut, shift ditutup, riwayat jam kerja tetap ada.

## Batas rilis
Belum untuk penggajian atau pembuktian kehadiran. Koordinat browser berasal dari perangkat dan belum memiliki pemeriksaan anti-pemalsuan. Sebelum produksi uji Google asli, dua HP, kebijakan privasi, batas shift dan retensi, backup serta pemulihan, beban, isolasi per cabang dan persetujuan karyawan. Perlu aplikasi Android dengan indikator berbagi aktif untuk pembaruan latar belakang. Lihat AUDIT.md untuk cakupan migrasi.
