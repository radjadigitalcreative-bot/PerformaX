# Uji internal • belum siap produksi

Folder ini sepenuhnya terpisah dari aplikasi Android lama. Gunakan server HTTPS khusus, database kosong dan identitas aplikasi id.rdc.performaxpro. Tidak ada pekerjaan deploy otomatis. CI hanya membaca subdirektori Pro dan tidak mengambil rahasia atau mengunggah APK.

## Menjalankan

Ikuti README.md. Gunakan satu proses Uvicorn dengan lifespan aktif agar penjadwal berjalan. Jadwal diisikan dalam WIB. Pemilik mendaftarkan email Google karyawan, membuat jadwal cabang dan memberi tugas. Pengingat diperiksa setiap 15 detik selama server berjalan. Pengingat belum absen memerlukan jadwal dan berhenti setelah waktu pulang. Tugas mendesak diperingatkan sekali setelah jeda sejak ditugaskan bila masih baru atau dikerjakan. Pesan ke pemilik untuk titik lama, izin hilang dan layanan dimatikan dibedakan. Pelaporan lokasi dimatikan bergantung pada status dari HP selama layanan aktif dan terhubung. Tidak ada upaya mengambil koordinat saat layanan lokasi mati.

## Pendamping Android

Gunakan JDK 17, SDK 35 dan Gradle 8.10.2. Jalankan gradle -p android assembleDebug. Isi variabel build PRO_ORIGIN (HTTPS tanpa garis miring akhir), PROJECT_ID, APP_ID, API_KEY, SENDER_ID dari proyek Firebase Android khusus Pro. Batasi API key ke aplikasi yang sesuai. Server memakai PRO_FCM_PROJECT dan GOOGLE_APPLICATION_CREDENTIALS dari pengelola rahasia dengan izin pengiriman FCM. Jangan masukkan service account ke APK atau Git. FCM mengirim sinyal tanpa isi. Perangkat membaca pesan dari API setelah autentikasi.

Login Google via portal, buat kode perangkat, lalu tempel sekali di Android. Izinkan notifikasi dan lokasi. Aktifkan berbagi setelah masuk shift. Hanya gunakan satu pengirim lokasi per shift. Sesi pendamping 12 jam dan terpisah dari portal. Putuskan perangkat untuk keluar aplikasi pendamping. Pencabutan karyawan mematikan semua sesi. Bila layar berada di aplikasi lain, notifikasi bergantung pada izin, prioritas kanal, mode senyap dan sistem. Tugas mendesak memenuhi layar dalam aplikasi saat dibuka. Tidak meminta izin overlay atau full-screen intent untuk panggilan/alarm.

## Integrasi per aplikasi RDC

Pemilik memilih penerima, mengisi kode aplikasi serta templat dengan {pesan}, lalu membuat token. Rotasi mengganti token lama. Simpan token hanya di server sumber. Panggil POST /hooks/KODE dengan Authorization Bearer dan JSON {"event":"id-unik","body":"Ringkasan gangguan tanpa data pribadi"}. Gunakan ID yang sama saat mencoba ulang. Satu sumber hanya boleh mengirim ke daftar yang dipilih pemilik dan pemilik sendiri. Pasang pembatasan laju di proxy. Belum ada aplikasi lama yang dihubungkan. Semua kejadian masuk sebagai laporan dari sumber, tanpa penentuan otomatis oleh AI.

Untuk draf AI isi PRO_AI_URL (endpoint HTTPS chat completions), PRO_AI_KEY dan PRO_AI_MODEL. Pesan aplikasi dapat dibuka menjadi draf. Pemilik menyunting dan meninjau sebelum pengiriman. Hanya teks yang dipilih diteruskan ke model. Tanpa konfigurasi AI pesan manual tetap berfungsi.

## Pengujian rilis tersisa

Uji autentikasi Google nyata, dua HP, token FCM, layar terkunci, jaringan putus, pergantian shift, pencabutan izin, pembaruan token, pengakhiran sesi dan cadangan. Siapkan pembatasan laju, pemantauan backlog, retensi data, persetujuan privasi, kebijakan shift terlupa, dan pengujian pemulihan. Layanan Android dapat dihentikan sistem sehingga peringatan data lama menjadi cadangan. Periksa ulang hak akses untuk multi-cabang. Daftar menampilkan maksimum 100 catatan terbaru per kelompok. Tidak ada kalkulasi gaji otomatis. Lihat AUDIT.md untuk fitur lama yang masih perlu dipindahkan.

## Cakupan tahap kedua

Pemilik dapat menambah titik dan radius cabang. Pemeriksaan koordinat tunggal berlaku saat masuk pada jadwal aktif yang nama cabangnya cocok. Shift tanpa jadwal atau tanpa titik terdaftar masih diizinkan. Akurasi ditambahkan ke jarak untuk validasi konservatif. Ini belum melindungi dari GPS palsu. Cuti yang sudah disetujui pada jadwal itu meniadakan pengingat absen. Tugas harian atau mingguan dibuka setelah tenggat siklus sebelumnya, tanpa menumpuk periode yang sudah lewat. Rekap bulanan memakai tanggal catatan WIB untuk gaji, bonus, potongan, KPI, jumlah shift dan tugas yang dibuat pada periode tersebut dan selesai. Pengajuan pinjaman tidak otomatis memotong gaji. Lakukan rekonsiliasi manual sebelum pembayaran.

## Ringkasan otomatis pilihan Owner

Setiap sumber awalnya hanya meneruskan peringatan asli. Untuk mengaktifkan ringkasan tambahan centang opsi AI otomatis saat menerbitkan token sumber, setelah memastikan isi webhook boleh diteruskan ke penyedia model. Maksimum 20 kejadian unik per menit per sumber. Bila AI gagal, pesan asli tetap ada. Sumber wajib mengirim data yang sudah disaring tanpa identitas pelanggan, kredensial, isi transaksi, atau data sensitif. Pemilik bisa mencabut sumber. Perubahan pilihan penerima memerlukan rotasi token. Gunakan koneksi HTTPS dan pengelola rahasia di server aplikasi masing-masing.

## Pemeriksaan sukarela dan pinjaman

Pemeriksaan video berlangsung setelah shift dimulai dan memerlukan persetujuan. Owner membandingkan wajah dan gerakan secara manual. Tidak ada pengenalan biometrik otomatis atau jaminan anti-replay. Antrean WebM satu worker berada di RAM, maksimal 32 video. Akses berakhir setelah 15 menit atau lebih awal saat dibatalkan, ditinjau, atau shift selesai. Perangkat yang sudah memuat video bisa memiliki salinan. Jangan gunakan hasil sebagai dasar sanksi otomatis.

Hanya Owner mencatat pencairan penuh dan cicilan yang sudah diterima dengan referensi unik per pinjaman. Simulasi gaji tetap terpisah dari saldo. Tidak ada transfer dana. Cadangan SQLite lokal memakai backup.py, dua salinan terakhir. Lindungi direktori data dan cadangan. Login ditutup ketika konfigurasi OAuth belum ada.
