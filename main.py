import argparse
import datetime
import sys
from tabulate import tabulate
import database
import billing_core
import invoice
import seed_data

def format_rupiah(value):
    return f"Rp {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def cmd_init_db(args):
    print("Membuka schema.sql dan menginisialisasi database...")
    try:
        database.init_db("schema.sql")
        print("Database berhasil diinisialisasi!")
    except Exception as e:
        print(f"Gagal menginisialisasi database: {e}", file=sys.stderr)

def cmd_seed(args):
    try:
        seed_data.seed()
    except Exception as e:
        print(f"Gagal melakukan seeding data: {e}", file=sys.stderr)

def cmd_client_create(args):
    try:
        client_id = billing_core.create_client(
            name=args.name,
            contact_person=args.contact,
            phone=args.phone,
            email=args.email,
            address=args.address
        )
        print(f"Client '{args.name}' berhasil dibuat dengan ID: {client_id}")
    except Exception as e:
        print(f"Gagal membuat client: {e}", file=sys.stderr)

def cmd_po_create(args):
    try:
        po_id = billing_core.create_po(
            client_id=args.client_id,
            po_number=args.po_number,
            entry_date=args.entry_date,
            service_type=args.service_type,
            rate_per_unit=args.rate,
            initial_quantity=args.qty,
            description=args.desc,
            created_by=args.user
        )
        print(f"PO '{args.po_number}' berhasil dibuat dengan ID: {po_id}")
        print("Siklus 1 untuk PO ini otomatis dibuat (status: pending).")
    except Exception as e:
        print(f"Gagal membuat PO: {e}", file=sys.stderr)

def cmd_movement_add(args):
    try:
        mov_id = billing_core.add_movement(
            po_id=args.po_id,
            movement_date=args.date,
            quantity_out=args.qty,
            notes=args.notes,
            created_by=args.user
        )
        print(f"Pengambilan berhasil dicatat dengan ID Movement: {mov_id}")
        
        # Display new stock
        stock = billing_core.get_current_stock(args.po_id)
        print(f"Sisa stok saat ini untuk PO ID {args.po_id}: {stock:g}")
        if stock == 0:
            print("Peringatan: Stok habis, status PO otomatis ditutup ('closed').")
    except Exception as e:
        print(f"Gagal mencatat pengambilan: {e}", file=sys.stderr)

def cmd_cycle_generate(args):
    target_date_str = args.date or datetime.date.today().strftime("%Y-%m-%d")
    print(f"Menjalankan pemeriksaan siklus per tanggal: {target_date_str}...")
    try:
        new_cycles, closed_pos = billing_core.generate_cycles(target_date_str)
        print(f"Selesai! {new_cycles} siklus baru berhasil dibuat.")
        print(f"{closed_pos} PO ditutup karena stok habis.")
    except Exception as e:
        print(f"Gagal menghasilkan siklus: {e}", file=sys.stderr)

def cmd_pay_cycle(args):
    try:
        billing_core.mark_paid(
            cycle_id=args.cycle_id,
            paid_by=args.user,
            notes=args.notes
        )
        print(f"Siklus ID {args.cycle_id} ditandai LUNAS.")
    except Exception as e:
        print(f"Gagal menandai lunas: {e}", file=sys.stderr)

def cmd_unpay_cycle(args):
    try:
        billing_core.revert_payment(cycle_id=args.cycle_id)
        print(f"Status pembayaran Siklus ID {args.cycle_id} dikembalikan ke PENDING.")
    except Exception as e:
        print(f"Gagal membatalkan lunas: {e}", file=sys.stderr)

def cmd_po_close(args):
    try:
        billing_core.close_po_manually(po_id=args.po_id)
        print(f"PO ID {args.po_id} ditutup secara manual.")
    except Exception as e:
        print(f"Gagal menutup PO: {e}", file=sys.stderr)

def cmd_invoice_generate(args):
    try:
        print(f"Menghasilkan invoice HTML untuk Siklus ID {args.cycle_id}...")
        filepath = invoice.generate_html_invoice(args.cycle_id)
        print(f"Invoice berhasil dibuat di: {filepath}")
    except Exception as e:
        print(f"Gagal menghasilkan invoice: {e}", file=sys.stderr)

def cmd_status(args):
    print("=== STATUS GUDANG DAN TAGIHAN ===")
    
    # 1. Clients Table
    print("\n--- CLIENTS ---")
    clients = database.execute_query("SELECT id, name, contact_person, phone, email FROM clients", fetch=True)
    if clients:
        print(tabulate(clients, headers="keys", tablefmt="pretty"))
    else:
        print("Tidak ada client terdaftar.")
        
    # 2. Purchase Orders Table
    print("\n--- PURCHASE ORDERS ---")
    pos = database.execute_query("""
        SELECT po.id, c.name AS client_name, po.po_number, po.entry_date, 
               po.service_type, po.rate_per_unit, po.initial_quantity, po.status
        FROM purchase_orders po
        JOIN clients c ON po.client_id = c.id
    """, fetch=True)
    
    if pos:
        for po in pos:
            # Dynamically calculate current stock
            po['current_stock'] = billing_core.get_current_stock(po['id'])
            po['rate_per_unit'] = format_rupiah(po['rate_per_unit'])
        print(tabulate(pos, headers="keys", tablefmt="pretty"))
    else:
        print("Tidak ada PO terdaftar.")
        
    # 3. Goods Movements Table
    print("\n--- GOODS MOVEMENTS (PENGAMBILAN) ---")
    movements = database.execute_query("""
        SELECT gm.id, po.po_number, gm.movement_date, gm.quantity_out, gm.remaining_after, gm.notes
        FROM goods_movements gm
        JOIN purchase_orders po ON gm.po_id = po.id
        ORDER BY gm.movement_date DESC, gm.id DESC
        LIMIT 15
    """, fetch=True)
    if movements:
        print(tabulate(movements, headers="keys", tablefmt="pretty"))
    else:
        print("Tidak ada histori pengambilan barang.")
        
    # 4. Billing Cycles Table
    print("\n--- BILLING CYCLES ---")
    cycles = database.execute_query("""
        SELECT bc.id, po.po_number, bc.cycle_number, bc.cycle_start_date, 
               bc.cycle_end_date, bc.quantity_billed, bc.rate_per_unit, 
               bc.total_amount, bc.status
        FROM billing_cycles bc
        JOIN purchase_orders po ON bc.po_id = po.id
        ORDER BY bc.po_id ASC, bc.cycle_number ASC
    """, fetch=True)
    
    if cycles:
        for cyc in cycles:
            cyc['rate_per_unit'] = format_rupiah(cyc['rate_per_unit'])
            cyc['total_amount'] = format_rupiah(cyc['total_amount'])
        print(tabulate(cycles, headers="keys", tablefmt="pretty"))
    else:
        print("Tidak ada siklus tagihan.")

