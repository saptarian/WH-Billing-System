# Sistem Tagihan Penitipan Barang — Technical Design Document

---

## 1. RINGKASAN SISTEM

Sistem ini mengelola **siklus tagihan penitipan barang** berbasis Purchase Order (PO). Setiap PO merepresentasikan satu batch barang yang masuk pada waktu tertentu, dengan tagihan dihitung per siklus bulanan berdasarkan stok yang tersisa di setiap periode.

```
CLIENT → PO Masuk → Siklus Otomatis → Invoice → Pembayaran
              ↓
         Barang Keluar (partial) → Stok berkurang → Siklus berikutnya dihitung ulang
```

---

## 2. DATABASE DESIGN

### Entitas & Relasi

```
┌─────────────────┐         ┌─────────────────────┐         ┌────────────────────┐
│    CLIENTS       │  1:N    │      PURCHASE_ORDERS │  1:N    │  GOODS_MOVEMENTS   │
│─────────────────│◄────────│─────────────────────│◄────────│────────────────────│
│ id (PK)         │         │ id (PK)             │         │ id (PK)            │
│ name            │         │ client_id (FK)       │         │ po_id (FK)         │
│ contact         │         │ po_number           │         │ movement_date      │
│ address         │         │ entry_date          │         │ quantity_out       │
│ created_at      │         │ service_type        │         │ notes              │
└─────────────────┘         │ rate_per_unit       │         │ created_by         │
                            │ initial_quantity    │         │ created_at         │
                            │ status              │         └────────────────────┘
                            │ description         │
                            │ created_at          │         ┌────────────────────┐
                            └─────────────────────┘  1:N   │   BILLING_CYCLES   │
                                        │                ◄──│────────────────────│
                                        │                   │ id (PK)            │
                                        └─────────────────► │ po_id (FK)         │
                                                            │ cycle_number       │
                                                            │ cycle_start_date   │
                                                            │ cycle_end_date     │
                                                            │ quantity_billed    │
                                                            │ rate_per_unit      │
                                                            │ total_amount       │
                                                            │ status             │
                                                            │ paid_at            │
                                                            │ created_at         │
                                                            └────────────────────┘
```

---

### 2.1 Tabel: `clients`

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| `id` | UUID / BIGINT | PK, AUTO | Identitas unik client |
| `name` | VARCHAR(255) | NOT NULL | Nama perusahaan/client |
| `contact_person` | VARCHAR(255) | NULLABLE | Nama PIC |
| `phone` | VARCHAR(50) | NULLABLE | Nomor telepon |
| `email` | VARCHAR(255) | NULLABLE | Alamat email |
| `address` | TEXT | NULLABLE | Alamat lengkap |
| `created_at` | TIMESTAMP | DEFAULT NOW | Waktu pendaftaran |

---

### 2.2 Tabel: `purchase_orders`

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| `id` | UUID / BIGINT | PK, AUTO | Identitas unik PO |
| `client_id` | UUID / BIGINT | FK → clients.id | Pemilik barang |
| `po_number` | VARCHAR(100) | UNIQUE, NOT NULL | Nomor PO (human-readable) |
| `entry_date` | DATE | NOT NULL | Tanggal barang masuk gudang |
| `service_type` | ENUM('pallet','kg') | NOT NULL | Jenis perhitungan |
| `rate_per_unit` | DECIMAL(15,2) | NOT NULL | Tarif per unit per bulan (Rp) |
| `initial_quantity` | DECIMAL(15,3) | NOT NULL | Jumlah awal masuk |
| `description` | TEXT | NULLABLE | Deskripsi/keterangan barang |
| `status` | ENUM('active','closed') | DEFAULT 'active' | Status PO |
| `created_by` | VARCHAR(100) | NULLABLE | User yang input |
| `created_at` | TIMESTAMP | DEFAULT NOW | Waktu pencatatan |
| `updated_at` | TIMESTAMP | AUTO UPDATE | Waktu update terakhir |

---

### 2.3 Tabel: `goods_movements`

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| `id` | UUID / BIGINT | PK, AUTO | Identitas unik movement |
| `po_id` | UUID / BIGINT | FK → purchase_orders.id | PO asal barang |
| `movement_date` | DATE | NOT NULL | Tanggal pengambilan |
| `quantity_out` | DECIMAL(15,3) | NOT NULL, > 0 | Jumlah yang diambil |
| `remaining_after` | DECIMAL(15,3) | NOT NULL | Sisa stok setelah pengambilan (snapshot) |
| `notes` | TEXT | NULLABLE | Keterangan pengambilan |
| `created_by` | VARCHAR(100) | NULLABLE | User yang input |
| `created_at` | TIMESTAMP | DEFAULT NOW | Waktu pencatatan |

