import os
import datetime
import glob
from database import execute_query
from billing_core import generate_cycles
from invoice import generate_html_invoice

LOG_FILE = "wms_billing_automation.log"

def log_message(message):
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_line = f"[{timestamp}] {message}"
    print(log_line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(log_line + "\n")

def run_automation():
    log_message("=== MEMULAI AUTOMATED BILLING RUN ===")
    
    try:
        # 1. Run Billing Cycle Generation
        log_message("Memindai PO aktif dan memproses siklus yang jatuh tempo...")
        new_cycles, closed_pos = generate_cycles()
        log_message(f"Hasil: {new_cycles} siklus baru dibuat, {closed_pos} PO ditutup karena stok habis.")
        
        # 2. Find all billing cycles in DB and auto-generate invoices if they don't exist
        log_message("Memeriksa tagihan yang membutuhkan dokumen invoice...")
        cycles = execute_query("SELECT id, po_id FROM billing_cycles", fetch=True)
        
        generated_count = 0
        
        # Ensure invoices directory exists
        os.makedirs("invoices", exist_ok=True)
        
        for c in cycles:
            cycle_id = c['id']
            
            # Check if an invoice HTML file already exists for this cycle ID
            # Pattern: invoices/invoice_BC<id>_*.html
            pattern = os.path.join("invoices", f"invoice_BC{cycle_id}_*.html")
            existing_files = glob.glob(pattern)
            
            if not existing_files:
                log_message(f"Invoice untuk Siklus ID {cycle_id} belum ada. Membuat invoice...")
                try:
                    filepath = generate_html_invoice(cycle_id)
                    log_message(f"Invoice berhasil dibuat: {os.path.basename(filepath)}")
                    generated_count += 1
                except Exception as ex:
                    log_message(f"Gagal membuat invoice untuk Siklus ID {cycle_id}: {str(ex)}")
                    
        log_message(f"Proses pembuatan invoice selesai. {generated_count} invoice baru dibuat.")
        
    except Exception as e:
        log_message(f"ERROR KRITIKAL saat menjalankan automasi: {str(e)}")
        
    log_message("=== AUTOMATED BILLING RUN SELESAI ===\n")

if __name__ == "__main__":
    run_automation()