def main():
    parser = argparse.ArgumentParser(description="WMS Billing System Command Line Interface")
    subparsers = parser.add_subparsers(dest="command", required=True, help="Sub-commands")
    
    # init-db
    subparsers.add_parser("init-db", help="Inisialisasi database MySQL dengan schema")
    
    # seed
    subparsers.add_parser("seed", help="Reset DB dan isi dengan dummy data skenario pengetesan")
    
    # status
    subparsers.add_parser("status", help="Lihat rangkuman status gudang dan tagihan saat ini")
    
    # client-create
    p_client = subparsers.add_parser("client-create", help="Buat client baru")
    p_client.add_argument("--name", required=True, help="Nama perusahaan client")
    p_client.add_argument("--contact", help="Nama PIC")
    p_client.add_argument("--phone", help="Nomor telepon")
    p_client.add_argument("--email", help="Email PIC")
    p_client.add_argument("--address", help="Alamat lengkap")
    
    # po-create
    p_po = subparsers.add_parser("po-create", help="Buat PO baru dan generate Siklus-1")
    p_po.add_argument("--client-id", type=int, required=True, help="ID Client")
    p_po.add_argument("--po-number", required=True, help="Nomor PO unik")
    p_po.add_argument("--entry-date", required=True, help="Tanggal masuk barang (YYYY-MM-DD)")
    p_po.add_argument("--service-type", choices=['pallet', 'kg'], required=True, help="Jenis sewa")
    p_po.add_argument("--rate", type=float, required=True, help="Tarif per unit per bulan")
    p_po.add_argument("--qty", type=float, required=True, help="Volume / qty awal barang masuk")
    p_po.add_argument("--desc", help="Keterangan barang")
    p_po.add_argument("--user", default="admin", help="User pencatat")
    
    # movement-add
    p_mov = subparsers.add_parser("movement-add", help="Catat pengambilan barang (barang keluar)")
    p_mov.add_argument("--po-id", type=int, required=True, help="ID PO")
    p_mov.add_argument("--date", required=True, help="Tanggal pengambilan (YYYY-MM-DD)")
    p_mov.add_argument("--qty", type=float, required=True, help="Jumlah barang keluar")
    p_mov.add_argument("--notes", help="Keterangan/tujuan pengambilan")
    p_mov.add_argument("--user", default="operator", help="User pencatat")
    
    # cycle-generate
    p_cyc = subparsers.add_parser("cycle-generate", help="Jalankan pengecekan siklus jatuh tempo & buat siklus baru")
    p_cyc.add_argument("--date", help="Tanggal target pengecekan (YYYY-MM-DD, default hari ini)")
    
    # pay-cycle
    p_pay = subparsers.add_parser("pay-cycle", help="Tandai siklus tagihan lunas")
    p_pay.add_argument("--cycle-id", type=int, required=True, help="ID Siklus Tagihan")
    p_pay.add_argument("--user", default="finance", help="User penerima pembayaran")
    p_pay.add_argument("--notes", help="Catatan pembayaran")
    
    # unpay-cycle
    p_unpay = subparsers.add_parser("unpay-cycle", help="Batalkan pelunasan siklus tagihan")
    p_unpay.add_argument("--cycle-id", type=int, required=True, help="ID Siklus Tagihan")
    
    # po-close
    p_close = subparsers.add_parser("po-close", help="Tutup PO secara manual")
    p_close.add_argument("--po-id", type=int, required=True, help="ID PO")
    
    # invoice-generate
    p_inv = subparsers.add_parser("invoice-generate", help="Hasilkan berkas invoice HTML untuk suatu siklus")
    p_inv.add_argument("--cycle-id", type=int, required=True, help="ID Siklus Tagihan")
    
    # Dispatch
    args = parser.parse_args()
    
    commands = {
        "init-db": cmd_init_db,
        "seed": cmd_seed,
        "status": cmd_status,
        "client-create": cmd_client_create,
        "po-create": cmd_po_create,
        "movement-add": cmd_movement_add,
        "cycle-generate": cmd_cycle_generate,
        "pay-cycle": cmd_pay_cycle,
        "unpay-cycle": cmd_unpay_cycle,
        "po-close": cmd_po_close,
        "invoice-generate": cmd_invoice_generate
    }
    
    commands[args.command](args)

if __name__ == "__main__":
    main()