> **Aturan:** `quantity_out` tidak boleh melebihi stok tersisa. Tidak ada movement bernilai negatif (barang tambah). Penambahan hanya via PO baru.

---

### 2.4 Tabel: `billing_cycles`

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| `id` | UUID / BIGINT | PK, AUTO | Identitas unik siklus |
| `po_id` | UUID / BIGINT | FK → purchase_orders.id | PO yang ditagih |
| `cycle_number` | INT | NOT NULL | Urutan siklus (1, 2, 3, ...) |
| `cycle_start_date` | DATE | NOT NULL | Awal periode siklus |
| `cycle_end_date` | DATE | NOT NULL | Akhir periode / jatuh tempo |
| `quantity_billed` | DECIMAL(15,3) | NOT NULL | Jumlah stok yang dihitung pada awal siklus |
| `rate_per_unit` | DECIMAL(15,2) | NOT NULL | Snapshot tarif saat siklus dibuat |
| `total_amount` | DECIMAL(15,2) | NOT NULL | quantity_billed × rate_per_unit |
| `status` | ENUM('pending','paid','cancelled') | DEFAULT 'pending' | Status pembayaran |
| `paid_at` | TIMESTAMP | NULLABLE | Waktu pelunasan |
| `paid_by` | VARCHAR(100) | NULLABLE | User yang konfirmasi bayar |
| `notes` | TEXT | NULLABLE | Catatan pembayaran |
| `created_at` | TIMESTAMP | DEFAULT NOW | Waktu pembuatan siklus |

> **Unique Constraint:** `(po_id, cycle_number)` — setiap PO hanya boleh punya 1 record per nomor siklus.

---

## 3. BUSINESS RULES & KALKULASI

### 3.1 Aturan Siklus

```
entry_date = 2024-02-13

Siklus 1:
  start = 2024-02-13
  end   = 2024-03-13   ← jatuh tempo siklus 1
  qty   = initial_quantity (atau sisa jika ada pengambilan di siklus ini)

Siklus 2 (jika masih ada stok per 2024-03-13):
  start = 2024-03-13
  end   = 2024-04-13
  qty   = stok pada tanggal 2024-03-13

Siklus 3 (jika masih ada stok per 2024-04-13):
  start = 2024-04-13
  end   = 2024-05-13
  qty   = stok pada tanggal 2024-04-13
```

### 3.2 Formula Stok per Awal Siklus

```
stok_awal_siklus_N = initial_quantity
                   - SUM(quantity_out dari semua movement dengan
                         movement_date < cycle_start_date_N)
```

### 3.3 Formula Tagihan

```
total_amount = quantity_billed × rate_per_unit

Contoh pallet:
  10 pallet × Rp 50.000 = Rp 500.000/bulan

Contoh kg:
  1.500 kg × Rp 200 = Rp 300.000/bulan
```

### 3.4 Trigger Pembuatan Siklus Baru

Siklus baru dibuat **otomatis oleh sistem** ketika:
- Tanggal hari ini ≥ `cycle_end_date` siklus terakhir, DAN
- Stok tersisa di PO masih > 0

Dapat dijalankan via:
- **Cron job harian** yang mengecek semua PO aktif
- **On-demand** saat user membuka halaman tagihan

---

## 4. FLOW DIAGRAM LENGKAP

### 4.1 Flow Input PO Baru

```
USER INPUT
    │
    ▼
[Validasi Form]
    ├─ po_number harus unik
    ├─ entry_date valid
    ├─ rate_per_unit > 0
    └─ initial_quantity > 0
    │
    ▼
INSERT purchase_orders
    │
    ▼
GENERATE Siklus-1 otomatis
    │
    ├─ cycle_start_date = entry_date
    ├─ cycle_end_date   = entry_date + 1 bulan
    ├─ quantity_billed  = initial_quantity
    └─ total_amount     = initial_quantity × rate_per_unit
    │
    ▼
INSERT billing_cycles (cycle_number=1, status='pending')
    │
    ▼
SELESAI → PO aktif, siklus pertama siap ditagih
```

