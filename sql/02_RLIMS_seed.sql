-- =====================================================================
--  RLIMS - File 2 of 2: SAMPLE DATA (so you have something to test with)
--
--  Run AFTER 01_RLIMS_DDL.sql:
--    mysql -u root -p < sql/02_RLIMS_seed.sql
--
--  Demo logins (change/delete these before final submission!):
--      admin@rlims.edu       / admin123      (Admin)
--      staff@rlims.edu       / staff123      (Lab Staff)
--      researcher@rlims.edu  / research123   (Researcher)
-- =====================================================================
USE rlims;

-- Users (passwords are stored scrambled, never as plain text)
INSERT INTO USERS (user_id, full_name, email, password_hash, role, phone, department) VALUES
(1, 'System Admin',   'admin@rlims.edu',      'scrypt:32768:8:1$KJoqTmT4FFyuSLmV$e75828a35c5cc5495262b1ecd1590a65684b4d558f236984ebc11c73d6bb856d9d37faa486c0db3e0098b0cbad65a0101f3ffeefd78a517f86d774d900ed300e', 'Admin',      '9000000001', 'Administration'),
(2, 'Dr. Meera Nair', 'staff@rlims.edu',      'scrypt:32768:8:1$i7EUAnSsDcwC4xXC$9ff4157b11f98841c859b41bbe280af855d3d3c147768ad240d3f5a83df150043272a4ae727a095dfb8b80ffd721295b72b1b7d6c1355f29fc3e8f77c4ecb15d', 'Lab Staff',  '9000000002', 'Chemistry'),
(3, 'Arun Kumar',     'researcher@rlims.edu', 'scrypt:32768:8:1$cym2ZgZ087ebyrAJ$bd3f8e62b5c78804fa334a434966b853fe095bd6ae81237cd8223e0833d4cd4c5a5468e6441c9f06c45ca7a5de6a6960abd11124bafe3e98b19160836905a240',   'Researcher', '9000000003', 'Chemistry');

-- Labs
INSERT INTO LABS (lab_id, lab_name, building, room_no, capacity, incharge_id) VALUES
(1, 'Organic Chemistry Lab', 'Science Block',     'S-101', 20, 2),
(2, 'Materials Testing Lab', 'Engineering Block', 'E-204', 15, 2);

UPDATE USERS SET lab_id = 1 WHERE user_id IN (2, 3);

-- Suppliers
INSERT INTO SUPPLIERS (supplier_id, supplier_name, contact_person, email, phone, address) VALUES
(1, 'Sigma Scientific', 'Rahul Verma', 'sales@sigmasci.example',   '9100000001', 'Chennai'),
(2, 'LabWorld India',   'Priya Das',   'orders@labworld.example',  '9100000002', 'Bengaluru');

-- Equipment
INSERT INTO EQUIPMENT (equipment_id, lab_id, supplier_id, equipment_name, model, serial_no, category, purchase_date, purchase_cost, status) VALUES
(1, 1, 1, 'Digital Microscope',        'DM-500', 'SN-DM500-001', 'Microscopy',         '2024-03-15',  85000.00, 'Available'),
(2, 1, 1, 'Centrifuge',                'CF-12K', 'SN-CF12K-002', 'Sample Preparation', '2023-11-02', 120000.00, 'Available'),
(3, 1, 2, 'Analytical Balance',        'AB-220', 'SN-AB220-003', 'Measurement',        '2024-06-20',  45000.00, 'Available'),
(4, 2, 2, 'Universal Testing Machine', 'UTM-50', 'SN-UTM50-004', 'Mechanical Testing', '2022-09-10', 450000.00, 'Available'),
(5, 2, 2, 'Hot Air Oven',              'HO-300', 'SN-HO300-005', 'Heating',            '2023-01-25',  32000.00, 'Available');

-- Chemicals (Sodium Hydroxide and Methanol are LOW on purpose, to light up the dashboard)
INSERT INTO CHEMICALS (chemical_id, lab_id, supplier_id, chemical_name, cas_number, formula, hazard_class, quantity, unit, reorder_level, expiry_date, storage_location) VALUES
(1, 1, 1, 'Acetone',           '67-64-1',   'C3H6O', 'Flammable', 25.00, 'L',  5.00, '2027-05-30', 'Cabinet A1'),
(2, 1, 1, 'Hydrochloric Acid', '7647-01-0', 'HCl',   'Corrosive', 12.50, 'L',  5.00, '2027-01-15', 'Acid Cabinet'),
(3, 1, 2, 'Sodium Hydroxide',  '1310-73-2', 'NaOH',  'Corrosive',  3.00, 'kg', 5.00, '2026-12-31', 'Cabinet B2'),
(4, 1, 2, 'Ethanol',           '64-17-5',   'C2H6O', 'Flammable', 40.00, 'L', 10.00, '2027-08-01', 'Cabinet A2'),
(5, 2, 1, 'Methanol',          '67-56-1',   'CH4O',  'Toxic',      8.00, 'L', 10.00, '2026-11-20', 'Cabinet C1');

-- Consumables
INSERT INTO CONSUMABLES (consumable_id, lab_id, supplier_id, item_name, unit, stock_qty, reorder_level) VALUES
(1, 1, 2, 'Nitrile Gloves (M)', 'box',  20,  5),
(2, 1, 2, 'Filter Paper',       'pack', 50, 10),
(3, 2, 2, 'Safety Goggles',     'pcs',  12,  5),
(4, 1, 1, 'Pipette Tips',       'box',   3,  5);

-- A past, completed maintenance record
INSERT INTO EQ_MAINTENANCE (equipment_id, performed_by, maint_type, description, start_date, end_date, cost, status) VALUES
(3, 2, 'Calibration', 'Annual calibration of analytical balance', '2025-12-01', '2025-12-02', 1500.00, 'Completed');

-- A booking for tomorrow (the conflict trigger checks this one too!)
INSERT INTO EQ_BOOKINGS (equipment_id, user_id, start_time, end_time, purpose, status) VALUES
(1, 3, TIMESTAMP(CURDATE() + INTERVAL 1 DAY, '10:00:00'), TIMESTAMP(CURDATE() + INTERVAL 1 DAY, '12:00:00'), 'Sample imaging', 'Confirmed');

-- An experiment log + what it used
INSERT INTO EXPERIMENT_LOGS (log_id, lab_id, user_id, title, objective, procedure_notes, observations, result_summary, experiment_date) VALUES
(1, 1, 3, 'Acetone Purity Test', 'Check the purity of the new acetone batch',
 'Weighed sample, ran standard purity procedure.', 'Clear, colourless, no residue.',
 'Purity within the accepted limit.', CURDATE() - INTERVAL 2 DAY);

INSERT INTO EXP_EQUIPMENT (log_id, equipment_id, usage_hours) VALUES (1, 3, 1.50);
INSERT INTO EXP_CHEMICALS (log_id, chemical_id, quantity_used) VALUES (1, 1, 0.50);

-- Issuing the acetone: the TRIGGER reduces stock 25.00 -> 24.50 and writes the audit log
INSERT INTO CHEMICAL_ISSUES (chemical_id, user_id, quantity_issued, purpose) VALUES
(1, 3, 0.50, 'Acetone purity test');

-- A pending consumable request, waiting for staff approval
INSERT INTO CONSUMABLE_REQUESTS (consumable_id, requested_by, quantity) VALUES
(1, 3, 2);
