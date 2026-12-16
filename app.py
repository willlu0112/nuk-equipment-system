from functools import wraps
import os
from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, session, url_for
import db

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key-change-me")

ROLE_LABELS = {
    "EQUIPMENT_ADMIN": "設備管理人員",
    "DISPOSAL_STAFF": "報廢處理人員",
    "FACULTY_STAFF": "教職員",
}


def get_user_roles(user_id: str) -> list[str]:
    roles = []
    if db.query_one("SELECT UserID FROM EQUIPMENT_ADMIN WHERE UserID = %s", (user_id,)):
        roles.append("EQUIPMENT_ADMIN")
    if db.query_one("SELECT UserID FROM DISPOSAL_STAFF WHERE UserID = %s", (user_id,)):
        roles.append("DISPOSAL_STAFF")
    if db.query_one("SELECT UserID FROM FACULTY_STAFF WHERE UserID = %s", (user_id,)):
        roles.append("FACULTY_STAFF")
    return roles


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return {
        "UserID": user_id,
        "Name": session.get("user_name"),
        "Unit": session.get("user_unit"),
        "Title": session.get("user_title"),
        "roles": session.get("roles", []),
    }


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("請先登入系統。", "warning")
            return redirect(url_for("login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles):
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            user_roles = set(session.get("roles", []))
            if not user_roles.intersection(allowed_roles):
                flash("你的帳號權限不足，無法存取此功能。", "danger")
                return redirect(url_for("dashboard"))
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


@app.context_processor
def inject_globals():
    return {
        "current_user": current_user(),
        "role_labels": ROLE_LABELS,
    }


@app.route("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user_id = request.form.get("user_id", "").strip()
        if not user_id:
            flash("請輸入使用者編號（UserID）。", "warning")
            return render_template("login.html")

        user = db.query_one(
            "SELECT UserID, Name, Unit, Title, Phone, Email FROM USER WHERE UserID = %s",
            (user_id,),
        )
        if not user:
            flash(f"找不到使用者編號「{user_id}」，請確認後再試。", "danger")
            return render_template("login.html")

        roles = get_user_roles(user["UserID"])
        session.clear()
        session["user_id"] = user["UserID"]
        session["user_name"] = user["Name"]
        session["user_unit"] = user["Unit"]
        session["user_title"] = user["Title"]
        session["roles"] = roles

        flash(f"歡迎回來，{user['Name']}！", "success")
        next_url = request.args.get("next")
        if next_url and next_url.startswith("/"):
            return redirect(next_url)
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("已登出系統。", "info")
    return redirect(url_for("login"))

#公告發布與管理
@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    announcements = db.query_all(
        """
        SELECT a.AnnouncementID, a.PostDate, a.Type, a.Title, a.Content,
               u_adm.Name AS AdminName, u_disp.Name AS DisposalName
        FROM ANNOUNCEMENT a
        LEFT JOIN USER u_adm ON a.AdminID = u_adm.UserID
        LEFT JOIN USER u_disp ON a.DisposalStaffID = u_disp.UserID
        ORDER BY a.PostDate DESC, a.AnnouncementID DESC
        """
    )
    return render_template(
        "dashboard.html",
        announcements=announcements,
        allowed_ann_types=get_allowed_announcement_types(user["roles"]),
        today=date.today().isoformat(),
    )

ADMIN_ANN_TYPES = ("抽查時程", "其他")
DISPOSAL_ANN_TYPES = ("報廢庫房開放", "其他")


def get_allowed_announcement_types(roles: list[str]) -> list[str]:
    allowed = []
    if "EQUIPMENT_ADMIN" in roles:
        for t in ADMIN_ANN_TYPES:
            if t not in allowed:
                allowed.append(t)
    if "DISPOSAL_STAFF" in roles:
        for t in DISPOSAL_ANN_TYPES:
            if t not in allowed:
                allowed.append(t)
    return allowed


@app.route("/announcements/create", methods=["POST"])
@login_required
def create_announcement():
    user = current_user()
    roles = user["roles"]
    allowed_types = get_allowed_announcement_types(roles)

    if not allowed_types:
        flash("你的帳號身分無法發布公告。", "danger")
        return redirect(url_for("dashboard"))

    announcement_id = request.form.get("announcement_id", "").strip()
    post_date = request.form.get("post_date", "").strip() or date.today().isoformat()
    ann_type = request.form.get("ann_type", "").strip()
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()

    if not all([announcement_id, post_date, ann_type, title, content]):
        flash("請完整填寫公告編號、發布日期、類型、標題與內容。", "warning")
        return redirect(url_for("dashboard"))

    if ann_type not in allowed_types:
        flash(f"你的角色無法發布「{ann_type}」類型的公告。", "danger")
        return redirect(url_for("dashboard"))

    admin_id = user["UserID"] if ("EQUIPMENT_ADMIN" in roles and ann_type in ADMIN_ANN_TYPES) else None
    disposal_id = None if admin_id else (user["UserID"] if "DISPOSAL_STAFF" in roles else None)

    try:
        db.execute_sql(
            """
            INSERT INTO ANNOUNCEMENT (
                AnnouncementID, PostDate, Type, Title, Content, DisposalStaffID, AdminID
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (announcement_id, post_date, ann_type, title, content, disposal_id, admin_id),
        )
        flash(f"已發布公告「{title}」。", "success")
    except Exception as e:
        flash(f"發布公告失敗：{e}", "danger")

    return redirect(url_for("dashboard"))


#設備管理
ALLOWED_EQUIPMENT_STATUSES = ("使用中", "抽查異常", "報廢申請中", "已報廢")


def get_faculty_options():
    return db.query_all(
        """
        SELECT u.UserID, u.Name, u.Unit
        FROM FACULTY_STAFF fs
        JOIN USER u ON fs.UserID = u.UserID
        ORDER BY u.UserID
        """
    )


@app.route("/equipment", methods=["GET", "POST"])
@roles_required("EQUIPMENT_ADMIN", "FACULTY_STAFF")
def equipment_list():
    user = current_user()
    can_manage = "EQUIPMENT_ADMIN" in user["roles"]

    if request.method == "POST":
        if not can_manage:
            flash("只有設備管理人員可以新增設備。", "danger")
            return redirect(url_for("equipment_list"))

        property_no = request.form.get("property_no", "").strip()
        name = request.form.get("name", "").strip()
        purchase_date = request.form.get("purchase_date", "").strip()
        location = request.form.get("location", "").strip()
        belonging_unit = request.form.get("belonging_unit", "").strip()
        funding_source = request.form.get("funding_source", "").strip()
        status = request.form.get("status", "使用中").strip()
        custodian_id = request.form.get("custodian_id", "").strip()

        try:
            useful_life = int(request.form.get("useful_life", "0"))
        except ValueError:
            useful_life = 0

        if not all([property_no, name, purchase_date, location, belonging_unit, funding_source, custodian_id]):
            flash("請完整填寫所有必填欄位。", "warning")
            return redirect(url_for("equipment_list"))

        if status not in ALLOWED_EQUIPMENT_STATUSES:
            flash("設備狀態不合法。", "danger")
            return redirect(url_for("equipment_list"))

        if useful_life <= 0:
            flash("耐用年限必須是大於 0 的整數。", "warning")
            return redirect(url_for("equipment_list"))

        try:
            db.execute_sql(
                """
                INSERT INTO EQUIPMENT (
                    PropertyNo, Name, PurchaseDate, Location, BelongingUnit,
                    FundingSource, Status, UsefulLife, CustodianID
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    property_no, name, purchase_date, location, belonging_unit,
                    funding_source, status, useful_life, custodian_id,
                ),
            )
            flash(f"已新增設備「{property_no} - {name}」。", "success")
        except Exception as e:
            flash(f"新增設備失敗：{e}", "danger")

        return redirect(url_for("equipment_list"))

    keyword = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()

    sql = """
        SELECT e.PropertyNo, e.Name, e.PurchaseDate, e.Location,
               e.BelongingUnit, e.FundingSource, e.Status, e.UsefulLife,
               e.CustodianID, u.Name AS CustodianName
        FROM EQUIPMENT e
        LEFT JOIN USER u ON e.CustodianID = u.UserID
        WHERE 1=1
    """
    params = []

    if keyword:
        sql += " AND (e.PropertyNo LIKE %s OR e.Name LIKE %s OR e.Location LIKE %s OR e.BelongingUnit LIKE %s)"
        like_q = f"%{keyword}%"
        params.extend([like_q, like_q, like_q, like_q])

    if status_filter in ALLOWED_EQUIPMENT_STATUSES:
        sql += " AND e.Status = %s"
        params.append(status_filter)

    sql += " ORDER BY e.PropertyNo"

    rows = db.query_all(sql, params)
    faculty_options = get_faculty_options()

    return render_template(
        "equipment.html",
        items=rows,
        can_manage=can_manage,
        statuses=ALLOWED_EQUIPMENT_STATUSES,
        faculty_options=faculty_options,
        keyword=keyword,
        status_filter=status_filter,
    )


@app.route("/equipment/<property_no>/update", methods=["POST"])
@roles_required("EQUIPMENT_ADMIN")
def update_equipment(property_no):
    name = request.form.get("name", "").strip()
    location = request.form.get("location", "").strip()
    belonging_unit = request.form.get("belonging_unit", "").strip()
    funding_source = request.form.get("funding_source", "").strip()
    status = request.form.get("status", "").strip()
    custodian_id = request.form.get("custodian_id", "").strip()

    try:
        useful_life = int(request.form.get("useful_life", "0"))
    except ValueError:
        useful_life = 0

    if not all([name, location, belonging_unit, funding_source, custodian_id]):
        flash("請完整填寫設備修改欄位。", "warning")
        return redirect(url_for("equipment_list"))

    if status not in ALLOWED_EQUIPMENT_STATUSES:
        flash("設備狀態不合法。", "danger")
        return redirect(url_for("equipment_list"))

    if useful_life <= 0:
        flash("耐用年限必須是大於 0 的整數。", "warning")
        return redirect(url_for("equipment_list"))

    try:
        affected = db.execute_sql(
            """
            UPDATE EQUIPMENT
            SET Name = %s,
                Location = %s,
                BelongingUnit = %s,
                FundingSource = %s,
                Status = %s,
                UsefulLife = %s,
                CustodianID = %s
            WHERE PropertyNo = %s
            """,
            (name, location, belonging_unit, funding_source, status, useful_life, custodian_id, property_no),
        )
        if affected:
            flash(f"已更新設備「{property_no}」資料。", "success")
        else:
            flash(f"找不到財產編號「{property_no}」。", "warning")
    except Exception as e:
        flash(f"更新設備失敗：{e}", "danger")

    return redirect(url_for("equipment_list"))

#巡檢與缺失改善
ALLOWED_INSPECTION_RESULTS = ("通過", "有缺失")


def get_equipment_options():
    return db.query_all(
        """
        SELECT PropertyNo, Name, Location, Status
        FROM EQUIPMENT
        ORDER BY PropertyNo
        """
    )


@app.route("/inspections", methods=["GET", "POST"])
@roles_required("EQUIPMENT_ADMIN")
def inspections_page():
    user = current_user()

    if request.method == "POST":
        inspection_id = request.form.get("inspection_id", "").strip()
        inspect_date = request.form.get("inspect_date", "").strip()
        result = request.form.get("result", "").strip()
        property_no = request.form.get("property_no", "").strip()
        def_desc = request.form.get("def_description", "").strip()

        if not all([inspection_id, inspect_date, result, property_no]):
            flash("請完整填寫巡檢編號、巡檢日期、結果與設備。", "warning")
            return redirect(url_for("inspections_page"))

        if result not in ALLOWED_INSPECTION_RESULTS:
            flash("巡檢結果不合法。", "danger")
            return redirect(url_for("inspections_page"))

        if result == "有缺失" and not def_desc:
            flash("巡檢結果為「有缺失」時，請填寫第一筆缺失說明。", "warning")
            return redirect(url_for("inspections_page"))

        try:
            with db.get_cursor(commit=True) as cursor:
                cursor.execute(
                    """
                    INSERT INTO INSPECTION (InspectionID, InspectDate, Result, PropertyNo, AdminID)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (inspection_id, inspect_date, result, property_no, user["UserID"]),
                )
                if result == "有缺失" and def_desc:
                    cursor.execute(
                        """
                        INSERT INTO DEFICIENCY_ITEM (InspectionID, ItemNo, Description, Closed)
                        VALUES (%s, 1, %s, 0)
                        """,
                        (inspection_id, def_desc),
                    )
            flash(f"已新增巡檢紀錄「{inspection_id}」。", "success")
        except Exception as e:
            flash(f"新增巡檢紀錄失敗：{e}", "danger")

        return redirect(url_for("inspections_page"))

    inspections = db.query_all(
        """
        SELECT i.InspectionID, i.InspectDate, i.Result, i.PropertyNo, i.AdminID,
               e.Name AS EquipmentName, u.Name AS AdminName
        FROM INSPECTION i
        JOIN EQUIPMENT e ON i.PropertyNo = e.PropertyNo
        LEFT JOIN USER u ON i.AdminID = u.UserID
        ORDER BY i.InspectDate DESC, i.InspectionID DESC
        """
    )

    deficiencies = db.query_all(
        """
        SELECT InspectionID, ItemNo, Description, ImproveDate, ImproveResult, Closed
        FROM DEFICIENCY_ITEM
        ORDER BY InspectionID DESC, ItemNo ASC
        """
    )

    def_by_insp = {}
    for item in deficiencies:
        def_by_insp.setdefault(item["InspectionID"], []).append(item)

    return render_template(
        "inspections.html",
        inspections=inspections,
        def_by_insp=def_by_insp,
        equipment_options=get_equipment_options(),
        results=ALLOWED_INSPECTION_RESULTS,
    )


@app.route("/inspections/<inspection_id>/deficiencies", methods=["POST"])
@roles_required("EQUIPMENT_ADMIN")
def add_deficiency_item(inspection_id):
    description = request.form.get("description", "").strip()
    if not description:
        flash("請填寫缺失說明。", "warning")
        return redirect(url_for("inspections_page"))

    try:
        with db.get_cursor(commit=True) as cursor:
            cursor.execute(
                "SELECT COALESCE(MAX(ItemNo), 0) + 1 AS next_no FROM DEFICIENCY_ITEM WHERE InspectionID = %s",
                (inspection_id,),
            )
            next_no = cursor.fetchone()["next_no"]
            cursor.execute(
                """
                INSERT INTO DEFICIENCY_ITEM (InspectionID, ItemNo, Description, Closed)
                VALUES (%s, %s, %s, 0)
                """,
                (inspection_id, next_no, description),
            )
        flash(f"已為巡檢「{inspection_id}」新增缺失項目 #{next_no}。", "success")
    except Exception as e:
        flash(f"新增缺失項目失敗：{e}", "danger")

    return redirect(url_for("inspections_page"))


@app.route("/inspections/<inspection_id>/deficiencies/<int:item_no>/update", methods=["POST"])
@roles_required("EQUIPMENT_ADMIN")
def update_deficiency_item(inspection_id, item_no):
    description = request.form.get("description", "").strip()
    improve_date = request.form.get("improve_date", "").strip() or None
    improve_result = request.form.get("improve_result", "").strip() or None
    closed = 1 if request.form.get("closed") == "1" else 0

    if not description:
        flash("缺失說明不可為空白。", "warning")
        return redirect(url_for("inspections_page"))

    if closed == 1 and not improve_date:
        flash("標記為已結案時，必須填寫改善日期。", "warning")
        return redirect(url_for("inspections_page"))

    try:
        affected = db.execute_sql(
            """
            UPDATE DEFICIENCY_ITEM
            SET Description = %s,
                ImproveDate = %s,
                ImproveResult = %s,
                Closed = %s
            WHERE InspectionID = %s AND ItemNo = %s
            """,
            (description, improve_date, improve_result, closed, inspection_id, item_no),
        )
        if affected:
            flash(f"已更新巡檢「{inspection_id}」缺失項目 #{item_no}。", "success")
        else:
            flash("找不到該筆缺失項目。", "warning")
    except Exception as e:
        flash(f"更新缺失項目失敗：{e}", "danger")

    return redirect(url_for("inspections_page"))

#報廢申請與審核
from datetime import date


@app.route("/disposals", methods=["GET", "POST"])
@roles_required("DISPOSAL_STAFF", "FACULTY_STAFF")
def disposals_page():
    user = current_user()
    is_faculty = "FACULTY_STAFF" in user["roles"]
    is_disposal_staff = "DISPOSAL_STAFF" in user["roles"]

    if request.method == "POST":
        if not is_faculty:
            flash("只有教職員可以提出報廢申請。", "danger")
            return redirect(url_for("disposals_page"))

        application_id = request.form.get("application_id", "").strip()
        apply_date = request.form.get("apply_date", "").strip() or date.today().isoformat()
        property_no = request.form.get("property_no", "").strip()

        if not all([application_id, apply_date, property_no]):
            flash("請填寫申請單號、申請日期與欲報廢的設備。", "warning")
            return redirect(url_for("disposals_page"))

        existing_pending = db.query_one(
            "SELECT ApplicationID FROM DISPOSAL_APP WHERE PropertyNo = %s AND Status = '待審'",
            (property_no,),
        )
        if existing_pending:
            flash(f"設備「{property_no}」目前已有待審中的報廢申請（{existing_pending['ApplicationID']}）。", "warning")
            return redirect(url_for("disposals_page"))

        try:
            with db.get_cursor(commit=True) as cursor:
                cursor.execute(
                    """
                    INSERT INTO DISPOSAL_APP (
                        ApplicationID, ApplyDate, ReviewDate, RejectReason,
                        Status, ApplicantID, ReviewerID, PropertyNo
                    ) VALUES (%s, %s, NULL, NULL, '待審', %s, NULL, %s)
                    """,
                    (application_id, apply_date, user["UserID"], property_no),
                )
                cursor.execute(
                    "UPDATE EQUIPMENT SET Status = '報廢申請中' WHERE PropertyNo = %s AND Status <> '已報廢'",
                    (property_no,),
                )
            flash(f"已送出報廢申請「{application_id}」。", "success")
        except Exception as e:
            flash(f"送出報廢申請失敗：{e}", "danger")

        return redirect(url_for("disposals_page"))

    rows = db.query_all(
        """
        SELECT d.ApplicationID, d.ApplyDate, d.ReviewDate, d.RejectReason,
               d.Status, d.ApplicantID, d.ReviewerID, d.PropertyNo,
               e.Name AS EquipmentName, e.Location AS EquipmentLocation,
               u_app.Name AS ApplicantName, u_rev.Name AS ReviewerName
        FROM DISPOSAL_APP d
        JOIN EQUIPMENT e ON d.PropertyNo = e.PropertyNo
        LEFT JOIN USER u_app ON d.ApplicantID = u_app.UserID
        LEFT JOIN USER u_rev ON d.ReviewerID = u_rev.UserID
        ORDER BY d.ApplyDate DESC, d.ApplicationID DESC
        """
    )

    available_equipment = db.query_all(
        """
        SELECT e.PropertyNo, e.Name, e.Location, e.Status
        FROM EQUIPMENT e
        WHERE e.Status <> '已報廢'
          AND NOT EXISTS (
              SELECT 1 FROM DISPOSAL_APP d
              WHERE d.PropertyNo = e.PropertyNo AND d.Status = '待審'
          )
        ORDER BY e.PropertyNo
        """
    )

    return render_template(
        "disposals.html",
        items=rows,
        is_faculty=is_faculty,
        is_disposal_staff=is_disposal_staff,
        available_equipment=available_equipment,
        today=date.today().isoformat(),
    )


@app.route("/disposals/<application_id>/review", methods=["POST"])
@roles_required("DISPOSAL_STAFF")
def review_disposal(application_id):
    user = current_user()
    decision = request.form.get("decision", "").strip()
    reject_reason = request.form.get("reject_reason", "").strip() or None
    review_date = date.today().isoformat()

    if decision not in ("同意", "駁回"):
        flash("審核結果不合法。", "danger")
        return redirect(url_for("disposals_page"))

    if decision == "駁回" and not reject_reason:
        flash("駁回報廢申請時，必須填寫駁回原因。", "warning")
        return redirect(url_for("disposals_page"))

    app_row = db.query_one(
        "SELECT ApplicationID, PropertyNo, Status FROM DISPOSAL_APP WHERE ApplicationID = %s",
        (application_id,),
    )
    if not app_row:
        flash("找不到該筆報廢申請。", "warning")
        return redirect(url_for("disposals_page"))

    if app_row["Status"] != "待審":
        flash("此報廢申請已完成審核，無法重複操作。", "warning")
        return redirect(url_for("disposals_page"))

    try:
        with db.get_cursor(commit=True) as cursor:
            cursor.execute(
                """
                UPDATE DISPOSAL_APP
                SET Status = %s,
                    ReviewerID = %s,
                    ReviewDate = %s,
                    RejectReason = %s
                WHERE ApplicationID = %s
                """,
                (decision, user["UserID"], review_date, reject_reason if decision == "駁回" else None, application_id),
            )
            if decision == "同意":
                cursor.execute(
                    "UPDATE EQUIPMENT SET Status = '已報廢' WHERE PropertyNo = %s",
                    (app_row["PropertyNo"],),
                )
            elif decision == "駁回":
                cursor.execute(
                    "UPDATE EQUIPMENT SET Status = '使用中' WHERE PropertyNo = %s AND Status = '報廢申請中'",
                    (app_row["PropertyNo"],),
                )
        flash(f"已完成報廢申請「{application_id}」審核（{decision}）。", "success")
    except Exception as e:
        flash(f"審核失敗：{e}", "danger")

    return redirect(url_for("disposals_page"))


if __name__ == "__main__":
    app.run(debug=True)