### 4.2 Flow Barang Keluar (Pengambilan Sebagian)

```
USER INPUT pengambilan
    │
    ▼
[Validasi]
    ├─ po masih status 'active'
    ├─ movement_date ≥ entry_date
    └─ quantity_out ≤ stok_tersisa
    │
    ▼
Hitung stok tersisa:
    stok = initial_quantity - SUM(movement.quantity_out WHERE po_id = X)
    │
    ▼
INSERT goods_movements
    ├─ quantity_out = jumlah yang diambil
    └─ remaining_after = stok - quantity_out
    │
    ▼
Cek: remaining_after = 0?
    │
    ├─ YA → UPDATE purchase_orders SET status = 'closed'
    │         (tidak ada siklus baru setelah ini)
    │
    └─ TIDAK → Tidak ada aksi tambahan.
               Siklus berikutnya akan menghitung qty berdasarkan
               movement yang ada saat cycle_start_date tiba.
    │
    ▼
SELESAI
```

### 4.3 Flow Generate Siklus Baru (Cron / On-demand)

```
Ambil semua PO dengan status = 'active'
    │
    ▼
Untuk setiap PO:
    │
    ▼
Ambil billing_cycle terakhir (max cycle_number)
    │
    ▼
Cek: TODAY ≥ last_cycle.cycle_end_date?
    │
    ├─ TIDAK → Skip (siklus ini belum berakhir)
    │
    └─ YA
          │
          ▼
       Hitung stok_tersisa pada tanggal last_cycle.cycle_end_date:
       stok = initial_qty - SUM(qty_out WHERE movement_date < last_cycle.cycle_end_date)
          │
          ▼
       stok > 0?
          │
          ├─ TIDAK → UPDATE po.status = 'closed' (stok habis)
          │
          └─ YA
                │
                ▼
             INSERT billing_cycles:
               cycle_number      = last_cycle.cycle_number + 1
               cycle_start_date  = last_cycle.cycle_end_date
               cycle_end_date    = last_cycle.cycle_end_date + 1 bulan
               quantity_billed   = stok_tersisa (snapshot di awal siklus)
               rate_per_unit     = po.rate_per_unit (snapshot)
               total_amount      = quantity_billed × rate_per_unit
               status            = 'pending'
                │
                ▼
             Cek apakah masih ada siklus yang perlu dibuat
             (jika sudah melewati beberapa bulan tanpa generate)
             Loop kembali ke atas untuk PO yang sama
    │
    ▼
SELESAI
```

### 4.4 Flow Penandaan Lunas (Invoice Payment)

```
USER klik "Tandai Lunas" pada billing_cycle
    │
    ▼
[Validasi]
    └─ billing_cycle.status = 'pending' atau 'overdue'
    │
    ▼
UPDATE billing_cycles
    ├─ status  = 'paid'
    ├─ paid_at = CURRENT_TIMESTAMP
    └─ paid_by = current_user
    │
    ▼
SELESAI → Siklus ditandai lunas, tidak ada efek ke stok/PO
```

---

## 5. DB EFFECT PADA TIAP OPERASI

### 5.1 CREATE PO Baru

```sql
-- Step 1: Insert PO
INSERT INTO purchase_orders
  (client_id, po_number, entry_date, service_type,
   rate_per_unit, initial_quantity, description, status)
VALUES
  (3, 'PO-2024-001', '2024-02-13', 'pallet',
   50000.00, 10, 'Elektronik', 'active');
-- → purchase_orders: +1 row (id=101)

-- Step 2: Auto-generate Siklus 1
INSERT INTO billing_cycles
  (po_id, cycle_number, cycle_start_date, cycle_end_date,
   quantity_billed, rate_per_unit, total_amount, status)
VALUES
  (101, 1, '2024-02-13', '2024-03-13',
   10, 50000.00, 500000.00, 'pending');
-- → billing_cycles: +1 row

-- Net DB effect:
--   purchase_orders  : +1 row
--   billing_cycles   : +1 row
--   goods_movements  : 0 (tidak ada movement)
```

**State setelah operasi:**

| Tabel | Baris Baru |
|---|---|
| purchase_orders | 1 (status: active) |
| billing_cycles | 1 (cycle 1, pending, Rp 500.000) |
| goods_movements | 0 |

---

### 5.2 BARANG KELUAR (Pengambilan Sebagian)

**Skenario:** PO-001 punya 10 pallet, diambil 3 pallet pada 2024-02-20

