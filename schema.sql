-- Create database if not exists
CREATE DATABASE IF NOT EXISTS wms_billing;
USE wms_billing;

-- Drop tables in reverse order of dependencies to ensure clean re-initialization if needed
DROP TABLE IF EXISTS billing_cycles;
DROP TABLE IF EXISTS goods_movements;
DROP TABLE IF EXISTS purchase_orders;
DROP TABLE IF EXISTS clients;

-- 1. Table: clients
CREATE TABLE clients (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    contact_person VARCHAR(255) NULL,
    phone VARCHAR(50) NULL,
    email VARCHAR(255) NULL,
    address TEXT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Table: purchase_orders
CREATE TABLE purchase_orders (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    client_id BIGINT NOT NULL,
    po_number VARCHAR(100) NOT NULL UNIQUE,
    entry_date DATE NOT NULL,
    service_type ENUM('pallet', 'kg') NOT NULL,
    rate_per_unit DECIMAL(15,2) NOT NULL,
    initial_quantity DECIMAL(15,3) NOT NULL,
    description TEXT NULL,
    status ENUM('active', 'closed') NOT NULL DEFAULT 'active',
    created_by VARCHAR(100) NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Table: goods_movements
CREATE TABLE goods_movements (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    po_id BIGINT NOT NULL,
    movement_date DATE NOT NULL,
    quantity_out DECIMAL(15,3) NOT NULL,
    remaining_after DECIMAL(15,3) NOT NULL,
    notes TEXT NULL,
    created_by VARCHAR(100) NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (po_id) REFERENCES purchase_orders(id) ON DELETE CASCADE,
    CONSTRAINT chk_qty_out CHECK (quantity_out > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Table: billing_cycles
CREATE TABLE billing_cycles (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    po_id BIGINT NOT NULL,
    cycle_number INT NOT NULL,
    cycle_start_date DATE NOT NULL,
    cycle_end_date DATE NOT NULL,
    quantity_billed DECIMAL(15,3) NOT NULL,
    rate_per_unit DECIMAL(15,2) NOT NULL,
    total_amount DECIMAL(15,2) NOT NULL,
    status ENUM('pending', 'paid', 'cancelled') NOT NULL DEFAULT 'pending',
    paid_at TIMESTAMP NULL,
    paid_by VARCHAR(100) NULL,
    notes TEXT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (po_id) REFERENCES purchase_orders(id) ON DELETE CASCADE,
    UNIQUE KEY uq_po_cycle (po_id, cycle_number)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- INDEXES
-- Index to quickly find purchase orders by client
CREATE INDEX idx_po_client ON purchase_orders(client_id);

-- Index for historical stock calculations (filtering and sorting by movement date)
CREATE INDEX idx_movement_po_date ON goods_movements(po_id, movement_date);

-- Index to find active cycles for a PO
CREATE INDEX idx_cycle_po_status ON billing_cycles(po_id, status);

-- Index to query cycles that have passed their cycle_end_date and are still pending (for auto-generation process)
CREATE INDEX idx_cycle_end_date ON billing_cycles(cycle_end_date, status);
