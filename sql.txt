-- =====================================================================
-- 高雄大學設備管理系統  nuk_equipment_db  (修正版)
-- 需求：MySQL 8.0.16+（CHECK 才會被強制執行；MariaDB 需 10.2.1+）
-- =====================================================================

CREATE DATABASE IF NOT EXISTS nuk_equipment_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE nuk_equipment_db;

SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS DEFICIENCY_ITEM;
DROP TABLE IF EXISTS INSPECTION;
DROP TABLE IF EXISTS DISPOSAL_APP;
DROP TABLE IF EXISTS EQUIPMENT;
DROP TABLE IF EXISTS ANNOUNCEMENT;
DROP TABLE IF EXISTS EQUIPMENT_ADMIN;
DROP TABLE IF EXISTS FACULTY_STAFF;
DROP TABLE IF EXISTS DISPOSAL_STAFF;
DROP TABLE IF EXISTS `USER`;

SET FOREIGN_KEY_CHECKS = 1;

-- ---------------------------------------------------------------------
-- USER（超類）：Role 欄位配合 UNIQUE(UserID, Role) 與子類別的複合 FK，
-- 用來強制 disjoint（一人只能是一種角色）
-- ---------------------------------------------------------------------
CREATE TABLE `USER` (
    UserID VARCHAR(20)  NOT NULL,
    Name   VARCHAR(50)  NOT NULL,
    Unit   VARCHAR(100) NOT NULL,
    Title  VARCHAR(50)  NOT NULL,
    Phone  VARCHAR(30)  NULL,
    Email  VARCHAR(100) NULL,
    Role   VARCHAR(10)  NOT NULL,
    PRIMARY KEY (UserID),
    UNIQUE KEY uq_user_role (UserID, Role),
    CONSTRAINT chk_user_role CHECK (Role IN ('ADMIN', 'DISPOSAL', 'FACULTY'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 三個子類別
-- Role 有 CHECK，所以此 FK 的 ON DELETE / ON UPDATE 必須是 RESTRICT
-- （刪除使用者時要先刪子類別那筆）
-- ---------------------------------------------------------------------
CREATE TABLE DISPOSAL_STAFF (
    UserID VARCHAR(20) NOT NULL,
    Role   VARCHAR(10) NOT NULL DEFAULT 'DISPOSAL',
    PRIMARY KEY (UserID),
    CONSTRAINT chk_disposal_staff_role CHECK (Role = 'DISPOSAL'),
    CONSTRAINT fk_disposal_staff_user
        FOREIGN KEY (UserID, Role) REFERENCES `USER`(UserID, Role)
        ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE FACULTY_STAFF (
    UserID VARCHAR(20) NOT NULL,
    Role   VARCHAR(10) NOT NULL DEFAULT 'FACULTY',
    PRIMARY KEY (UserID),
    CONSTRAINT chk_faculty_staff_role CHECK (Role = 'FACULTY'),
    CONSTRAINT fk_faculty_staff_user
        FOREIGN KEY (UserID, Role) REFERENCES `USER`(UserID, Role)
        ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE EQUIPMENT_ADMIN (
    UserID VARCHAR(20) NOT NULL,
    Role   VARCHAR(10) NOT NULL DEFAULT 'ADMIN',
    PRIMARY KEY (UserID),
    CONSTRAINT chk_equipment_admin_role CHECK (Role = 'ADMIN'),
    CONSTRAINT fk_equipment_admin_user
        FOREIGN KEY (UserID, Role) REFERENCES `USER`(UserID, Role)
        ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- ANNOUNCEMENT：每則公告必須且僅能由一種角色發布
-- CHECK 用到 DisposalStaffID / AdminID，所以這兩個 FK 全部用 RESTRICT
-- ---------------------------------------------------------------------
CREATE TABLE ANNOUNCEMENT (
    AnnouncementID  VARCHAR(20)  NOT NULL,
    PostDate        DATE         NOT NULL,
    Type            VARCHAR(30)  NOT NULL,
    Title           VARCHAR(150) NOT NULL,
    Content         TEXT         NOT NULL,
    DisposalStaffID VARCHAR(20)  NULL,
    AdminID         VARCHAR(20)  NULL,
    PRIMARY KEY (AnnouncementID),
    CONSTRAINT chk_ann_type
        CHECK (Type IN ('抽查時程', '報廢庫房開放', '其他')),
    CONSTRAINT chk_ann_one_poster
        CHECK ((DisposalStaffID IS NULL) <> (AdminID IS NULL)),
    CONSTRAINT fk_announcement_disposal_staff
        FOREIGN KEY (DisposalStaffID) REFERENCES DISPOSAL_STAFF(UserID)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_announcement_admin
        FOREIGN KEY (AdminID) REFERENCES EQUIPMENT_ADMIN(UserID)
        ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- EQUIPMENT：每件設備必須有一位保管人（total participation）
-- ---------------------------------------------------------------------
CREATE TABLE EQUIPMENT (
    PropertyNo    VARCHAR(30)  NOT NULL,
    Name          VARCHAR(100) NOT NULL,
    PurchaseDate  DATE         NOT NULL,
    Location      VARCHAR(100) NOT NULL,
    BelongingUnit VARCHAR(100) NOT NULL,
    FundingSource VARCHAR(100) NOT NULL,
    Status        VARCHAR(30)  NOT NULL,
    UsefulLife    INT          NOT NULL,
    CustodianID   VARCHAR(20)  NOT NULL,
    PRIMARY KEY (PropertyNo),
    CONSTRAINT chk_eq_status
        CHECK (Status IN ('使用中', '抽查異常', '報廢申請中', '已報廢')),
    CONSTRAINT chk_eq_life CHECK (UsefulLife > 0),
    CONSTRAINT fk_equipment_custodian
        FOREIGN KEY (CustodianID) REFERENCES FACULTY_STAFF(UserID)
        ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- DISPOSAL_APP
--  * 待審：ReviewerID、ReviewDate 必須為 NULL
--  * 同意／駁回：ReviewerID、ReviewDate 必須有值
--  * 駁回：RejectReason 必填
--  * PendingKey + UNIQUE：同一件設備同時間最多一筆「待審」申請
-- CHECK 用到 ReviewerID，所以該 FK 用 RESTRICT
-- ---------------------------------------------------------------------
CREATE TABLE DISPOSAL_APP (
    ApplicationID VARCHAR(20)  NOT NULL,
    ApplyDate     DATE         NOT NULL,
    ReviewDate    DATE         NULL,
    RejectReason  VARCHAR(255) NULL,
    Status        VARCHAR(30)  NOT NULL,
    ApplicantID   VARCHAR(20)  NOT NULL,
    ReviewerID    VARCHAR(20)  NULL,
    PropertyNo    VARCHAR(30)  NOT NULL,
    PendingKey    VARCHAR(30)
        GENERATED ALWAYS AS (CASE WHEN Status = '待審' THEN PropertyNo ELSE NULL END) VIRTUAL,
    PRIMARY KEY (ApplicationID),
    UNIQUE KEY uq_one_pending_per_equipment (PendingKey),
    CONSTRAINT chk_app_status
        CHECK (Status IN ('待審', '同意', '駁回')),
    CONSTRAINT chk_app_pending
        CHECK (Status <> '待審' OR (ReviewerID IS NULL AND ReviewDate IS NULL)),
    CONSTRAINT chk_app_reviewed
        CHECK (Status = '待審' OR (ReviewerID IS NOT NULL AND ReviewDate IS NOT NULL)),
    CONSTRAINT chk_app_reject
        CHECK (Status <> '駁回' OR RejectReason IS NOT NULL),
    CONSTRAINT chk_app_date
        CHECK (ReviewDate IS NULL OR ReviewDate >= ApplyDate),
    CONSTRAINT fk_disposal_app_applicant
        FOREIGN KEY (ApplicantID) REFERENCES FACULTY_STAFF(UserID)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_disposal_app_reviewer
        FOREIGN KEY (ReviewerID) REFERENCES DISPOSAL_STAFF(UserID)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_disposal_app_equipment
        FOREIGN KEY (PropertyNo) REFERENCES EQUIPMENT(PropertyNo)
        ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- INSPECTION
-- ---------------------------------------------------------------------
CREATE TABLE INSPECTION (
    InspectionID VARCHAR(20) NOT NULL,
    InspectDate  DATE        NOT NULL,
    Result       VARCHAR(50) NOT NULL,
    PropertyNo   VARCHAR(30) NOT NULL,
    AdminID      VARCHAR(20) NOT NULL,
    PRIMARY KEY (InspectionID),
    CONSTRAINT chk_insp_result CHECK (Result IN ('通過', '有缺失')),
    CONSTRAINT fk_inspection_equipment
        FOREIGN KEY (PropertyNo) REFERENCES EQUIPMENT(PropertyNo)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_inspection_admin
        FOREIGN KEY (AdminID) REFERENCES EQUIPMENT_ADMIN(UserID)
        ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- DEFICIENCY_ITEM（弱實體）：結案時必須有改善日期
-- ---------------------------------------------------------------------
CREATE TABLE DEFICIENCY_ITEM (
    InspectionID  VARCHAR(20)  NOT NULL,
    ItemNo        INT          NOT NULL,
    Description   VARCHAR(255) NOT NULL,
    ImproveDate   DATE         NULL,
    ImproveResult VARCHAR(255) NULL,
    Closed        TINYINT(1)   NOT NULL DEFAULT 0,
    PRIMARY KEY (InspectionID, ItemNo),
    CONSTRAINT chk_def_closed
        CHECK (Closed IN (0, 1)),
    CONSTRAINT chk_def_closed_date
        CHECK (Closed = 0 OR ImproveDate IS NOT NULL),
    CONSTRAINT fk_deficiency_inspection
        FOREIGN KEY (InspectionID) REFERENCES INSPECTION(InspectionID)
        ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =====================================================================
-- Seed data（插入順序：USER → 子類別 → 其他）
-- =====================================================================
INSERT INTO `USER` (UserID, Name, Unit, Title, Phone, Email, Role) VALUES
('A001', '陳管理', '總務處保管組', '設備管理員', '07-5919001', 'admin@nuk.edu.tw',    'ADMIN'),
('D001', '林報廢', '總務處保管組', '報廢承辦人', '07-5919002', 'disposal@nuk.edu.tw', 'DISPOSAL'),
('F001', '王教授', '資訊工程學系', '教授',       '07-5919003', 'wang@nuk.edu.tw',     'FACULTY'),
('F002', '張老師', '電機工程學系', '副教授',     '07-5919004', 'chang@nuk.edu.tw',    'FACULTY');

INSERT INTO EQUIPMENT_ADMIN (UserID) VALUES ('A001');
INSERT INTO DISPOSAL_STAFF  (UserID) VALUES ('D001');
INSERT INTO FACULTY_STAFF   (UserID) VALUES ('F001'), ('F002');

INSERT INTO EQUIPMENT (
    PropertyNo, Name, PurchaseDate, Location, BelongingUnit,
    FundingSource, Status, UsefulLife, CustodianID
) VALUES
('EQ-112-001', '高階伺服器主機', '2023-09-01', '理學院 302 機房',   '資訊工程學系', '校務基金',   '使用中',     5, 'F001'),
('EQ-110-002', '數位示波器',     '2021-03-15', '工學院 205 實驗室', '電機工程學系', '教育部補助', '報廢申請中', 5, 'F002');

-- 抽查時程公告：設備管理人員發布
-- 報廢庫房公告：報廢處理人員發布
INSERT INTO ANNOUNCEMENT (
    AnnouncementID, PostDate, Type, Title, Content, DisposalStaffID, AdminID
) VALUES
('ANN-001', '2026-12-01', '抽查時程',     '115學年度設備抽查通知',
 '請各單位配合於期限內完成設備抽查與缺失改善填報。', NULL, 'A001'),
('ANN-002', '2026-12-01', '報廢庫房開放', '115學年度報廢庫房開放時間通知',
 '請各單位於報廢庫房開放期間辦理報廢設備繳交。', 'D001', NULL);

INSERT INTO INSPECTION (
    InspectionID, InspectDate, Result, PropertyNo, AdminID
) VALUES
('INSP-001', '2026-12-10', '有缺失', 'EQ-110-002', 'A001');

INSERT INTO DEFICIENCY_ITEM (
    InspectionID, ItemNo, Description, ImproveDate, ImproveResult, Closed
) VALUES
('INSP-001', 1, '旋鈕接觸不良，需評估維修或報廢', NULL, NULL, 0);

-- 待審：ReviewerID、ReviewDate 為 NULL
INSERT INTO DISPOSAL_APP (
    ApplicationID, ApplyDate, ReviewDate, RejectReason, Status,
    ApplicantID, ReviewerID, PropertyNo
) VALUES
('DISP-001', '2026-12-12', NULL, NULL, '待審', 'F002', NULL, 'EQ-110-002');