```sql
-- Validasi stok
SELECT initial_quantity - COALESCE(SUM(quantity_out), 0) AS stok_sisa
FROM purchase_orders po
LEFT JOIN goods_movements gm ON gm.po_id = po.id
WHERE po.id = 101;
-- Hasil: 10 - 0 = 10  → OK, 3 ≤ 10

-- Insert movement
INSERT INTO goods_movements
  (po_id, movement_date, quantity_out, remaining_after, notes)
VALUES
  (101, '2024-02-20', 3, 7, 'Diambil untuk pengiriman ke Surabaya');
-- → goods_movements: +1 row

-- Cek stok setelah pengambilan
-- remaining_after = 7 > 0 → PO tetap 'active', tidak ada update

-- Net DB effect:
--   goods_movements  : +1 row
--   purchase_orders  : 0 perubahan (masih active)
--   billing_cycles   : 0 perubahan (tagihan siklus 1 masih 10 pallet)
```

> ⚠️ **Penting:** Tagihan Siklus 1 tetap **10 pallet** karena pengambilan terjadi di **dalam** siklus (setelah cycle_start, sebelum cycle_end). Siklus berikutnya akan menggunakan 7 pallet.

**State setelah operasi:**

| Tabel | Perubahan |
|---|---|
| goods_movements | +1 row (qty_out=3, remaining=7) |
| purchase_orders | Tidak berubah (active) |
| billing_cycles | Tidak berubah (siklus 1 masih Rp 500.000) |

---

### 5.3 GENERATE SIKLUS BERIKUTNYA

**Skenario:** Tanggal hari ini 2024-03-13 (cycle_end siklus 1). Stok sisa 7 pallet.

```sql
-- Hitung stok pada awal siklus baru (= pada cycle_end_date siklus 1)
SELECT
  po.initial_quantity
  - COALESCE(SUM(gm.quantity_out), 0) AS qty_for_next_cycle
FROM purchase_orders po
LEFT JOIN goods_movements gm
  ON gm.po_id = po.id
  AND gm.movement_date < '2024-03-13'  -- sebelum start siklus baru
WHERE po.id = 101;
-- Hasil: 10 - 3 = 7

-- Insert Siklus 2
INSERT INTO billing_cycles
  (po_id, cycle_number, cycle_start_date, cycle_end_date,
   quantity_billed, rate_per_unit, total_amount, status)
VALUES
  (101, 2, '2024-03-13', '2024-04-13',
   7, 50000.00, 350000.00, 'pending');

-- Net DB effect:
--   billing_cycles: +1 row (siklus 2, Rp 350.000)
```

**Perbandingan tagihan:**

| Siklus | Periode | Qty | Tarif | Total |
|---|---|---|---|---|
| 1 | 13/02 – 13/03 | 10 pallet | Rp 50.000 | Rp 500.000 |
| 2 | 13/03 – 13/04 | 7 pallet | Rp 50.000 | Rp 350.000 |

---

### 5.4 PENGAMBILAN HABIS (Stok = 0)

**Skenario:** Semua sisa 7 pallet diambil pada 2024-03-20

```sql
-- Insert movement pengambilan total
INSERT INTO goods_movements
  (po_id, movement_date, quantity_out, remaining_after, notes)
VALUES
  (101, '2024-03-20', 7, 0, 'Semua barang diambil');

-- Stok = 0, tutup PO secara otomatis
UPDATE purchase_orders
SET status = 'closed', updated_at = NOW()
WHERE id = 101;

-- Net DB effect:
--   goods_movements : +1 row (qty_out=7, remaining=0)
--   purchase_orders : status → 'closed'
--   billing_cycles  : tidak ada siklus baru dibuat (karena stok habis)
```

---

### 5.5 TANDAI LUNAS (Mark as Paid)

```sql
UPDATE billing_cycles
SET
  status  = 'paid',
  paid_at = NOW(),
  paid_by = 'admin_user'
WHERE id = 55  -- id siklus yang dilunasi
  AND po_id = 101
  AND cycle_number = 1;

-- Net DB effect:
--   billing_cycles: 1 row diupdate (status: pending → paid)
```

---

### 5.6 BATAL LUNAS (Revert Payment)

```sql
UPDATE billing_cycles
SET
  status  = 'pending',
  paid_at = NULL,
  paid_by = NULL
WHERE id = 55;

-- Net DB effect:
--   billing_cycles: 1 row diupdate (status: paid → pending)
```

