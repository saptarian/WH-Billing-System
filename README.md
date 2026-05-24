# WMS Billing System (Sistem Tagihan Penitipan Barang)

Proyek ini adalah implementasi siap pakai untuk **Sistem Tagihan Penitipan Barang** berbasis Purchase Order (PO) sesuai dengan spesifikasi teknis pada [WH-Billing-System-Design.md](file:///g:/Dev/wms_tagihan/WH-Billing-System-Design.md). Sistem ini dibuat menggunakan **Python** dan **MySQL** untuk mengotomatisasi perhitungan stok barang tersisa pada awal setiap siklus tagihan bulanan dan menghasilkan invoice dalam format HTML modern.

---

## 1. Kebutuhan Sistem
* **Python** v3.8 atau lebih baru
* **MySQL Server** v5.7 atau v8.x
* Koneksi internet untuk menginstal paket python (pertama kali saja)

---

## 2. Instalasi & Konfigurasi

### Langkah 1: Kloning / Persiapkan Project
Pastikan berkas-berkas berikut sudah berada di satu folder kerja (misalnya `G:\Dev\wms_tagihan`):
* `requirements.txt`
* `schema.sql`
* `database.py`
* `billing_core.py`
* `invoice.py`
* `seed_data.py`
* `auto_run.py`
* `main.py`

### Langkah 2: Install Dependensi Python
Buka Command Prompt (CMD) atau PowerShell di folder project, lalu jalankan perintah:
```bash
pip install -r requirements.txt
```

### Langkah 3: Konfigurasi Database (`.env`)
Salin berkas `.env.example` menjadi `.env` lalu sesuaikan dengan kredensial MySQL lokal Anda:
```ini
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=password_mysql_anda
DB_NAME=wms_billing
```
*(Catatan: Jika Anda menggunakan user `root` tanpa password, kosongkan bagian `DB_PASSWORD`)*

### Langkah 4: Inisialisasi Database
Jalankan perintah berikut di CMD untuk membuat database `wms_billing` beserta semua tabel dan indeks yang dibutuhkan:
```bash
python main.py init-db
```

---

## 3. Dummy Dataset & Uji Skenario (`seed`)

Proyek ini dilengkapi dengan seeder otomatis yang membuat database bersih dan mengisi data pengujian berdasarkan skenario nyata yang ada dalam spesifikasi teknis:

Jalankan perintah seeding:
```bash
python main.py seed
```

### Skenario yang Terbentuk dari Seeder:
1. **Skenario 1 (PT Maju Jaya - Pallet)**
   * **13 Jan 2024**: PO masuk sejumlah **20 pallet** dengan tarif **Rp 75.000 / pallet / bulan**.
     * *DB Effect*: PO dibuat (status `active`), Siklus 1 otomatis terbuat untuk periode `13 Jan 2024 - 13 Feb 2024` dengan tagihan 20 pallet (Total Rp 1.500.000).
   * **25 Jan 2024**: Pengambilan parsial **5 pallet**. Stok sisa menjadi **15 pallet**.
   * **13 Feb 2024**: Siklus 1 berakhir. Pengecekan siklus memicu pembuatan Siklus 2 untuk periode `13 Feb 2024 - 13 Mar 2024` dengan basis tagihan **15 pallet** (Total Rp 1.125.000).
   * **28 Feb 2024**: Pembayaran Siklus 1 diselesaikan (status: `paid`).
   * **05 Mar 2024**: Pengambilan parsial **10 pallet**. Stok sisa menjadi **5 pallet**.
   * **13 Mar 2024**: Siklus 2 berakhir. Pengecekan siklus memicu pembuatan Siklus 3 untuk periode `13 Mar 2024 - 13 Apr 2024` dengan basis tagihan **5 pallet** (Total Rp 375.000).
   * **15 Mar 2024**: Pembayaran Siklus 2 diselesaikan (status: `paid`).

2. **Skenario 2 (CV Makmur Sejahtera - Kg & Stok Habis)**
   * **01 Feb 2024**: PO masuk sejumlah **1.500 kg** dengan tarif **Rp 200 / kg / bulan**.
     * *DB Effect*: PO aktif, Siklus 1 dibuat untuk periode `01 Feb 2024 - 01 Mar 2024` (Total Rp 300.000).
   * **10 Feb 2024**: Pengambilan parsial **500 kg**. Stok sisa menjadi **1.000 kg**.
   * **01 Mar 2024**: Siklus 1 berakhir, memicu pembuatan Siklus 2 untuk periode `01 Mar 2024 - 01 Apr 2024` dengan basis tagihan **1.000 kg** (Total Rp 200.000).
   * **10 Mar 2024**: Pengambilan sisa barang sebesar **1.000 kg**. Karena stok tersisa menjadi **0 kg**, status PO secara otomatis ditutup (`closed`). Tidak akan ada siklus baru yang dibuat di masa mendatang untuk PO ini.

---

## 4. Panduan Penggunaan CLI (`main.py`)

Anda dapat melakukan dan menguji seluruh alur operasi menggunakan perintah CLI interaktif berikut:

### A. Melihat Status Terkini Gudang & Tagihan
Untuk melihat tabel terformat yang berisi daftar client, PO aktif & sisa stoknya, transaksi barang keluar, dan siklus tagihan saat ini:
```bash
python main.py status
```

### B. Membuat Client Baru
```bash
python main.py client-create --name "PT Sentosa Abadi" --contact "Hendra" --phone "08987654321" --email "hendra@sentosa.com" --address "Kawasan Rungkut, Surabaya"
```

### C. Membuat Purchase Order Baru
Membuat PO baru yang secara otomatis akan menghasilkan Siklus ke-1 (`pending`) dari tanggal masuk barang selama 1 bulan penuh:
```bash
python main.py po-create --client-id 1 --po-number "PO-2026-NEW" --entry-date "2026-05-24" --service-type "pallet" --rate 50000 --qty 50 --desc "Penyimpanan Sparepart Motor" --user "admin_gudang"
```

### D. Mencatat Barang Keluar (Pengambilan)
Mencatat pengambilan barang dengan tanggal tertentu. Sistem otomatis melakukan validasi ketersediaan stok sebelum mencatat.
```bash
python main.py movement-add --po-id 3 --date "2026-05-28" --qty 10 --notes "Pengiriman ke bengkel cabang" --user "operator_adi"
```
*(Catatan: Jika sisa stok setelah transaksi ini menjadi 0, status PO otomatis berubah menjadi `closed`)*

### E. Memicu Pengecekan Siklus Secara Manual
Melakukan scanning terhadap semua PO aktif untuk melihat apakah ada siklus yang sudah berakhir per tanggal target dan perlu membuat siklus baru:
```bash
python main.py cycle-generate --date "2026-06-25"
```
*(Jika tidak menggunakan flag `--date`, sistem akan mendeteksi berdasarkan tanggal hari ini)*

### F. Pelunasan Pembayaran Tagihan
Menandai suatu siklus tagihan tertentu telah dilunasi oleh client:
```bash
python main.py pay-cycle --cycle-id 1 --user "finance_ani" --notes "Lunas via transfer Bank Mandiri"
```

### G. Pembatalan Pembayaran Tagihan
Mengembalikan status siklus tagihan dari `paid` menjadi `pending` jika terjadi kesalahan pencatatan:
```bash
python main.py unpay-cycle --cycle-id 1
```

### H. Menutup PO secara Manual
Menutup status PO agar tidak menghasilkan siklus tagihan baru lagi secara manual meskipun stok masih tersisa:
```bash
python main.py po-close --po-id 3
```

### I. Menghasilkan Dokumen Invoice HTML
Hasilkan berkas invoice HTML yang dapat dicetak/dikirimkan ke klien untuk siklus tertentu:
```bash
python main.py invoice-generate --cycle-id 1
```
Dokumen invoice yang dihasilkan akan tersimpan di dalam folder `invoices/` dengan format nama berkas:
`invoices/invoice_BC<cycle_id>_<nama_client>_<tanggal_mulai>.html`

---

## 5. Dokumen Alur & Logika Pembuatan Invoice

Invoice dibuat berdasarkan entitas **Siklus Tagihan (`billing_cycles`)**. Siklus tagihan ini bekerja dengan aturan bisnis berikut:

### Siklus Pertama (Siklus 1)
Otomatis terbuat saat PO dimasukkan dengan periode awal `entry_date` hingga 1 bulan berikutnya. Jumlah barang yang ditagih pada Siklus 1 selalu sama dengan `initial_quantity` (volume awal barang masuk), meskipun terdapat pengambilan barang di tengah-tengah periode Siklus 1 tersebut.

### Siklus Selanjutnya (Siklus N)
Di-generate saat sistem mendeteksi bahwa tanggal berjalan (today) telah mencapai atau melewati `cycle_end_date` dari siklus sebelumnya, **DAN** stok barang yang tersisa pada PO tersebut masih **di atas 0**.

**Rumus Stok Awal Siklus N:**
```
stok_awal_siklus_N = initial_quantity - SUM(quantity_out dari semua pengambilan dengan tanggal < cycle_start_date_N)
```
Sehingga, klien hanya membayar sewa penyimpanan untuk barang yang **benar-benar masih ada** di awal periode baru tersebut.

**Jumlah Tagihan:**
```
total_amount = quantity_billed × rate_per_unit
```

---

## 6. Automasi Harian Menggunakan Windows Task Scheduler

Agar perhitungan siklus tagihan baru dan pembuatan dokumen invoice berjalan otomatis setiap hari tanpa intervensi manual, kita dapat memanfaatkan **Windows Task Scheduler** dan skrip `auto_run.py`.

### Cara Kerja Skrip Automasi (`auto_run.py`)
Setiap kali skrip ini dieksekusi:
1. **Scanning**: Skrip memanggil fungsi `generate_cycles()` untuk mendeteksi semua PO berstatus `active` yang siklus sebelumnya telah jatuh tempo hari ini, lalu membuat record siklus baru ke database MySQL.
2. **Auto-Invoice**: Skrip membaca seluruh data siklus tagihan di database. Jika ada siklus tagihan yang **belum memiliki** berkas fisik HTML invoice di folder `invoices/`, skrip akan otomatis memanggil engine generator untuk mencetak berkas invoice HTML.
3. **Auditing**: Seluruh riwayat operasi, jumlah siklus baru, PO yang ditutup, dan status keberhasilan pencetakan invoice dicatat ke dalam berkas log `wms_billing_automation.log`.

---

### Langkah Konfigurasi Windows Task Scheduler

Ikuti langkah-langkah berikut untuk memasang jadwal automasi harian di Windows:

#### Langkah A: Buat Berkas Script Batch (CMD)
Buat berkas baru bernama `run_billing_automation.bat` di folder project Anda (misalnya `G:\Dev\wms_tagihan\run_billing_automation.bat`), lalu isi dengan kode berikut:

```batch
@echo off
:: Pindah ke drive dan folder project
G:
cd G:\Dev\wms_tagihan

:: Jalankan skrip automasi menggunakan interpreter Python bawaan
python auto_run.py

:: Keluar
exit
```

*(Sesuaikan huruf drive `G:` dan path `G:\Dev\wms_tagihan` dengan lokasi project di komputer Anda).*

#### Langkah B: Uji Berkas Batch
Buka Command Prompt (CMD) biasa, jalankan berkas batch tersebut untuk memastikan tidak ada error syntax:
```bash
G:\Dev\wms_tagihan\run_billing_automation.bat
```
Periksa apakah berkas log `wms_billing_automation.log` terbentuk dan mencatat aktivitas dengan sukses.

#### Langkah C: Pasang di Windows Task Scheduler
1. Buka **Task Scheduler** di Windows (Klik Start -> ketik *Task Scheduler* -> Enter).
2. Di panel bagian kanan (*Actions*), klik **Create Basic Task...**.
3. **Name**: Isi dengan `WMS Billing Automation`.
4. **Description**: Isi dengan `Menjalankan kalkulasi siklus billing dan mencetak dokumen invoice harian secara otomatis`. Klik *Next*.
5. **Trigger**: Pilih **Daily** (Harian), klik *Next*.
6. **Recur every**: Isi `1 days`.
7. **Start time**: Tentukan waktu berjalan, misalnya pukul `00:01:00` WIB (tengah malam) agar perhitungan siklus langsung terdeteksi tepat pergantian hari. Klik *Next*.
8. **Action**: Pilih **Start a program**, klik *Next*.
9. **Program/script**: Klik *Browse...* dan cari file batch yang telah dibuat tadi (`G:\Dev\wms_tagihan\run_billing_automation.bat`).
10. **Start in (optional)**: Isi dengan path folder project lengkap: `G:\Dev\wms_tagihan` *(PENTING: ini agar Python dapat melacak file `.env` dan menulis berkas log di folder yang benar).*
11. Klik *Next*, lalu centang pilihan **Open the Properties dialog for this task when I click Finish**, kemudian klik **Finish**.
12. Pada dialog Properties yang muncul:
    * Pada tab *General*, pilih opsi **Run whether user is logged on or not** agar skrip tetap berjalan meskipun komputer dalam keadaan terkunci atau tidak ada user aktif.
    * Centang opsi **Run with highest privileges** untuk menghindari masalah hak akses administratif saat menulis berkas log/invoice HTML.
13. Klik **OK**. Windows akan meminta password akun user komputer Anda untuk menyimpan konfigurasi ini.

Selesai! Sekarang sistem penagihan pergudangan Anda akan berjalan secara mandiri dan otomatis menghasilkan dokumen invoice siap cetak setiap hari.
