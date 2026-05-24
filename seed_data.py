import datetime
from database import execute_query, init_db
from billing_core import (
    create_client, create_po, add_movement, 
    generate_cycles, mark_paid
)

def seed():
    print("--- Memulai Seeding Database WMS Billing ---")
    
    # 1. Reset Database & Tables
    print("Menginisialisasi tabel...")
    init_db("schema.sql")
    
    # 2. Seed Client 1: PT Maju Jaya
    print("\n[Skenario 1] PT Maju Jaya (Penitipan Pallet)")
    client_id_1 = create_client(
        name="PT Maju Jaya",
        contact_person="Budi Santoso",
        phone="081234567890",
        email="budi@majujaya.com",
        address="Jl. Industri Raya No. 12, Surabaya, Jawa Timur"
    )
    print(f"Client PT Maju Jaya berhasil dibuat dengan ID: {client_id_1}")
    
    # 13 Jan 2024: PO Masuk (20 Pallet) -> Auto-generate Siklus 1
    print("13 Jan 2024: PO-2024-MAJU masuk dengan 20 pallet...")
    po_id_1 = create_po(
        client_id=client_id_1,
        po_number="PO-2024-MAJU",
        entry_date="2024-01-13",
        service_type="pallet",
        rate_per_unit=75000.00,
        initial_quantity=20.0,
        description="Penyimpanan barang elektronik rumah tangga (kulkas, mesin cuci)",
        created_by="admin"
    )
    print(f"PO PO-2024-MAJU berhasil dibuat dengan ID: {po_id_1}")
    
    # 25 Jan 2024: Diambil 5 pallet
    print("25 Jan 2024: Pengambilan 5 pallet...")
    add_movement(
        po_id=po_id_1,
        movement_date="2024-01-25",
        quantity_out=5.0,
        notes="Diambil 5 unit kulkas untuk pengiriman retail",
        created_by="operator_gudang"
    )
    
    # 13 Feb 2024: Siklus 1 jatuh tempo -> Generate Siklus 2
    # Stok per 13 Feb adalah 20 - 5 = 15 pallet
    print("13 Feb 2024: Siklus 1 berakhir, memicu generate Siklus 2...")
    generate_cycles("2024-02-13")
    
    # 28 Feb 2024: Client bayar Siklus 1
    # Dapatkan id siklus 1
    cycles_1 = execute_query(
        "SELECT id FROM billing_cycles WHERE po_id = %s AND cycle_number = 1",
        (po_id_1,), fetch=True
    )
    if cycles_1:
        cycle_1_id = cycles_1[0]['id']
        print(f"28 Feb 2024: Pembayaran Siklus 1 (ID: {cycle_1_id}) dilunasi...")
        mark_paid(cycle_1_id, paid_by="finance_staff", notes="Lunas via Transfer Bank Mandiri")
        
    # 05 Mar 2024: Diambil 10 pallet
    print("05 Mar 2024: Pengambilan 10 pallet...")
    add_movement(
        po_id=po_id_1,
        movement_date="2024-03-05",
        quantity_out=10.0,
        notes="Pengambilan batch 2 untuk distribusi pasar malam",
        created_by="operator_gudang"
    )
    
    # 13 Mar 2024: Siklus 2 jatuh tempo -> Generate Siklus 3
    # Stok per 13 Mar adalah 20 - 5 - 10 = 5 pallet
    print("13 Mar 2024: Siklus 2 berakhir, memicu generate Siklus 3...")
    generate_cycles("2024-03-13")
    
    # 15 Mar 2024: Client bayar Siklus 2
    cycles_2 = execute_query(
        "SELECT id FROM billing_cycles WHERE po_id = %s AND cycle_number = 2",
        (po_id_1,), fetch=True
    )
    if cycles_2:
        cycle_2_id = cycles_2[0]['id']
        print(f"15 Mar 2024: Pembayaran Siklus 2 (ID: {cycle_2_id}) dilunasi...")
        mark_paid(cycle_2_id, paid_by="finance_staff", notes="Lunas via Bank transfer Mandiri")
        
    # 2. Seed Client 2: CV Makmur Sejahtera
    print("\n[Skenario 2] CV Makmur Sejahtera (Penitipan Kg & Stok Habis)")
    client_id_2 = create_client(
        name="CV Makmur Sejahtera",
        contact_person="Rian Hidayat",
        phone="085678901234",
        email="rian@makmursejahtera.co.id",
        address="Kawasan Industri Candi Blok C-4, Semarang, Jawa Tengah"
    )
    print(f"Client CV Makmur Sejahtera berhasil dibuat dengan ID: {client_id_2}")
    
    # 01 Feb 2024: PO Masuk (1500 kg, tarif Rp 200/kg)
    print("01 Feb 2024: PO-2024-MAKMUR masuk dengan 1.500 kg...")
    po_id_2 = create_po(
        client_id=client_id_2,
        po_number="PO-2024-MAKMUR",
        entry_date="2024-02-01",
        service_type="kg",
        rate_per_unit=200.00,
        initial_quantity=1500.0,
        description="Penyimpanan bahan baku plastik (biji plastik)",
        created_by="admin"
    )
    print(f"PO PO-2024-MAKMUR berhasil dibuat dengan ID: {po_id_2}")
    
    # 10 Feb 2024: Diambil 500 kg
    print("10 Feb 2024: Pengambilan 500 kg...")
    add_movement(
        po_id=po_id_2,
        movement_date="2024-02-10",
        quantity_out=500.0,
        notes="Diambil untuk trial produksi mesin baru",
        created_by="operator_gudang"
    )
    
    # 01 Mar 2024: Siklus 1 berakhir -> Generate Siklus 2
    # Stok per 1 Mar adalah 1500 - 500 = 1000 kg
    print("01 Mar 2024: Siklus 1 berakhir, memicu generate Siklus 2...")
    generate_cycles("2024-03-01")
    
    # 10 Mar 2024: Diambil sisa 1000 kg (Stok habis -> PO Auto Closed)
    print("10 Mar 2024: Pengambilan sisa 1.000 kg (stok habis, PO otomatis ditutup)...")
    add_movement(
        po_id=po_id_2,
        movement_date="2024-03-10",
        quantity_out=1000.0,
        notes="Pengambilan sisa untuk produksi penuh",
        created_by="operator_gudang"
    )
    
    print("\n--- Seeding Selesai Sukses ---")

if __name__ == "__main__":
    seed()
