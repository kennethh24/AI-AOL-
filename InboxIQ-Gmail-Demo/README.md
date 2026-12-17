# InboxIQ Gmail demo
Ekstrak folder InboxIQ-Gmail-Demo ke dalam InboxIQ-Step2. Pertahankan inbox.py, train.py dan model.json di folder induk. Aplikasi memakai model lokal terbaru.

1. Buka Start-Gmail.cmd dan pilih **Coba 3 email fiktif** untuk mengetes tampilan tanpa akun.
2. Untuk Gmail pribadi, buka Google Cloud Console dan pilih atau buat project. Aktifkan Gmail API. Pada Google Auth Platform, isi Branding dan pilih Audience External, status Testing. Tambahkan alamat Gmail uji ke daftar Test users. Di Data Access tambahkan https://www.googleapis.com/auth/gmail.readonly.
3. Di Clients buat OAuth client bertipe Desktop app. Unduh JSON. Jalankan Install-Gmail.cmd lalu simpan JSON sebagai %LOCALAPPDATA%\InboxIQ\credentials.json di laptop. File ini berada di luar proyek.
4. Jalankan kembali Start-Gmail.cmd, pilih Hubungkan Gmail, lalu selesaikan izin di browser dalam 150 detik. Pilih Analisis 10 email inbox untuk mengambil maksimal 10 pesan dan mengurutkan hasil berdasarkan prioritas.
5. Putuskan sesi membuang kredensial dari aplikasi. Untuk mencabut izin aplikasi di sisi Google, kelola koneksi aplikasi melalui akun Google. Ctrl+C menutup server.

Kredensial sesi serta hasil ditampung di memori proses. Demo satu pengguna ini mengambil subjek dan isi pesan untuk klasifikasi lokal. Teks lampiran tidak diproses. Prediksi tidak mengubah pesan Gmail atau menulis ke SQLite. Akses yang diberikan oleh scope baca mencakup mailbox walaupun demo hanya meminta 10 pesan.

Panduan Google: https://developers.google.com/workspace/gmail/api/quickstart/python
