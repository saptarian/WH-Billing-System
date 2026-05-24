import datetime
import calendar
from database import get_connection, execute_query

def add_months(sourcedate, months):
    """Add a specified number of months to a date object, adjusting for month lengths."""
    month = sourcedate.month - 1 + months
    year = sourcedate.year + month // 12
    month = month % 12 + 1
    day = min(sourcedate.day, calendar.monthrange(year, month)[1])
    return datetime.date(year, month, day)

def create_client(name, contact_person=None, phone=None, email=None, address=None):
    """Insert a new client into the database."""
    query = """
        INSERT INTO clients (name, contact_person, phone, email, address)
        VALUES (%s, %s, %s, %s, %s)
    """
    params = (name, contact_person, phone, email, address)
    return execute_query(query, params, fetch=False, commit=True)

def get_po_by_number(po_number):
    """Retrieve PO details by its number."""
    query = "SELECT * FROM purchase_orders WHERE po_number = %s"
    res = execute_query(query, (po_number,), fetch=True)
    return res[0] if res else None

def get_client_by_id(client_id):
    """Retrieve client details by ID."""
    query = "SELECT * FROM clients WHERE id = %s"
    res = execute_query(query, (client_id,), fetch=True)
    return res[0] if res else None

def get_stock_at_date(po_id, target_date, connection=None):
    """
    Calculate the remaining stock at the start of a specific date.
    Formula: initial_quantity - SUM(quantity_out where movement_date < target_date)
    """
    # Fetch initial quantity
    po_query = "SELECT initial_quantity FROM purchase_orders WHERE id = %s"
    po_res = execute_query(po_query, (po_id,), fetch=True, connection=connection)
    if not po_res:
        raise ValueError(f"Purchase Order ID {po_id} not found.")
    
    initial_qty = po_res[0]['initial_quantity']
    
    # Sum up movements before the target date
    mov_query = """
        SELECT COALESCE(SUM(quantity_out), 0) AS total_out
        FROM goods_movements
        WHERE po_id = %s AND movement_date < %s
    """
    # If target_date is a string, convert to date
    if isinstance(target_date, str):
        target_date = datetime.datetime.strptime(target_date, "%Y-%m-%d").date()
        
    mov_res = execute_query(mov_query, (po_id, target_date), fetch=True, connection=connection)
    total_out = mov_res[0]['total_out']
    
    return initial_qty - total_out

def get_current_stock(po_id, connection=None):
    """
    Calculate current remaining stock as of today.
    Formula: initial_quantity - SUM(quantity_out)
    """
    po_query = "SELECT initial_quantity FROM purchase_orders WHERE id = %s"
    po_res = execute_query(po_query, (po_id,), fetch=True, connection=connection)
    if not po_res:
        raise ValueError(f"Purchase Order ID {po_id} not found.")
    
    initial_qty = po_res[0]['initial_quantity']
    
    mov_query = """
        SELECT COALESCE(SUM(quantity_out), 0) AS total_out
        FROM goods_movements
        WHERE po_id = %s
    """
    mov_res = execute_query(mov_query, (po_id,), fetch=True, connection=connection)
    total_out = mov_res[0]['total_out']
    
    return initial_qty - total_out

