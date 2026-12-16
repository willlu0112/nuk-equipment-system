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


@app.route("/dashboard")
@login_required
def dashboard():
    announcements = db.query_all(
        """
        SELECT AnnouncementID, PostDate, Type, Title, Content
        FROM ANNOUNCEMENT
        ORDER BY PostDate DESC, AnnouncementID DESC
        """
    )
    return render_template("dashboard.html", announcements=announcements)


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


@app.route("/inspections")
@roles_required("EQUIPMENT_ADMIN")
def inspections_page():
    rows = db.query_all(
        """
        SELECT i.InspectionID, i.InspectDate, i.Result, i.PropertyNo, e.Name AS EquipmentName
        FROM INSPECTION i
        JOIN EQUIPMENT e ON i.PropertyNo = e.PropertyNo
        ORDER BY i.InspectDate DESC
        """
    )
    return render_template("placeholder_module.html", title="設備巡檢與缺失改善", items=rows)


@app.route("/disposals")
@roles_required("DISPOSAL_STAFF", "FACULTY_STAFF")
def disposals_page():
    rows = db.query_all(
        """
        SELECT d.ApplicationID, d.ApplyDate, d.Status, d.PropertyNo, e.Name AS EquipmentName, u.Name AS ApplicantName
        FROM DISPOSAL_APP d
        JOIN EQUIPMENT e ON d.PropertyNo = e.PropertyNo
        LEFT JOIN USER u ON d.ApplicantID = u.UserID
        ORDER BY d.ApplyDate DESC
        """
    )
    return render_template("placeholder_module.html", title="報廢申請與審核", items=rows)


if __name__ == "__main__":
    app.run(debug=True)