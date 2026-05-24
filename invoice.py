import os
import datetime
from database import execute_query

def format_rupiah(value):
    """Format a numeric value as Indonesian Rupiah."""
    return f"Rp {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def generate_html_invoice(cycle_id):
    """
    Fetch billing cycle details and build a beautiful HTML invoice.
    Saves the invoice file under 'invoices/' directory.
    """
    # Fetch cycle, PO, and client data
    query = """
        SELECT 
            bc.id AS cycle_id,
            bc.cycle_number,
            bc.cycle_start_date,
            bc.cycle_end_date,
            bc.quantity_billed,
            bc.rate_per_unit,
            bc.total_amount,
            bc.status AS cycle_status,
            bc.paid_at,
            bc.paid_by,
            bc.notes AS cycle_notes,
            bc.created_at AS cycle_created_at,
            po.id AS po_id,
            po.po_number,
            po.entry_date,
            po.service_type,
            po.rate_per_unit AS po_rate,
            po.initial_quantity,
            po.description AS po_desc,
            c.name AS client_name,
            c.contact_person,
            c.phone,
            c.email,
            c.address AS client_address
        FROM billing_cycles bc
        JOIN purchase_orders po ON bc.po_id = po.id
        JOIN clients c ON po.client_id = c.id
        WHERE bc.id = %s
    """
    res = execute_query(query, (cycle_id,), fetch=True)
    if not res:
        raise ValueError(f"Billing Cycle ID {cycle_id} not found.")
        
    data = res[0]
    
    # Fetch movements during this specific billing cycle
    # movement_date >= cycle_start_date AND movement_date < cycle_end_date
    mov_query = """
        SELECT * 
        FROM goods_movements
        WHERE po_id = %s 
          AND movement_date >= %s 
          AND movement_date < %s
        ORDER BY movement_date ASC, id ASC
    """
    movements = execute_query(mov_query, (data['po_id'], data['cycle_start_date'], data['cycle_end_date']), fetch=True)
    
    # Create invoices directory if not exists
    os.makedirs("invoices", exist_ok=True)
    
    # Render HTML template with dynamic data
    html_content = f"""<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Invoice BC-{data['cycle_id']}</title>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&display=swap');
        
        :root {{
            --primary: #4F46E5;
            --primary-dark: #3730A3;
            --primary-light: #EEF2F6;
            --slate-800: #1E293B;
            --slate-600: #475569;
            --slate-400: #94A3B8;
            --slate-100: #F1F5F9;
            --emerald-500: #10B981;
            --emerald-100: #D1FAE5;
            --emerald-800: #065F46;
            --amber-500: #F59E0B;
            --amber-100: #FEF3C7;
            --amber-800: #92400E;
        }}
        
        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}
        
        body {{
            font-family: 'Plus Jakarta Sans', sans-serif;
            background-color: #F8FAFC;
            color: var(--slate-800);
            line-height: 1.5;
            padding: 40px 20px;
        }}
        
        .invoice-card {{
            max-width: 850px;
            margin: 0 auto;
            background: #ffffff;
            border-radius: 16px;
            box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.05), 0 8px 10px -6px rgba(0, 0, 0, 0.05);
            padding: 48px;
            border: 1px solid var(--slate-100);
        }}
        
        /* Header styling */
        .invoice-header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            border-bottom: 2px solid var(--slate-100);
            padding-bottom: 32px;
            margin-bottom: 32px;
        }}
        
        .company-logo-section {{
            display: flex;
            flex-direction: column;
            gap: 4px;
        }}
        
        .company-name {{
            font-size: 24px;
            font-weight: 800;
            color: var(--primary);
            letter-spacing: -0.5px;
        }}
        
        .company-sub {{
            font-size: 13px;
            color: var(--slate-600);
            font-weight: 500;
        }}
        
        .invoice-title-section {{
            text-align: right;
        }}
        
        .invoice-badge {{
            display: inline-block;
            padding: 6px 12px;
            border-radius: 9999px;
            font-size: 12px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 12px;
        }}
        
        .invoice-badge.pending {{
            background-color: var(--amber-100);
            color: var(--amber-800);
        }}
        
        .invoice-badge.paid {{
            background-color: var(--emerald-100);
            color: var(--emerald-800);
        }}
        
        .invoice-badge.cancelled {{
            background-color: var(--slate-100);
            color: var(--slate-600);
        }}
        
        .invoice-number {{
            font-size: 28px;
            font-weight: 800;
            color: var(--slate-800);
            letter-spacing: -0.5px;
        }}
        
        .invoice-date {{
            font-size: 13px;
            color: var(--slate-600);
            margin-top: 4px;
        }}
        
        /* Addresses / Details */
        .details-grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 40px;
            margin-bottom: 40px;
        }}
        
        .details-section-title {{
            font-size: 12px;
            font-weight: 700;
            text-transform: uppercase;
            color: var(--slate-400);
            letter-spacing: 1px;
            margin-bottom: 12px;
            border-bottom: 1px solid var(--slate-100);
            padding-bottom: 6px;
        }}
        
        .details-content {{
            font-size: 14px;
            color: var(--slate-600);
        }}
        
        .details-content strong {{
            font-size: 16px;
            color: var(--slate-800);
            display: block;
            margin-bottom: 4px;
        }}
        
        .details-content p {{
            margin-bottom: 4px;
        }}
        
        /* Invoice Details Table */
        .invoice-table {{
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 40px;
        }}
        
        .invoice-table th {{
            background-color: var(--slate-100);
            color: var(--slate-800);
            font-size: 13px;
            font-weight: 700;
            text-align: left;
            padding: 14px 16px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        
        .invoice-table td {{
            padding: 16px;
            border-bottom: 1px solid var(--slate-100);
            font-size: 14px;
            color: var(--slate-600);
        }}
        
        .invoice-table tr:last-child td {{
            border-bottom: none;
        }}
        
        .text-right {{
            text-align: right !important;
        }}
        
        .invoice-table th.text-right, .invoice-table td.text-right {{
            text-align: right;
        }}
        
        /* Total Section */
        .summary-section {{
            display: flex;
            justify-content: flex-end;
            margin-bottom: 40px;
        }}
        
        .summary-table {{
            width: 320px;
            border-collapse: collapse;
        }}
        
        .summary-table td {{
            padding: 10px 16px;
            font-size: 14px;
            color: var(--slate-600);
        }}
        
        .summary-table tr.total-row td {{
            font-size: 18px;
            font-weight: 800;
            color: var(--primary);
            border-top: 2px solid var(--primary-light);
            padding-top: 16px;
        }}
        
        /* Goods Movements Section */
        .movements-section {{
            margin-top: 40px;
            background: var(--slate-100);
            border-radius: 12px;
            padding: 24px;
        }}
        
        .movements-title {{
            font-size: 14px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            color: var(--slate-800);
            margin-bottom: 16px;
        }}
        
        .movements-table {{
            width: 100%;
            border-collapse: collapse;
        }}
        
        .movements-table th {{
            font-size: 12px;
            font-weight: 700;
            text-transform: uppercase;
            color: var(--slate-600);
            text-align: left;
            padding: 8px 12px;
            border-bottom: 1px solid var(--slate-400);
        }}
        
        .movements-table td {{
            font-size: 13px;
            color: var(--slate-600);
            padding: 10px 12px;
            border-bottom: 1px solid rgba(0, 0, 0, 0.05);
        }}
        
        .movements-table tr:last-child td {{
            border-bottom: none;
        }}
        
        .no-movements {{
            font-size: 13px;
            color: var(--slate-600);
            font-style: italic;
        }}
        
        /* Footer notes */
        .invoice-footer {{
            border-top: 2px solid var(--slate-100);
            padding-top: 24px;
            text-align: center;
            font-size: 12px;
            color: var(--slate-400);
        }}
        
        .invoice-footer p {{
            margin-bottom: 4px;
        }}
        
        @media print {{
            body {{
                background: #ffffff;
                padding: 0;
            }}
            .invoice-card {{
                box-shadow: none;
                border: none;
                padding: 0;
            }}
        }}
    </style>
</head>
<body>

    <div class="invoice-card">
        <!-- HEADER -->
        <div class="invoice-header">
            <div class="company-logo-section">
                <span class="company-name">WMS BILLING SYSTEM</span>
                <span class="company-sub">Sistem Pengelolaan Tagihan Penitipan Barang</span>
            </div>
            <div class="invoice-title-section">
                <div class="invoice-badge {data['cycle_status']}">{data['cycle_status']}</div>
                <div class="invoice-number">INV-BC-{data['cycle_id']}</div>
                <div class="invoice-date">
                    Siklus #{data['cycle_number']} &nbsp;|&nbsp; Dibuat: {data['cycle_created_at'].strftime('%d %b %Y %H:%M') if isinstance(data['cycle_created_at'], datetime.datetime) else data['cycle_created_at']}
                </div>
            </div>
        </div>
        
        <!-- DETAILS GRID -->
        <div class="details-grid">
            <!-- CLIENT INFO -->
            <div>
                <div class="details-section-title">Ditagihkan Kepada</div>
                <div class="details-content">
                    <strong>{data['client_name']}</strong>
                    {f"<p>PIC: {data['contact_person']}</p>" if data['contact_person'] else ""}
                    {f"<p>Telp: {data['phone']}</p>" if data['phone'] else ""}
                    {f"<p>Email: {data['email']}</p>" if data['email'] else ""}
                    {f"<p>{data['client_address']}</p>" if data['client_address'] else ""}
                </div>
            </div>
            
            <!-- PO / CYCLE METADATA -->
            <div>
                <div class="details-section-title">Rincian Dokumen PO</div>
                <div class="details-content">
                    <strong>PO: {data['po_number']}</strong>
                    <p>Tgl. Masuk PO: {data['entry_date'].strftime('%d %b %Y') if isinstance(data['entry_date'], datetime.date) else data['entry_date']}</p>
                    <p>Jenis Layanan: {data['service_type'].upper()}</p>
                    <p>Tarif Kontrak: {format_rupiah(data['rate_per_unit'])} / {data['service_type']}</p>
                    <p>Volume Awal: {float(data['initial_quantity']):g} {data['service_type']}</p>
                    {f"<p>Keterangan: {data['po_desc']}</p>" if data['po_desc'] else ""}
                </div>
            </div>
        </div>
        
        <!-- INVOICE ITEMS TABLE -->
        <table class="invoice-table">
            <thead>
                <tr>
                    <th>Deskripsi Layanan</th>
                    <th>Periode Siklus</th>
                    <th class="text-right">Volume Tagihan</th>
                    <th class="text-right">Tarif per Unit</th>
                    <th class="text-right">Total</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td>
                        <strong>Sewa Penyimpanan Barang</strong><br>
                        <small style="color: var(--slate-600);">Berdasarkan sisa volume pada awal siklus</small>
                    </td>
                    <td>
                        {data['cycle_start_date'].strftime('%d %b %Y') if isinstance(data['cycle_start_date'], datetime.date) else data['cycle_start_date']} -<br>
                        {data['cycle_end_date'].strftime('%d %b %Y') if isinstance(data['cycle_end_date'], datetime.date) else data['cycle_end_date']}
                    </td>
                    <td class="text-right">{float(data['quantity_billed']):g} {data['service_type']}</td>
                    <td class="text-right">{format_rupiah(data['rate_per_unit'])}</td>
                    <td class="text-right" style="font-weight: 600;">{format_rupiah(data['total_amount'])}</td>
                </tr>
            </tbody>
        </table>
        
        <!-- SUMMARY SECTION -->
        <div class="summary-section">
            <table class="summary-table">
                <tr>
                    <td>Subtotal:</td>
                    <td class="text-right">{format_rupiah(data['total_amount'])}</td>
                </tr>
                <tr class="total-row">
                    <td>Total Tagihan:</td>
                    <td class="text-right">{format_rupiah(data['total_amount'])}</td>
                </tr>
            </table>
        </div>
        
        <!-- HISTORICAL MOVEMENTS DURING THIS CYCLE -->
        <div class="movements-section">
            <div class="movements-title">Mutasi Pengambilan Barang Selama Periode Ini</div>
    """
    
    if movements:
        html_content += """
            <table class="movements-table">
                <thead>
                    <tr>
                        <th>Tanggal Pengambilan</th>
                        <th class="text-right">Jumlah Keluar</th>
                        <th class="text-right">Sisa Stok</th>
                        <th>Keterangan</th>
                    </tr>
                </thead>
                <tbody>
        """
        for m in movements:
            m_date = m['movement_date'].strftime('%d %b %Y') if isinstance(m['movement_date'], datetime.date) else m['movement_date']
            html_content += f"""
                    <tr>
                        <td>{m_date}</td>
                        <td class="text-right" style="color: #EF4444; font-weight: 500;">-{float(m['quantity_out']):g} {data['service_type']}</td>
                        <td class="text-right">{float(m['remaining_after']):g} {data['service_type']}</td>
                        <td>{m['notes'] or '-'}</td>
                    </tr>
            """
        html_content += """
                </tbody>
            </table>
        """
    else:
        html_content += f"""
            <span class="no-movements">Tidak ada aktivitas pengambilan barang dalam periode siklus ini. Sisa volume aman pada {float(data['quantity_billed']):g} {data['service_type']}.</span>
        """
        
    # Closing block with payment details if paid
    payment_info_html = ""
    if data['cycle_status'] == 'paid':
        p_at = data['paid_at'].strftime('%d %b %Y %H:%M') if isinstance(data['paid_at'], datetime.datetime) else data['paid_at']
        payment_info_html = f"""
        <div style="margin-top: 30px; border-left: 4px solid var(--emerald-500); padding: 12px 16px; background-color: var(--primary-light); font-size: 13px; color: var(--slate-600); border-radius: 0 8px 8px 0; text-align: left;">
            <strong>INFORMASI PELUNASAN:</strong><br>
            Telah dibayar lunas pada <strong>{p_at}</strong> oleh <strong>{data['paid_by'] or 'Sistem'}</strong>.<br>
            Catatan: {data['cycle_notes'] or '-'}
        </div>
        """
        
    html_content += f"""
            {payment_info_html}
        </div>
        
        <!-- FOOTER -->
        <div class="invoice-footer" style="margin-top: 48px;">
            <p>Terima kasih atas kerja sama Anda.</p>
            <p style="font-size: 10px;">Dokumen ini dibuat otomatis oleh WMS Billing System dan sah tanpa tanda tangan basah.</p>
        </div>
    </div>

</body>
</html>
    """
    
    file_name = f"invoice_BC{data['cycle_id']}_{data['client_name'].replace(' ', '_')}_{data['cycle_start_date']}.html"
    file_path = os.path.join("invoices", file_name)
    
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(html_content)
        
    return os.path.abspath(file_path)
