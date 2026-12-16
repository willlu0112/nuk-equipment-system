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


@app.route("/equipment")
@roles_required("EQUIPMENT_ADMIN", "FACULTY_STAFF")
def equipment_list():
    rows = db.query_all(
        """
        SELECT e.PropertyNo, e.Name, e.Location, e.BelongingUnit, e.Status, u.Name AS CustodianName
        FROM EQUIPMENT e
        LEFT JOIN USER u ON e.CustodianID = u.UserID
        ORDER BY e.PropertyNo
        """
    )
    return render_template("placeholder_module.html", title="設備查詢與管理", items=rows)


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