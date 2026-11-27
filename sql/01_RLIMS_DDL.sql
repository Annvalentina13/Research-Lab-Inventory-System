-- =====================================================================
--  RLIMS - Research Lab Inventory Management System
--  File 1 of 2: DATABASE STRUCTURE (DDL)
--
--  Contains: 14 tables, 3 indexes, 3 views, 4 triggers, 3 stored procedures
--  Needs:    MySQL 8.0.16 or newer (older versions ignore CHECK rules)
--
--  HOW TO RUN (pick one):
--    Terminal:   mysql -u root -p < sql/01_RLIMS_DDL.sql
--    Workbench:  File > Open SQL Script > click the lightning bolt
--
--  WARNING: the first line DELETES the old 'rlims' database and rebuilds
--  it from scratch. Great while developing, but it erases your data!
-- =====================================================================

DROP DATABASE IF EXISTS rlims;
CREATE DATABASE rlims CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE rlims;


-- =====================================================================
--  PART 1: STRONG ENTITIES (they can exist on their own)
-- =====================================================================

-- 1. USERS  (ISA generalization: Admin / Lab Staff / Researcher
--    is stored in one table, with 'role' telling which kind it is)
CREATE TABLE USERS (
    user_id        INT          AUTO_INCREMENT,
    full_name      VARCHAR(100) NOT NULL,
    email          VARCHAR(120) NOT NULL,
    password_hash  VARCHAR(255) NOT NULL,          -- scrambled, never plain text
    role           ENUM('Admin','Lab Staff','Researcher') NOT NULL DEFAULT 'Researcher',
    phone          VARCHAR(15),
    department     VARCHAR(80),
    lab_id         INT          NULL,              -- FK added below (LABS doesn't exist yet)
    is_active      TINYINT(1)   NOT NULL DEFAULT 1,
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_users       PRIMARY KEY (user_id),
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT chk_users_email CHECK (email LIKE '%_@_%.__%')
);

-- 2. LABS
CREATE TABLE LABS (
    lab_id       INT          AUTO_INCREMENT,
    lab_name     VARCHAR(100) NOT NULL,
    building     VARCHAR(80)  NOT NULL,
    room_no      VARCHAR(20)  NOT NULL,
    capacity     INT          NOT NULL DEFAULT 10,
    incharge_id  INT          NULL,                -- the staff member in charge
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_labs          PRIMARY KEY (lab_id),
    CONSTRAINT uq_labs_name     UNIQUE (lab_name),
    CONSTRAINT uq_labs_location UNIQUE (building, room_no),
    CONSTRAINT chk_labs_capacity CHECK (capacity > 0),
    CONSTRAINT fk_labs_incharge FOREIGN KEY (incharge_id)
        REFERENCES USERS (user_id) ON DELETE SET NULL ON UPDATE CASCADE
);

-- Now that LABS exists, USERS can point to it (this solves the
-- "chicken and egg" problem: USERS needs LABS and LABS needs USERS).
ALTER TABLE USERS
    ADD CONSTRAINT fk_users_lab FOREIGN KEY (lab_id)
        REFERENCES LABS (lab_id) ON DELETE SET NULL ON UPDATE CASCADE;

-- 3. SUPPLIERS
CREATE TABLE SUPPLIERS (
    supplier_id     INT          AUTO_INCREMENT,
    supplier_name   VARCHAR(100) NOT NULL,
    contact_person  VARCHAR(100),
    email           VARCHAR(120),
    phone           VARCHAR(15),
    address         VARCHAR(255),
    CONSTRAINT pk_suppliers      PRIMARY KEY (supplier_id),
    CONSTRAINT uq_suppliers_name UNIQUE (supplier_name)
);

-- 4. EQUIPMENT
--    (no 'Booked' status: bookings are time slots, so "is it booked?"
--     is answered from EQ_BOOKINGS, not from a fixed status)
CREATE TABLE EQUIPMENT (
    equipment_id   INT           AUTO_INCREMENT,
    lab_id         INT           NOT NULL,
    supplier_id    INT           NULL,
    equipment_name VARCHAR(100)  NOT NULL,
    model          VARCHAR(80),
    serial_no      VARCHAR(60)   NOT NULL,
    category       VARCHAR(60),
    purchase_date  DATE,
    purchase_cost  DECIMAL(12,2) NOT NULL DEFAULT 0,
    status         ENUM('Available','Under Maintenance','Retired') NOT NULL DEFAULT 'Available',
    created_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_equipment        PRIMARY KEY (equipment_id),
    CONSTRAINT uq_equipment_serial UNIQUE (serial_no),
    CONSTRAINT chk_equipment_cost  CHECK (purchase_cost >= 0),
    CONSTRAINT fk_equipment_lab    FOREIGN KEY (lab_id)
        REFERENCES LABS (lab_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_equipment_supplier FOREIGN KEY (supplier_id)
        REFERENCES SUPPLIERS (supplier_id) ON DELETE SET NULL ON UPDATE CASCADE
);

-- 5. CHEMICALS
CREATE TABLE CHEMICALS (
    chemical_id      INT           AUTO_INCREMENT,
    lab_id           INT           NOT NULL,
    supplier_id      INT           NULL,
    chemical_name    VARCHAR(100)  NOT NULL,
    cas_number       VARCHAR(20)   NOT NULL,
    formula          VARCHAR(50),
    hazard_class     VARCHAR(20)   NOT NULL DEFAULT 'None',
    quantity         DECIMAL(10,2) NOT NULL DEFAULT 0,
    unit             VARCHAR(15)   NOT NULL DEFAULT 'g',
    reorder_level    DECIMAL(10,2) NOT NULL DEFAULT 10,
    expiry_date      DATE,
    storage_location VARCHAR(80),
    created_at       DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_chemicals       PRIMARY KEY (chemical_id),
    CONSTRAINT uq_chemicals_cas   UNIQUE (cas_number, lab_id),
    CONSTRAINT chk_chemicals_qty  CHECK (quantity >= 0),
    CONSTRAINT chk_chemicals_reorder CHECK (reorder_level >= 0),
    CONSTRAINT chk_chemicals_hazard CHECK (hazard_class IN
        ('None','Flammable','Corrosive','Toxic','Oxidizer','Irritant')),
    CONSTRAINT fk_chemicals_lab   FOREIGN KEY (lab_id)
        REFERENCES LABS (lab_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_chemicals_supplier FOREIGN KEY (supplier_id)
        REFERENCES SUPPLIERS (supplier_id) ON DELETE SET NULL ON UPDATE CASCADE
);

-- 6. CONSUMABLES (gloves, filter paper, pipette tips ...)
CREATE TABLE CONSUMABLES (
    consumable_id  INT          AUTO_INCREMENT,
    lab_id         INT          NOT NULL,
    supplier_id    INT          NULL,
    item_name      VARCHAR(100) NOT NULL,
    unit           VARCHAR(15)  NOT NULL DEFAULT 'pcs',
    stock_qty      INT          NOT NULL DEFAULT 0,
    reorder_level  INT          NOT NULL DEFAULT 5,
    CONSTRAINT pk_consumables      PRIMARY KEY (consumable_id),
    CONSTRAINT uq_consumables_item UNIQUE (item_name, lab_id),
    CONSTRAINT chk_consumables_stock   CHECK (stock_qty >= 0),
    CONSTRAINT chk_consumables_reorder CHECK (reorder_level >= 0),
    CONSTRAINT fk_consumables_lab  FOREIGN KEY (lab_id)
        REFERENCES LABS (lab_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_consumables_supplier FOREIGN KEY (supplier_id)
        REFERENCES SUPPLIERS (supplier_id) ON DELETE SET NULL ON UPDATE CASCADE
);

-- 7. EXPERIMENT_LOGS (the lab diary)
CREATE TABLE EXPERIMENT_LOGS (
    log_id          INT          AUTO_INCREMENT,
    lab_id          INT          NOT NULL,
    user_id         INT          NOT NULL,
    title           VARCHAR(150) NOT NULL,
    objective       TEXT,
    procedure_notes TEXT,
    observations    TEXT,
    result_summary  TEXT,
    experiment_date DATE         NOT NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_experiment_logs PRIMARY KEY (log_id),
    CONSTRAINT fk_explogs_lab  FOREIGN KEY (lab_id)
        REFERENCES LABS (lab_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_explogs_user FOREIGN KEY (user_id)
        REFERENCES USERS (user_id) ON DELETE RESTRICT ON UPDATE CASCADE
);


-- =====================================================================
--  PART 2: WEAK ENTITIES (they only make sense with a "parent" row)
-- =====================================================================

-- 8. EQ_BOOKINGS (needs an equipment + a user)
CREATE TABLE EQ_BOOKINGS (
    booking_id   INT          AUTO_INCREMENT,
    equipment_id INT          NOT NULL,
    user_id      INT          NOT NULL,
    start_time   DATETIME     NOT NULL,
    end_time     DATETIME     NOT NULL,
    purpose      VARCHAR(255),
    status       ENUM('Pending','Confirmed','Cancelled','Completed') NOT NULL DEFAULT 'Confirmed',
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_eq_bookings PRIMARY KEY (booking_id),
    CONSTRAINT chk_booking_times CHECK (end_time > start_time),
    CONSTRAINT fk_booking_equipment FOREIGN KEY (equipment_id)
        REFERENCES EQUIPMENT (equipment_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_booking_user FOREIGN KEY (user_id)
        REFERENCES USERS (user_id) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- 9. EQ_MAINTENANCE (needs an equipment)
CREATE TABLE EQ_MAINTENANCE (
    maintenance_id INT           AUTO_INCREMENT,
    equipment_id   INT           NOT NULL,
    performed_by   INT           NULL,
    maint_type     ENUM('Preventive','Corrective','Calibration') NOT NULL,
    description    VARCHAR(255),
    start_date     DATE          NOT NULL,
    end_date       DATE          NULL,
    cost           DECIMAL(10,2) NOT NULL DEFAULT 0,
    status         ENUM('Scheduled','In Progress','Completed') NOT NULL DEFAULT 'Scheduled',
    CONSTRAINT pk_eq_maintenance PRIMARY KEY (maintenance_id),
    CONSTRAINT chk_maint_cost  CHECK (cost >= 0),
    CONSTRAINT chk_maint_dates CHECK (end_date IS NULL OR end_date >= start_date),
    CONSTRAINT fk_maint_equipment FOREIGN KEY (equipment_id)
        REFERENCES EQUIPMENT (equipment_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_maint_user FOREIGN KEY (performed_by)
        REFERENCES USERS (user_id) ON DELETE SET NULL ON UPDATE CASCADE
);

-- 10. CHEMICAL_ISSUES (needs a chemical + a user)
CREATE TABLE CHEMICAL_ISSUES (
    issue_id        INT           AUTO_INCREMENT,
    chemical_id     INT           NOT NULL,
    user_id         INT           NOT NULL,
    quantity_issued DECIMAL(10,2) NOT NULL,
    issue_date      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    purpose         VARCHAR(255),
    CONSTRAINT pk_chemical_issues PRIMARY KEY (issue_id),
    CONSTRAINT chk_issue_qty CHECK (quantity_issued > 0),
    CONSTRAINT fk_issue_chemical FOREIGN KEY (chemical_id)
        REFERENCES CHEMICALS (chemical_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_issue_user FOREIGN KEY (user_id)
        REFERENCES USERS (user_id) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- 11. CONSUMABLE_REQUESTS (needs a consumable + a requester)
CREATE TABLE CONSUMABLE_REQUESTS (
    request_id    INT          AUTO_INCREMENT,
    consumable_id INT          NOT NULL,
    requested_by  INT          NOT NULL,
    quantity      INT          NOT NULL,
    status        ENUM('Pending','Approved','Rejected') NOT NULL DEFAULT 'Pending',
    reviewed_by   INT          NULL,
    request_date  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_date DATETIME     NULL,
    remarks       VARCHAR(255),
    CONSTRAINT pk_consumable_requests PRIMARY KEY (request_id),
    CONSTRAINT chk_request_qty CHECK (quantity > 0),
    CONSTRAINT fk_request_consumable FOREIGN KEY (consumable_id)
        REFERENCES CONSUMABLES (consumable_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_request_requester FOREIGN KEY (requested_by)
        REFERENCES USERS (user_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_request_reviewer FOREIGN KEY (reviewed_by)
        REFERENCES USERS (user_id) ON DELETE SET NULL ON UPDATE CASCADE
);

-- 12. AUDIT_LOGS (the history book: who changed what, and when)
CREATE TABLE AUDIT_LOGS (
    audit_id    BIGINT       AUTO_INCREMENT,
    table_name  VARCHAR(50)  NOT NULL,
    record_id   INT          NULL,
    action      ENUM('INSERT','UPDATE','DELETE') NOT NULL,
    changed_by  INT          NULL,
    details     VARCHAR(500),
    changed_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_audit_logs PRIMARY KEY (audit_id),
    CONSTRAINT fk_audit_user FOREIGN KEY (changed_by)
        REFERENCES USERS (user_id) ON DELETE SET NULL ON UPDATE CASCADE
);

-- 13. EXP_EQUIPMENT (which equipment an experiment used)
CREATE TABLE EXP_EQUIPMENT (
    log_id       INT          NOT NULL,
    equipment_id INT          NOT NULL,
    usage_hours  DECIMAL(5,2) NOT NULL DEFAULT 0,
    CONSTRAINT pk_exp_equipment PRIMARY KEY (log_id, equipment_id),
    CONSTRAINT chk_expeq_hours CHECK (usage_hours >= 0),
    CONSTRAINT fk_expeq_log FOREIGN KEY (log_id)
        REFERENCES EXPERIMENT_LOGS (log_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_expeq_equipment FOREIGN KEY (equipment_id)
        REFERENCES EQUIPMENT (equipment_id) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- 14. EXP_CHEMICALS (which chemicals an experiment used)
CREATE TABLE EXP_CHEMICALS (
    log_id        INT           NOT NULL,
    chemical_id   INT           NOT NULL,
    quantity_used DECIMAL(10,2) NOT NULL,
    CONSTRAINT pk_exp_chemicals PRIMARY KEY (log_id, chemical_id),
    CONSTRAINT chk_expchem_qty CHECK (quantity_used > 0),
    CONSTRAINT fk_expchem_log FOREIGN KEY (log_id)
        REFERENCES EXPERIMENT_LOGS (log_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_expchem_chemical FOREIGN KEY (chemical_id)
        REFERENCES CHEMICALS (chemical_id) ON DELETE RESTRICT ON UPDATE CASCADE
);


-- =====================================================================
--  PART 3: INDEXES (make common searches faster)
-- =====================================================================
CREATE INDEX idx_booking_slot   ON EQ_BOOKINGS (equipment_id, start_time, end_time);
CREATE INDEX idx_chem_expiry    ON CHEMICALS (expiry_date);
CREATE INDEX idx_audit_table    ON AUDIT_LOGS (table_name, changed_at);


-- =====================================================================
--  PART 4: VIEWS (saved "ready-made" queries; the dashboard reads these)
-- =====================================================================

-- Chemicals that are running low
CREATE VIEW vw_low_stock_chemicals AS
SELECT c.chemical_id, c.chemical_name, l.lab_name,
       c.quantity, c.unit, c.reorder_level, c.expiry_date
FROM CHEMICALS c
JOIN LABS l ON l.lab_id = c.lab_id
WHERE c.quantity <= c.reorder_level;

-- Bookings that are still upcoming or happening now
CREATE VIEW vw_active_bookings AS
SELECT b.booking_id, b.start_time, b.end_time, b.status,
       e.equipment_id, e.equipment_name, l.lab_name,
       u.user_id, u.full_name AS booked_by
FROM EQ_BOOKINGS b
JOIN EQUIPMENT e ON e.equipment_id = b.equipment_id
JOIN LABS l      ON l.lab_id       = e.lab_id
JOIN USERS u     ON u.user_id      = b.user_id
WHERE b.status IN ('Pending','Confirmed')
  AND b.end_time >= NOW();

-- One-row scoreboard for the dashboard
CREATE VIEW vw_dashboard_summary AS
SELECT
    (SELECT COUNT(*) FROM LABS)                                           AS total_labs,
    (SELECT COUNT(*) FROM EQUIPMENT WHERE status <> 'Retired')            AS total_equipment,
    (SELECT COUNT(*) FROM EQUIPMENT WHERE status = 'Under Maintenance')   AS under_maintenance,
    (SELECT COUNT(*) FROM vw_active_bookings)                             AS active_bookings,
    (SELECT COUNT(*) FROM vw_low_stock_chemicals)                         AS low_stock_chemicals,
    (SELECT COUNT(*) FROM CONSUMABLE_REQUESTS WHERE status = 'Pending')   AS pending_requests,
    (SELECT COUNT(*) FROM EXPERIMENT_LOGS)                                AS total_experiments;


-- =====================================================================
--  PART 5: TRIGGERS (automatic rules; MySQL runs them by itself)
--  DELIMITER tells MySQL "a ; inside the body is not the end yet".
-- =====================================================================
DELIMITER $$

-- Trigger 1: refuse to issue more chemical than we have
CREATE TRIGGER trg_chem_issue_check
BEFORE INSERT ON CHEMICAL_ISSUES
FOR EACH ROW
BEGIN
    DECLARE v_stock DECIMAL(10,2);

    SELECT quantity INTO v_stock
      FROM CHEMICALS WHERE chemical_id = NEW.chemical_id;

    IF v_stock IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Chemical not found';
    END IF;

    IF NEW.quantity_issued > v_stock THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Insufficient chemical stock';
    END IF;
END$$

-- Trigger 2: after a chemical is issued, reduce stock + write to history
CREATE TRIGGER trg_chem_issue_after
AFTER INSERT ON CHEMICAL_ISSUES
FOR EACH ROW
BEGIN
    UPDATE CHEMICALS
       SET quantity = quantity - NEW.quantity_issued
     WHERE chemical_id = NEW.chemical_id;

    INSERT INTO AUDIT_LOGS (table_name, record_id, action, changed_by, details)
    VALUES ('CHEMICAL_ISSUES', NEW.issue_id, 'INSERT', NEW.user_id,
            CONCAT('Issued ', NEW.quantity_issued, ' of chemical #', NEW.chemical_id));
END$$

-- Trigger 3: no double-booking, and no booking broken/retired equipment
CREATE TRIGGER trg_booking_conflict
BEFORE INSERT ON EQ_BOOKINGS
FOR EACH ROW
BEGIN
    DECLARE v_status    VARCHAR(20);
    DECLARE v_conflicts INT;

    SELECT status INTO v_status
      FROM EQUIPMENT WHERE equipment_id = NEW.equipment_id;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Equipment not found';
    END IF;

    IF v_status IN ('Under Maintenance', 'Retired') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Equipment is not available for booking';
    END IF;

    -- Two time slots overlap when: new_start < old_end AND new_end > old_start
    SELECT COUNT(*) INTO v_conflicts
      FROM EQ_BOOKINGS
     WHERE equipment_id = NEW.equipment_id
       AND status IN ('Pending', 'Confirmed')
       AND NEW.start_time < end_time
       AND NEW.end_time   > start_time;

    IF v_conflicts > 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Time slot already booked for this equipment';
    END IF;
END$$

-- Trigger 4: when maintenance is marked Completed, equipment is Available again
CREATE TRIGGER trg_maint_complete
AFTER UPDATE ON EQ_MAINTENANCE
FOR EACH ROW
BEGIN
    IF NEW.status = 'Completed' AND OLD.status <> 'Completed' THEN
        UPDATE EQUIPMENT
           SET status = 'Available'
         WHERE equipment_id = NEW.equipment_id
           AND status = 'Under Maintenance';
    END IF;
END$$


-- =====================================================================
--  PART 6: STORED PROCEDURES (saved mini-programs inside MySQL)
--  Each one is a TRANSACTION: all steps succeed, or none of them do.
-- =====================================================================

-- Procedure 1: approve a consumable request
CREATE PROCEDURE sp_approve_consumable_request(
    IN p_request_id  INT,
    IN p_reviewer_id INT
)
BEGIN
    DECLARE v_consumable_id INT;
    DECLARE v_qty           INT;
    DECLARE v_status        VARCHAR(20);
    DECLARE v_stock         INT;

    -- If anything goes wrong: undo everything, then pass the error on
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT consumable_id, quantity, status
      INTO v_consumable_id, v_qty, v_status
      FROM CONSUMABLE_REQUESTS
     WHERE request_id = p_request_id
       FOR UPDATE;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Request not found';
    END IF;
    IF v_status <> 'Pending' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Request has already been processed';
    END IF;

    SELECT stock_qty INTO v_stock
      FROM CONSUMABLES
     WHERE consumable_id = v_consumable_id
       FOR UPDATE;

    IF v_stock < v_qty THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Insufficient consumable stock';
    END IF;

    UPDATE CONSUMABLES
       SET stock_qty = stock_qty - v_qty
     WHERE consumable_id = v_consumable_id;

    UPDATE CONSUMABLE_REQUESTS
       SET status = 'Approved', reviewed_by = p_reviewer_id, reviewed_date = NOW()
     WHERE request_id = p_request_id;

    INSERT INTO AUDIT_LOGS (table_name, record_id, action, changed_by, details)
    VALUES ('CONSUMABLE_REQUESTS', p_request_id, 'UPDATE', p_reviewer_id,
            CONCAT('Approved; stock reduced by ', v_qty));

    COMMIT;
END$$

-- Procedure 2: reject a consumable request
CREATE PROCEDURE sp_reject_consumable_request(
    IN p_request_id  INT,
    IN p_reviewer_id INT,
    IN p_remarks     VARCHAR(255)
)
BEGIN
    DECLARE v_status VARCHAR(20);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT status INTO v_status
      FROM CONSUMABLE_REQUESTS
     WHERE request_id = p_request_id
       FOR UPDATE;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Request not found';
    END IF;
    IF v_status <> 'Pending' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Request has already been processed';
    END IF;

    UPDATE CONSUMABLE_REQUESTS
       SET status = 'Rejected', reviewed_by = p_reviewer_id,
           reviewed_date = NOW(), remarks = p_remarks
     WHERE request_id = p_request_id;

    INSERT INTO AUDIT_LOGS (table_name, record_id, action, changed_by, details)
    VALUES ('CONSUMABLE_REQUESTS', p_request_id, 'UPDATE', p_reviewer_id,
            'Request rejected');

    COMMIT;
END$$

-- Procedure 3: start maintenance (log it + mark equipment as Under Maintenance)
CREATE PROCEDURE sp_start_maintenance(
    IN p_equipment_id INT,
    IN p_user_id      INT,
    IN p_type         VARCHAR(20),
    IN p_description  VARCHAR(255),
    IN p_cost         DECIMAL(10,2)
)
BEGIN
    DECLARE v_status VARCHAR(20);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT status INTO v_status
      FROM EQUIPMENT
     WHERE equipment_id = p_equipment_id
       FOR UPDATE;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Equipment not found';
    END IF;
    IF v_status = 'Under Maintenance' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Equipment is already under maintenance';
    END IF;
    IF v_status = 'Retired' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Retired equipment cannot be maintained';
    END IF;

    INSERT INTO EQ_MAINTENANCE
        (equipment_id, performed_by, maint_type, description, start_date, cost, status)
    VALUES
        (p_equipment_id, p_user_id, p_type, p_description, CURDATE(), p_cost, 'In Progress');

    UPDATE EQUIPMENT SET status = 'Under Maintenance'
     WHERE equipment_id = p_equipment_id;

    INSERT INTO AUDIT_LOGS (table_name, record_id, action, changed_by, details)
    VALUES ('EQUIPMENT', p_equipment_id, 'UPDATE', p_user_id,
            CONCAT('Maintenance started (', p_type, ')'));

    COMMIT;
END$$

DELIMITER ;

-- Done! Now run 02_RLIMS_seed.sql to add sample data.