---

## 6. CONTOH SKENARIO LENGKAP END-TO-END

**Kasus:** PT Maju Jaya menitipkan 20 pallet masuk tanggal 13 Januari 2024, tarif Rp 75.000/pallet/bulan. Ada 2x pengambilan.

```
Timeline:

13 Jan 2024 → PO masuk (20 pallet)
              ↓
              billing_cycles: Siklus 1 dibuat
              [13/01 – 13/02] → 20 pallet × Rp75.000 = Rp 1.500.000

25 Jan 2024 → Diambil 5 pallet
              ↓
              goods_movements: +1 (qty_out=5, remaining=15)
              Siklus 1 TIDAK berubah (tagihan 20 pallet)

13 Feb 2024 → Siklus 1 jatuh tempo, generate Siklus 2
              Stok pada 13/02 = 20 - 5 = 15 pallet
              ↓
              billing_cycles: Siklus 2 dibuat
              [13/02 – 13/03] → 15 pallet × Rp75.000 = Rp 1.125.000

28 Feb 2024 → Client bayar Siklus 1 (Rp 1.500.000)
              ↓
              billing_cycles Siklus 1: status → 'paid'

05 Mar 2024 → Diambil 10 pallet
              ↓
              goods_movements: +1 (qty_out=10, remaining=5)

13 Mar 2024 → Siklus 2 jatuh tempo, generate Siklus 3
              Stok pada 13/03 = 20 - 5 - 10 = 5 pallet
              ↓
              billing_cycles: Siklus 3 dibuat
              [13/03 – 13/04] → 5 pallet × Rp75.000 = Rp 375.000

15 Mar 2024 → Client bayar Siklus 2 (Rp 1.125.000)
              ↓
              billing_cycles Siklus 2: status → 'paid'
```

**Ringkasan DB setelah semua operasi:**

| Tabel | Jumlah Baris | Detail |
|---|---|---|
| purchase_orders | 1 | status: active |
| goods_movements | 2 | Total keluar: 15 pallet |
| billing_cycles | 3 | Siklus 1 (paid), Siklus 2 (paid), Siklus 3 (pending) |

---

## 7. INDEKS DATABASE YANG DISARANKAN

```sql
-- Akses PO per client
CREATE INDEX idx_po_client ON purchase_orders(client_id);

-- Cari movement per PO dan tanggal (dipakai setiap kalkulasi stok)
CREATE INDEX idx_movement_po_date ON goods_movements(po_id, movement_date);

-- Cari siklus aktif per PO
CREATE INDEX idx_cycle_po_status ON billing_cycles(po_id, status);

-- Cari siklus yang jatuh tempo (untuk cron generate siklus baru)
CREATE INDEX idx_cycle_end_date ON billing_cycles(cycle_end_date, status);

-- Unique: satu cycle_number per PO
CREATE UNIQUE INDEX idx_cycle_unique ON billing_cycles(po_id, cycle_number);
```

---

## 8. CRON JOB: AUTO-GENERATE SIKLUS

```
Jadwal: Setiap hari pukul 00:01 WIB

Pseudocode:
  1. SELECT semua po WHERE status = 'active'
  2. Untuk setiap PO:
     a. Ambil billing_cycle terbaru (MAX cycle_number)
     b. Jika TODAY >= cycle_end_date:
        i.  Hitung stok = initial_qty - SUM(qty_out WHERE movement_date < cycle_end_date)
        ii. Jika stok > 0:
              INSERT billing_cycles (cycle baru)
              Loop (cek apakah perlu generate siklus lagi, misal PO sudah 3 bulan tidak dicek)
        iii. Jika stok = 0:
              UPDATE po.status = 'closed'
```

---

## 9. RINGKASAN DB EFFECT PER OPERASI

| Operasi | purchase_orders | goods_movements | billing_cycles |
|---|---|---|---|
| Input PO baru | +1 row (active) | – | +1 row (siklus 1, pending) |
| Barang keluar (sebagian) | tidak berubah | +1 row | tidak berubah |
| Barang keluar (habis) | update status → closed | +1 row | tidak berubah |
| Generate siklus baru | tidak berubah | – | +1 row (pending) |
| Tandai lunas | tidak berubah | – | update status → paid |
| Batal lunas | tidak berubah | – | update status → pending |
| Tutup PO manual | update status → closed | – | tidak berubah |