def create_po(client_id, po_number, entry_date, service_type, rate_per_unit, initial_quantity, description=None, created_by=None):
    """
    Create a new Purchase Order and automatically generate its first billing cycle.
    Executed inside a transaction.
    """
    # Validate Client
    client = get_client_by_id(client_id)
    if not client:
        raise ValueError(f"Client ID {client_id} does not exist.")
        
    # Check duplicate PO Number
    if get_po_by_number(po_number):
        raise ValueError(f"Purchase Order Number '{po_number}' already exists.")
        
    if float(rate_per_unit) <= 0:
        raise ValueError("Rate per unit must be greater than 0.")
        
    if float(initial_quantity) <= 0:
        raise ValueError("Initial quantity must be greater than 0.")

    if isinstance(entry_date, str):
        entry_date = datetime.datetime.strptime(entry_date, "%Y-%m-%d").date()

    conn = get_connection()
    conn.database = "wms_billing"
    conn.start_transaction()
    
    try:
        # Insert PO
        po_query = """
            INSERT INTO purchase_orders (client_id, po_number, entry_date, service_type, rate_per_unit, initial_quantity, description, created_by, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'active')
        """
        po_params = (client_id, po_number, entry_date, service_type, rate_per_unit, initial_quantity, description, created_by)
        po_id = execute_query(po_query, po_params, fetch=False, connection=conn)
        
        # Auto-generate Siklus 1
        cycle_start = entry_date
        cycle_end = add_months(cycle_start, 1)
        total_amount = float(initial_quantity) * float(rate_per_unit)
        
        cycle_query = """
            INSERT INTO billing_cycles (po_id, cycle_number, cycle_start_date, cycle_end_date, quantity_billed, rate_per_unit, total_amount, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending')
        """
        cycle_params = (po_id, 1, cycle_start, cycle_end, initial_quantity, rate_per_unit, total_amount)
        execute_query(cycle_query, cycle_params, fetch=False, connection=conn)
        
        conn.commit()
        return po_id
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def add_movement(po_id, movement_date, quantity_out, notes=None, created_by=None):
    """
    Record a goods movement (withdrawal) from a PO.
    Validates stock availability and automatically closes the PO if stock hits 0.
    Executed inside a transaction.
    """
    if float(quantity_out) <= 0:
        raise ValueError("Quantity out must be greater than 0.")
        
    if isinstance(movement_date, str):
        movement_date = datetime.datetime.strptime(movement_date, "%Y-%m-%d").date()

    conn = get_connection()
    conn.database = "wms_billing"
    conn.start_transaction()
    
    try:
        # Check PO status and details
        po_query = "SELECT entry_date, status, initial_quantity FROM purchase_orders WHERE id = %s"
        po_res = execute_query(po_query, (po_id,), fetch=True, connection=conn)
        if not po_res:
            raise ValueError(f"Purchase Order ID {po_id} not found.")
            
        po = po_res[0]
        if po['status'] != 'active':
            raise ValueError(f"Cannot record movement. PO status is '{po['status']}'.")
            
        if movement_date < po['entry_date']:
            raise ValueError(f"Movement date ({movement_date}) cannot be earlier than PO entry date ({po['entry_date']}).")
            
        # Check current stock
        current_stock = get_current_stock(po_id, connection=conn)
        if float(quantity_out) > float(current_stock):
            raise ValueError(f"Insufficient stock. Requested: {quantity_out}, Available: {current_stock}")
            
        remaining_after = float(current_stock) - float(quantity_out)
        
        # Insert movement
        mov_query = """
            INSERT INTO goods_movements (po_id, movement_date, quantity_out, remaining_after, notes, created_by)
            VALUES (%s, %s, %s, %s, %s, %s)
        """
        mov_params = (po_id, movement_date, quantity_out, remaining_after, notes, created_by)
        mov_id = execute_query(mov_query, mov_params, fetch=False, connection=conn)
        
        # If remaining stock is 0, close the PO
        if remaining_after == 0:
            close_query = "UPDATE purchase_orders SET status = 'closed' WHERE id = %s"
            execute_query(close_query, (po_id,), fetch=False, connection=conn)
            
        conn.commit()
        return mov_id
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def generate_cycles(target_date=None):
    """
    Scan all active POs and generate subsequent billing cycles up to target_date.
    If stock is 0 at the start of a new cycle, the PO is closed automatically.
    """
    if target_date is None:
        target_date = datetime.date.today()
    elif isinstance(target_date, str):
        target_date = datetime.datetime.strptime(target_date, "%Y-%m-%d").date()
        
    # Fetch all active POs
    po_query = "SELECT * FROM purchase_orders WHERE status = 'active'"
    active_pos = execute_query(po_query, fetch=True)
    
    generated_cycles_count = 0
    closed_pos_count = 0
    
    for po in active_pos:
        po_id = po['id']
        rate_per_unit = po['rate_per_unit']
        
        conn = get_connection()
        conn.database = "wms_billing"
        
        try:
            conn.start_transaction()

            # Loop to handle cases where multiple cycles need to be generated (backlog)
            while True:
                # Retrieve the latest cycle for this PO
                cycle_query = """
                    SELECT * FROM billing_cycles 
                    WHERE po_id = %s 
                    ORDER BY cycle_number DESC 
                    LIMIT 1
                """
                cycle_res = execute_query(cycle_query, (po_id,), fetch=True, connection=conn)
                if not cycle_res:
                    # Should not happen as PO creation auto-generates Cycle 1
                    break
                    
                last_cycle = cycle_res[0]
                last_end_date = last_cycle['cycle_end_date']

                # print(f"Last end date for PO ID {po_id}: {last_end_date}")
                # print(f"Target date: {target_date}")
                
                # Check if we have reached the target date
                if target_date < last_end_date:
                    break
                
                # Calculate stock at the end of the last cycle (start of the new cycle)
                stock_at_new_start = get_stock_at_date(po_id, last_end_date, connection=conn)
                # print(f"Stock at new start for PO ID {po_id}: {stock_at_new_start}")
                
                if stock_at_new_start <= 0:
                    # Stock is exhausted, close PO and break
                    close_query = "UPDATE purchase_orders SET status = 'closed' WHERE id = %s"
                    execute_query(close_query, (po_id,), fetch=False, connection=conn)
                    conn.commit()
                    closed_pos_count += 1
                    break
                else:
                    # Generate next cycle
                    next_number = last_cycle['cycle_number'] + 1
                    next_start = last_end_date
                    next_end = add_months(next_start, 1)
                    total_amount = float(stock_at_new_start) * float(rate_per_unit)
                    
                    insert_query = """
                        INSERT INTO billing_cycles (po_id, cycle_number, cycle_start_date, cycle_end_date, quantity_billed, rate_per_unit, total_amount, status)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending')
                    """
                    insert_params = (po_id, next_number, next_start, next_end, stock_at_new_start, rate_per_unit, total_amount)
                    execute_query(insert_query, insert_params, fetch=False, connection=conn)
                    conn.commit()
                    generated_cycles_count += 1
                    
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()
            
    return generated_cycles_count, closed_pos_count

def mark_paid(cycle_id, paid_by=None, notes=None):
    """Mark a billing cycle as paid."""
    query = """
        UPDATE billing_cycles
        SET status = 'paid', paid_at = CURRENT_TIMESTAMP, paid_by = %s, notes = %s
        WHERE id = %s
    """
    return execute_query(query, (paid_by, notes, cycle_id), fetch=False, commit=True)

def revert_payment(cycle_id):
    """Revert a billing cycle payment back to pending."""
    query = """
        UPDATE billing_cycles
        SET status = 'pending', paid_at = NULL, paid_by = NULL
        WHERE id = %s
    """
    return execute_query(query, (cycle_id,), fetch=False, commit=True)

def close_po_manually(po_id):
    """Manually close a Purchase Order."""
    query = "UPDATE purchase_orders SET status = 'closed' WHERE id = %s"
    return execute_query(query, (po_id,), fetch=False, commit=True)
