import os
import tempfile

from flask import Flask, render_template, request, redirect, session, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from reportlab.platypus import SimpleDocTemplate, Table
from reportlab.lib.pagesizes import letter
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
    Image
)

from reportlab.lib import colors
from reportlab.lib import styles
from reportlab.lib import pagesizes

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


app = Flask(__name__)

# Production configuration:
# - SECRET_KEY is supplied by Render as an environment variable.
# - DATABASE_URL is supplied by Render for PostgreSQL.
# - SQLite remains the local fallback so the app can still be tested on your PC.
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY",
    "dev-only-secret-key-change-before-production"
)

database_url = os.environ.get(
    "DATABASE_URL",
    "sqlite:///expense.db"
)

# Some hosting providers may supply the older postgres:// prefix.
# SQLAlchemy expects the postgresql:// form.
if database_url.startswith("postgres://"):
    database_url = database_url.replace(
        "postgres://",
        "postgresql://",
        1
    )

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Helps recover stale database connections in production.
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True
}

db = SQLAlchemy(app)


@app.context_processor
def inject_user():
    return dict(User=User)


# -------- USER MODEL --------

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(db.String(100))

    email = db.Column(
        db.String(100),
        unique=True
    )

    password = db.Column(db.String(100))

    family_id = db.Column(db.Integer)

    # owner / parent / member
    role = db.Column(
        db.String(20),
        default="owner"
    )


class PersonalExpense(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(db.Integer)

    category = db.Column(
        db.String(50)
    )

    amount = db.Column(
        db.Float
    )

    date = db.Column(
        db.String(20)
    )

    payment_mode = db.Column(
        db.String(20)
    )

    notes = db.Column(
        db.String(200)
    )

    # Future OCR Receipt Scanner
    receipt_image = db.Column(
        db.String(300)
    )


class Budget(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer
    )

    month = db.Column(
        db.String(20)
    )

    amount = db.Column(
        db.Float
    )

    type = db.Column(
        db.String(20)
    )


class FamilyGroup(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    name = db.Column(
        db.String(100)
    )

    owner_id = db.Column(
        db.Integer
    )


class FamilyExpense(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer
    )

    member = db.Column(
        db.String(100)
    )

    category = db.Column(
        db.String(50)
    )

    amount = db.Column(
        db.Float
    )

    is_shared = db.Column(
        db.Boolean,
        default=False
    )

    paid_by = db.Column(
        db.String(50)
    )

    split_members = db.Column(
        db.String(200)
    )

    date = db.Column(
        db.String(20)
    )

    payment_mode = db.Column(
        db.String(20)
    )

    notes = db.Column(
        db.String(200)
    )

    added_by = db.Column(
        db.String(100)
    )

    # Future OCR Receipt Scanner
    receipt_image = db.Column(
        db.String(300)
    )


class FamilyMember(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    family_id = db.Column(
        db.Integer
    )

    name = db.Column(
        db.String(100)
    )

    relation = db.Column(
        db.String(50)
    )

    # Separate Login Support
    email = db.Column(
        db.String(100),
        unique=True
    )

    password = db.Column(
        db.String(100)
    )

    active = db.Column(
        db.Boolean,
        default=True
    )


class MemberBudget(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    member_name = db.Column(
        db.String(100)
    )

    family_id = db.Column(
        db.Integer
    )

    month = db.Column(
        db.String(20)
    )

    amount = db.Column(
        db.Float
    )


class CategoryBudget(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer
    )

    category = db.Column(
        db.String(50)
    )

    amount = db.Column(
        db.Float
    )

    mode = db.Column(
        db.String(20)
    )


with app.app_context():
    db.create_all()


# -------- ROUTES --------

@app.route("/")
def home():
    return render_template(
        "login.html"
    )


@app.route("/register_page")
def register_page():
    return render_template(
        "register.html"
    )


@app.route(
    "/register",
    methods=["POST"]
)
def register():

    role = request.form.get(
        "role",
        "owner"
    )

    family_id = request.form.get(
        "family_id"
    )

    if family_id == "":
        family_id = None

    user = User(
        name=request.form["name"],
        email=request.form["email"],
        password=request.form["password"],
        role=role,
        family_id=family_id
    )

    db.session.add(user)
    db.session.commit()

    return redirect("/")


@app.route(
    "/login",
    methods=["POST"]
)
def login():

    email = request.form["email"]
    password = request.form["password"]

    user = User.query.filter_by(
        email=email,
        password=password
    ).first()

    if user:
        session["user_id"] = user.id
        return redirect("/mode")

    member = FamilyMember.query.filter_by(
        email=email,
        password=password
    ).first()

    if member:
        if not member.active:
            return "Member account is inactive"

        # Store member session separately.
        session["member_id"] = member.id
        session["family_id"] = member.family_id
        session["user_id"] = None

        return redirect("/family_dashboard")

    return "Invalid Login"


@app.route("/mode")
def mode():

    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(
        session["user_id"]
    )

    if user.role == "member":
        return redirect(
            "/family_dashboard"
        )

    return render_template(
        "mode.html"
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


from datetime import datetime


@app.route("/personal_dashboard")
def personal_dashboard():

    if "user_id" not in session:
        return redirect("/")

    query = PersonalExpense.query.filter_by(
        user_id=session["user_id"]
    )

    category = request.args.get(
        "category"
    )

    from_date = request.args.get(
        "from_date"
    )

    to_date = request.args.get(
        "to_date"
    )

    if category:
        query = query.filter_by(
            category=category
        )

    if from_date:
        query = query.filter(
            PersonalExpense.date >= from_date
        )

    if to_date:
        query = query.filter(
            PersonalExpense.date <= to_date
        )

    # ALL EXPENSES
    all_expenses = query.all()

    # ONLY LAST 5
    expenses = all_expenses[-5:]

    total = sum(
        e.amount
        for e in expenses
    )

    # CATEGORY DATA
    category_data = {}

    for e in expenses:

        category_data[e.category] = (
            category_data.get(
                e.category,
                0
            )
            + e.amount
        )

    # MONTHLY TREND
    monthly_data = {}

    for e in expenses:

        key = e.date[:7]

        monthly_data[key] = (
            monthly_data.get(
                key,
                0
            )
            + e.amount
        )

    # PAYMENT MODE
    payment_data = {}

    for e in expenses:

        payment_data[e.payment_mode] = (
            payment_data.get(
                e.payment_mode,
                0
            )
            + e.amount
        )

    # BUDGET
    month = datetime.now().strftime(
        "%Y-%m"
    )

    budget_obj = Budget.query.filter_by(
        user_id=session["user_id"],
        month=month,
        type="personal"
    ).first()

    budget_amount = (
        budget_obj.amount
        if budget_obj
        else 0
    )

    remaining = (
        budget_amount - total
        if budget_amount
        else 0
    )

    percent = (
        (total / budget_amount * 100)
        if budget_amount
        else 0
    )

    # MONTHLY COMPARISON
    today = datetime.now()

    current_month = today.strftime(
        "%Y-%m"
    )

    if today.month == 1:

        last_month = (
            f"{today.year - 1}-12"
        )

    else:

        last_month = (
            f"{today.year}-"
            f"{str(today.month - 1).zfill(2)}"
        )

    this_month_total = 0
    last_month_total = 0

    all_user_expenses = (
        PersonalExpense.query.filter_by(
            user_id=session["user_id"]
        ).all()
    )

    for e in all_user_expenses:

        if e.date.startswith(
            current_month
        ):

            this_month_total += (
                e.amount
            )

        elif e.date.startswith(
            last_month
        ):

            last_month_total += (
                e.amount
            )

    comparison_text = (
        "No comparison"
    )

    if last_month_total > 0:

        change_percent = round(
            abs(
                (
                    this_month_total
                    - last_month_total
                )
                / last_month_total
            )
            * 100,
            2
        )

        if (
            this_month_total
            > last_month_total
        ):

            comparison_text = (
                f"📈 Spending increased "
                f"by {change_percent}%"
            )

        elif (
            this_month_total
            < last_month_total
        ):

            comparison_text = (
                f"📉 Spending reduced "
                f"by {change_percent}%"
            )

        else:

            comparison_text = (
                "✅ Same spending "
                "as last month"
            )

    # CATEGORY ALERTS
    alerts = []

    budgets = (
        CategoryBudget.query.filter_by(
            user_id=session["user_id"],
            mode="personal"
        ).all()
    )

    for b in budgets:

        spent = category_data.get(
            b.category,
            0
        )

        if spent >= b.amount:

            alerts.append(
                f"🚨 {b.category} "
                "limit exceeded"
            )

        elif spent >= (
            b.amount * 0.8
        ):

            alerts.append(
                f"⚠ {b.category} "
                "nearing limit"
            )

    # SMART INSIGHT
    if percent >= 100:

        insight = (
            "🚨 Budget exceeded!"
        )

    elif percent >= 80:

        insight = (
            "⚠ Near budget limit"
        )

    else:

        insight = (
            "✅ Good spending"
        )

    return render_template(
        "personal_dashboard.html",
        total=total,
        expenses=expenses,
        total_expenses=len(
            all_expenses
        ),
        labels=list(
            category_data.keys()
        ),
        values=list(
            category_data.values()
        ),
        monthly_labels=list(
            monthly_data.keys()
        ),
        monthly_values=list(
            monthly_data.values()
        ),
        p_labels=list(
            payment_data.keys()
        ),
        p_values=list(
            payment_data.values()
        ),
        budget=budget_amount,
        remaining=remaining,
        percent=round(
            percent,
            2
        ),
        insight=insight,
        alerts=alerts,
        this_month_total=this_month_total,
        last_month_total=last_month_total,
        comparison_text=comparison_text
    )


@app.route("/add_expense_page")
def add_expense_page():
    return render_template(
        "add_expense.html"
    )


@app.route(
    "/add_expense",
    methods=["POST"]
)
def add_expense():

    expense = PersonalExpense(
        user_id=session["user_id"],
        category=request.form["category"],
        amount=float(
            request.form["amount"]
        ),
        date=request.form["date"],
        payment_mode=request.form[
            "payment_mode"
        ],
        notes=request.form["notes"]
    )

    db.session.add(expense)
    db.session.commit()

    flash(
        "✅ Expense added successfully!"
    )

    return redirect(
        "/personal_dashboard"
    )


@app.route("/budget")
def budget_page():
    return render_template(
        "budget.html"
    )


@app.route(
    "/set_budget",
    methods=["POST"]
)
def set_budget():

    month = datetime.now().strftime(
        "%Y-%m"
    )

    existing = Budget.query.filter_by(
        user_id=session["user_id"],
        month=month,
        type="personal"
    ).first()

    if existing:

        existing.amount = float(
            request.form["amount"]
        )

    else:

        new_budget = Budget(
            user_id=session["user_id"],
            month=month,
            amount=float(
                request.form["amount"]
            ),
            type="personal"
        )

        db.session.add(
            new_budget
        )

    db.session.commit()

    return redirect(
        "/personal_dashboard"
    )

@app.route("/add_family_expense_page")
def add_family_expense_page():

    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    if not user or not user.family_id:
        return redirect("/family_dashboard")

    members = User.query.filter_by(
        family_id=user.family_id
    ).all()

    family_members = FamilyMember.query.filter_by(
        family_id=user.family_id
    ).all()

    return render_template(
        "add_family_expense.html",
        members=members,
        family_members=family_members
    )

@app.route("/family_dashboard")
def family_dashboard():

    # Normal registered user
    if session.get("user_id"):
        user = User.query.get(
            session["user_id"]
        )

    # Family member account
    elif session.get("member_id"):
        member_account = FamilyMember.query.get(
            session["member_id"]
        )

        if not member_account or not member_account.active:
            session.clear()
            return redirect("/")

        # Create a lightweight user-like object from the member account.
        user = User(
            id=0,
            name=member_account.name,
            email=member_account.email,
            family_id=member_account.family_id,
            role="member"
        )

    else:
        return redirect("/")

    if not user.family_id:
        return render_template(
            "family.html",
            family=None
        )

    members = User.query.filter_by(
        family_id=user.family_id
    ).all()

    ids = [
        m.id
        for m in members
    ]

    query = FamilyExpense.query.filter(
        FamilyExpense.user_id.in_(ids)
    )

    member = request.args.get(
        "member"
    )

    category = request.args.get(
        "category"
    )

    from_date = request.args.get(
        "from_date"
    )

    to_date = request.args.get(
        "to_date"
    )

    if member:

        query = query.filter_by(
            member=member
        )

    if category:

        query = query.filter_by(
            category=category
        )

    if from_date:

        query = query.filter(
            FamilyExpense.date >= from_date
        )

    if to_date:

        query = query.filter(
            FamilyExpense.date <= to_date
        )

    # ALL EXPENSES
    all_expenses = query.all()

    # ONLY LAST 5
    expenses = all_expenses[-5:]

    total = sum(
        e.amount
        for e in expenses
    )

    # CATEGORY DATA
    category_data = {}

    for e in expenses:

        category_data[e.category] = (
            category_data.get(
                e.category,
                0
            )
            + e.amount
        )

    # MEMBER DATA
    member_data = {}

    for e in expenses:

        member_data[e.member] = (
            member_data.get(
                e.member,
                0
            )
            + e.amount
        )

    # MONTHLY DATA
    monthly_data = {}

    for e in expenses:

        key = e.date[:7]

        monthly_data[key] = (
            monthly_data.get(
                key,
                0
            )
            + e.amount
        )

    # BUDGET
    month = datetime.now().strftime(
        "%Y-%m"
    )

    # MONTHLY COMPARISON

    today = datetime.now()

    current_month = today.strftime(
        "%Y-%m"
    )

    if today.month == 1:

        last_month = (
            f"{today.year - 1}-12"
        )

    else:

        last_month = (
            f"{today.year}-"
            f"{str(today.month - 1).zfill(2)}"
        )

    this_month_total = 0
    last_month_total = 0

    family_expenses = FamilyExpense.query.filter(
        FamilyExpense.user_id.in_(ids)
    ).all()

    for e in family_expenses:

        if e.date.startswith(
            current_month
        ):

            this_month_total += (
                e.amount
            )

        elif e.date.startswith(
            last_month
        ):

            last_month_total += (
                e.amount
            )

    comparison_text = (
        "No comparison"
    )

    if last_month_total > 0:

        change_percent = round(
            abs(
                (
                    this_month_total
                    - last_month_total
                )
                / last_month_total
            )
            * 100,
            2
        )

        if (
            this_month_total
            > last_month_total
        ):

            comparison_text = (
                f"📈 Spending increased "
                f"by {change_percent}%"
            )

        elif (
            this_month_total
            < last_month_total
        ):

            comparison_text = (
                f"📉 Spending reduced "
                f"by {change_percent}%"
            )

        else:

            comparison_text = (
                "✅ Same spending "
                "as last month"
            )

    budget_obj = Budget.query.filter_by(
        user_id=user.family_id,
        month=month,
        type="family"
    ).first()

    budget_amount = (
        budget_obj.amount
        if budget_obj
        else 0
    )

    remaining = (
        budget_amount - total
        if budget_amount
        else 0
    )

    percent = (
        (total / budget_amount * 100)
        if budget_amount
        else 0
    )

    # CATEGORY ALERTS
    alerts = []

    budgets = CategoryBudget.query.filter_by(
        user_id=session["user_id"],
        mode="family"
    ).all()

    for b in budgets:

        spent = category_data.get(
            b.category,
            0
        )

        if spent >= b.amount:

            alerts.append(
                f"🚨 {b.category} "
                "limit exceeded"
            )

        elif spent >= (
            b.amount * 0.8
        ):

            alerts.append(
                f"⚠ {b.category} "
                "nearing limit"
            )

    # INSIGHT
    if percent >= 100:

        insight = (
            "🚨 Budget exceeded!"
        )

    elif percent >= 80:

        insight = (
            "⚠ Near budget limit"
        )

    else:

        insight = (
            "✅ Good spending"
        )

    # MEMBER BUDGET DATA
    member_budget_data = {}

    for e in expenses:

        member_budget_data[e.member] = (
            member_budget_data.get(
                e.member,
                0
            )
            + e.amount
        )

    # MEMBER BUDGET MAP
    budgets2 = MemberBudget.query.filter_by(
        family_id=user.family_id,
        month=month
    ).all()

    budget_map = {
        b.member_name: b.amount
        for b in budgets2
    }

    # SPLIT BALANCES
    balances = {}

    for e in expenses:

        if e.is_shared and e.paid_by:

            members_list = (
                e.split_members.split(",")
            )

            for m in members_list:

                if m != e.paid_by:

                    key = (
                        f"{m} owes {e.paid_by}"
                    )

                    balances[key] = (
                        balances.get(
                            key,
                            0
                        )
                        + e.amount
                    )

    return render_template(
        "family_dashboard.html",
        total=total,
        expenses=expenses,
        total_expenses=len(
            all_expenses
        ),
        labels=list(
            category_data.keys()
        ),
        values=list(
            category_data.values()
        ),
        m_labels=list(
            member_data.keys()
        ),
        m_values=list(
            member_data.values()
        ),
        monthly_labels=list(
            monthly_data.keys()
        ),
        monthly_values=list(
            monthly_data.values()
        ),
        budget=budget_amount,
        remaining=remaining,
        percent=round(
            percent,
            2
        ),
        insight=insight,
        member_budget_data=member_budget_data,
        budget_map=budget_map,
        balances=balances,
        alerts=alerts,
        this_month_total=this_month_total,
        last_month_total=last_month_total,
        comparison_text=comparison_text
    )

# -------------------------------------------------
# APPLICATION START
# -------------------------------------------------
# For local testing only. Render should use:
# gunicorn app:app
if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False,
        use_reloader=False
    )


# ============================================================
# MISSING / SUPPORTING ROUTES
# ============================================================

@app.route("/create_family", methods=["POST"])
def create_family():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])
    if not user:
        session.clear()
        return redirect("/")

    name = request.form.get("name", "").strip()
    if not name:
        flash("Family name is required.")
        return redirect("/family_dashboard")

    family = FamilyGroup(
        name=name,
        owner_id=user.id
    )
    db.session.add(family)
    db.session.flush()

    user.family_id = family.id
    user.role = "owner"

    db.session.commit()

    flash("✅ Family created successfully!")
    return redirect("/family_dashboard")


@app.route("/join_family", methods=["POST"])
def join_family():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])
    family_id = request.form.get("family_id", "").strip()

    try:
        family_id = int(family_id)
    except (TypeError, ValueError):
        flash("❌ Invalid Family ID.")
        return redirect("/family_dashboard")

    family = FamilyGroup.query.get(family_id)

    if not family:
        flash("❌ Family not found.")
        return redirect("/family_dashboard")

    user.family_id = family.id
    db.session.commit()

    flash("✅ Joined family successfully!")
    return redirect("/family_dashboard")


@app.route("/create_family_page")
def create_family_page():
    if "user_id" not in session:
        return redirect("/")
    return render_template("create_family.html")


@app.route("/join_family_page")
def join_family_page():
    if "user_id" not in session:
        return redirect("/")
    return render_template("join_family.html")


@app.route("/category_budget")
def category_budget():
    if "user_id" not in session:
        return redirect("/")

    mode = request.args.get("mode", "personal")

    # Family members can use family category limits,
    # but cannot enter personal mode.
    user = User.query.get(session["user_id"])

    if user and user.role == "member":
        mode = "family"

    return render_template(
        "category_budget.html",
        mode=mode
    )


@app.route("/set_category_budget", methods=["POST"])
def set_category_budget():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    mode = request.form.get("mode", "personal")

    if user and user.role == "member":
        mode = "family"

    category = request.form.get("category", "").strip()

    try:
        amount = float(request.form.get("amount", 0))
    except (TypeError, ValueError):
        flash("❌ Invalid budget amount.")
        return redirect("/category_budget?mode=" + mode)

    if not category or amount <= 0:
        flash("❌ Enter a valid category and amount.")
        return redirect("/category_budget?mode=" + mode)

    existing = CategoryBudget.query.filter_by(
        user_id=user.id,
        category=category,
        mode=mode
    ).first()

    if existing:
        existing.amount = amount
    else:
        db.session.add(
            CategoryBudget(
                user_id=user.id,
                category=category,
                amount=amount,
                mode=mode
            )
        )

    db.session.commit()

    flash("✅ Category limit saved successfully!")

    if mode == "family":
        return redirect("/family_dashboard")

    return redirect("/personal_dashboard")


@app.route("/calendar_view")
def calendar_view():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    mode = request.args.get("mode", "personal")

    if user and user.role == "member":
        mode = "family"

    if mode == "family":
        if not user.family_id:
            return redirect("/family_dashboard")

        members = User.query.filter_by(
            family_id=user.family_id
        ).all()

        ids = [m.id for m in members]

        expenses = FamilyExpense.query.filter(
            FamilyExpense.user_id.in_(ids)
        ).order_by(
            FamilyExpense.date.desc()
        ).all()

    else:
        expenses = PersonalExpense.query.filter_by(
            user_id=user.id
        ).order_by(
            PersonalExpense.date.desc()
        ).all()

    return render_template(
        "calendar_view.html",
        expenses=expenses,
        mode=mode
    )


@app.route("/profile")
def profile():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    return render_template(
        "profile.html",
        user=user
    )


@app.route("/update_profile", methods=["POST"])
def update_profile():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()

    if name:
        user.name = name

    if email:
        # Do not allow another user to take the same email.
        existing = User.query.filter(
            User.email == email,
            User.id != user.id
        ).first()

        if existing:
            flash("❌ Email is already in use.")
            return redirect("/profile")

        user.email = email

    db.session.commit()

    flash("✅ Profile updated successfully!")
    return redirect("/profile")


@app.route("/change_password", methods=["POST"])
def change_password():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    old_password = request.form.get(
        "old_password",
        ""
    )

    new_password = request.form.get(
        "new_password",
        ""
    )

    if user.password != old_password:
        flash("❌ Current password is incorrect.")
        return redirect("/profile")

    if len(new_password) < 4:
        flash("❌ New password must contain at least 4 characters.")
        return redirect("/profile")

    user.password = new_password
    db.session.commit()

    flash("✅ Password changed successfully!")
    return redirect("/profile")


@app.route("/family_accounts")
def family_accounts():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    if not user.family_id:
        return redirect("/family_dashboard")

    members = User.query.filter_by(
        family_id=user.family_id
    ).all()

    family = FamilyGroup.query.get(
        user.family_id
    )

    return render_template(
        "family_accounts.html",
        members=members,
        family=family
    )


@app.route("/family")
def family():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    family = None

    if user.family_id:
        family = FamilyGroup.query.get(
            user.family_id
        )

    return render_template(
        "family.html",
        family=family
    )


@app.route("/family_members")
def family_members():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    if not user.family_id:
        return redirect("/family_dashboard")

    members = FamilyMember.query.filter_by(
        family_id=user.family_id
    ).all()

    return render_template(
        "members.html",
        members=members
    )


@app.route("/add_member", methods=["POST"])
def add_member():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    if not user.family_id:
        flash("❌ Create or join a family first.")
        return redirect("/family_dashboard")

    email = request.form.get("email", "").strip()

    if email:
        existing = FamilyMember.query.filter_by(
            email=email
        ).first()

        if existing:
            flash("❌ A member with this email already exists.")
            return redirect("/family_members")

    member = FamilyMember(
        family_id=user.family_id,
        name=request.form.get("name", "").strip(),
        relation=request.form.get("relation", "").strip(),
        email=email or None,
        password=request.form.get("password", ""),
        active=True
    )

    db.session.add(member)
    db.session.commit()

    flash("✅ Family member added successfully!")
    return redirect("/family_members")


@app.route("/delete_member/<int:id>")
def delete_member(id):
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    member = FamilyMember.query.get_or_404(id)

    if member.family_id != user.family_id:
        return "Unauthorized", 403

    db.session.delete(member)
    db.session.commit()

    flash("✅ Family member removed.")
    return redirect("/family_members")


@app.route("/add_family_expense", methods=["POST"])
def add_family_expense():

    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    if not user or not user.family_id:
        return redirect("/family_dashboard")

    expense = FamilyExpense(
        user_id=user.id,
        member=request.form.get("member", user.name),
        category=request.form["category"],
        amount=float(request.form["amount"]),
        is_shared=request.form.get("is_shared") == "on",
        paid_by=request.form.get("paid_by", ""),
        split_members=request.form.get("split_members", ""),
        date=request.form["date"],
        payment_mode=request.form["payment_mode"],
        notes=request.form.get("notes", ""),
        added_by=user.name
    )

    db.session.add(expense)
    db.session.commit()

    flash("✅ Family expense added successfully!")

    return redirect("/family_dashboard")
@app.route("/family_budget")
def family_budget_page():
    if "user_id" not in session:
        return redirect("/")

    return render_template(
        "family_budget.html"
    )


@app.route("/set_family_budget", methods=["POST"])
def set_family_budget():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    if not user.family_id:
        return redirect("/family_dashboard")

    month = datetime.now().strftime("%Y-%m")

    try:
        amount = float(request.form["amount"])
    except (TypeError, ValueError):
        flash("❌ Invalid budget amount.")
        return redirect("/family_dashboard")

    existing = Budget.query.filter_by(
        user_id=user.family_id,
        month=month,
        type="family"
    ).first()

    if existing:
        existing.amount = amount
    else:
        db.session.add(
            Budget(
                user_id=user.family_id,
                month=month,
                amount=amount,
                type="family"
            )
        )

    db.session.commit()

    flash("✅ Family budget saved successfully!")
    return redirect("/family_dashboard")


@app.route("/member_budget")
def member_budget_page():

    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    if not user or not user.family_id:
        flash("❌ Please create or join a family first.")
        return redirect("/family_dashboard")

    # Get all family members
    members = FamilyMember.query.filter_by(
        family_id=user.family_id,
        active=True
    ).all()

    # Get current month's budgets
    month = datetime.now().strftime("%Y-%m")

    budgets = MemberBudget.query.filter_by(
        family_id=user.family_id,
        month=month
    ).all()

    budget_map = {
        b.member_name: b.amount
        for b in budgets
    }

    return render_template(
        "member_budget.html",
        members=members,
        budget_map=budget_map,
        month=month
    )

@app.route("/set_member_budget", methods=["POST"])
def set_member_budget():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    if not user.family_id:
        return redirect("/family_dashboard")

    member = request.form.get(
        "member",
        ""
    ).strip()

    try:
        amount = float(
            request.form["amount"]
        )
    except (TypeError, ValueError):
        flash("❌ Invalid budget amount.")
        return redirect("/member_budget")

    month = datetime.now().strftime("%Y-%m")

    existing = MemberBudget.query.filter_by(
        member_name=member,
        family_id=user.family_id,
        month=month
    ).first()

    if existing:
        existing.amount = amount
    else:
        db.session.add(
            MemberBudget(
                member_name=member,
                family_id=user.family_id,
                month=month,
                amount=amount
            )
        )

    db.session.commit()

    flash("✅ Member budget saved successfully!")
    return redirect("/family_dashboard")


@app.route("/view_expense")
def view_expense():
    if "user_id" not in session:
        return redirect("/")

    expenses = PersonalExpense.query.filter_by(
        user_id=session["user_id"]
    ).order_by(
        PersonalExpense.date.desc()
    ).all()

    return render_template(
        "view_expense.html",
        expenses=expenses
    )


@app.route("/view_family_expense")
def view_family_expense():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(session["user_id"])

    if not user.family_id:
        return redirect("/family_dashboard")

    members = User.query.filter_by(
        family_id=user.family_id
    ).all()

    ids = [m.id for m in members]

    expenses = FamilyExpense.query.filter(
        FamilyExpense.user_id.in_(ids)
    ).order_by(
        FamilyExpense.date.desc()
    ).all()

    return render_template(
        "view_family_expense.html",
        expenses=expenses
    )


@app.route("/edit_expense/<int:id>")
def edit_expense(id):
    if "user_id" not in session:
        return redirect("/")

    expense = PersonalExpense.query.get_or_404(id)

    if expense.user_id != session["user_id"]:
        return "Unauthorized", 403

    return render_template(
        "edit_expense.html",
        expense=expense
    )


@app.route("/update_expense/<int:id>", methods=["POST"])
def update_expense(id):
    if "user_id" not in session:
        return redirect("/")

    expense = PersonalExpense.query.get_or_404(id)

    if expense.user_id != session["user_id"]:
        return "Unauthorized", 403

    expense.category = request.form["category"]
    expense.amount = float(request.form["amount"])
    expense.date = request.form["date"]
    expense.payment_mode = request.form["payment_mode"]
    expense.notes = request.form["notes"]

    db.session.commit()

    flash("✅ Expense updated successfully!")
    return redirect("/personal_dashboard")


@app.route("/delete_expense/<int:id>")
def delete_expense(id):
    if "user_id" not in session:
        return redirect("/")

    expense = PersonalExpense.query.get_or_404(id)

    if expense.user_id != session["user_id"]:
        return "Unauthorized", 403

    db.session.delete(expense)
    db.session.commit()

    flash("🗑 Expense deleted successfully!")
    return redirect("/personal_dashboard")


@app.route("/edit_family_expense/<int:id>")
def edit_family_expense(id):
    if "user_id" not in session:
        return redirect("/")

    expense = FamilyExpense.query.get_or_404(id)

    return render_template(
        "edit_family_expense.html",
        expense=expense
    )


@app.route("/update_family_expense/<int:id>", methods=["POST"])
def update_family_expense(id):
    if "user_id" not in session:
        return redirect("/")

    expense = FamilyExpense.query.get_or_404(id)

    expense.member = request.form["member"]
    expense.category = request.form["category"]
    expense.amount = float(request.form["amount"])
    expense.date = request.form["date"]
    expense.payment_mode = request.form["payment_mode"]
    expense.notes = request.form["notes"]

    db.session.commit()

    flash("✅ Family expense updated successfully!")
    return redirect("/family_dashboard")


@app.route("/delete_family_expense/<int:id>")
def delete_family_expense(id):
    if "user_id" not in session:
        return redirect("/")

    expense = FamilyExpense.query.get_or_404(id)

    db.session.delete(expense)
    db.session.commit()

    flash("🗑 Family expense deleted successfully!")
    return redirect("/family_dashboard")

@app.route("/reports")
def reports():
    if "user_id" not in session:
        return redirect("/")

    return render_template(
        "reports.html"
    )


@app.route("/categories")
def categories():
    if "user_id" not in session:
        return redirect("/")

    return render_template(
        "categories.html"
    )


@app.route("/recurring_expense")
def recurring_expense():
    if "user_id" not in session:
        return redirect("/")

    return render_template(
        "recurring_expense.html"
    )


@app.route("/report")
def report():
    if "user_id" not in session:
        return redirect("/")

    expenses = PersonalExpense.query.filter_by(
        user_id=session["user_id"]
    ).all()

    filename = os.path.join(
        tempfile.gettempdir(),
        "personal_report.pdf"
    )

    doc = SimpleDocTemplate(
        filename,
        pagesize=letter
    )

    story = []

    stylesheet = styles.getSampleStyleSheet()

    story.append(
        Paragraph(
            "FinTrack Personal Expense Report",
            stylesheet["Title"]
        )
    )

    total = sum(
        e.amount for e in expenses
    )

    story.append(
        Paragraph(
            f"Total Expense: ₹{total:.2f}",
            stylesheet["BodyText"]
        )
    )

    story.append(
        Spacer(1, 15)
    )

    data = [[
        "Category",
        "Amount",
        "Date",
        "Payment Mode",
        "Notes"
    ]]

    category_data = {}

    for e in expenses:
        data.append([
            e.category,
            f"₹{e.amount:.2f}",
            e.date,
            e.payment_mode,
            e.notes or ""
        ])

        category_data[e.category] = (
            category_data.get(
                e.category,
                0
            ) + e.amount
        )

    table = Table(data)

    table.setStyle(
        TableStyle([
            (
                "BACKGROUND",
                (0, 0),
                (-1, 0),
                colors.green
            ),
            (
                "TEXTCOLOR",
                (0, 0),
                (-1, 0),
                colors.white
            ),
            (
                "GRID",
                (0, 0),
                (-1, -1),
                1,
                colors.black
            ),
            (
                "FONTNAME",
                (0, 0),
                (-1, 0),
                "Helvetica-Bold"
            )
        ])
    )

    story.append(table)
    story.append(Spacer(1, 20))

    if category_data:
        plt.figure(figsize=(5, 5))
        plt.pie(
            category_data.values(),
            labels=category_data.keys(),
            autopct="%1.1f%%"
        )
        plt.title("Personal Expense Distribution")

        chart_path = os.path.join(
            tempfile.gettempdir(),
            "fintrack_personal_chart.png"
        )

        plt.savefig(
            chart_path,
            bbox_inches="tight"
        )
        plt.close()

        story.append(
            Image(
                chart_path,
                width=350,
                height=250
            )
        )

    doc.build(story)

    return send_file(
        filename,
        as_attachment=True,
        download_name="FinTrack_Personal_Report.pdf"
    )


@app.route("/family_report")
def family_report():
    if "user_id" not in session:
        return redirect("/")

    user = User.query.get(
        session["user_id"]
    )

    if not user.family_id:
        return redirect("/family_dashboard")

    members = User.query.filter_by(
        family_id=user.family_id
    ).all()

    ids = [m.id for m in members]

    expenses = FamilyExpense.query.filter(
        FamilyExpense.user_id.in_(ids)
    ).all()

    filename = os.path.join(
        tempfile.gettempdir(),
        "family_report.pdf"
    )

    doc = SimpleDocTemplate(
        filename,
        pagesize=letter
    )

    story = []

    stylesheet = styles.getSampleStyleSheet()

    story.append(
        Paragraph(
            "FinTrack Family Expense Report",
            stylesheet["Title"]
        )
    )

    total = sum(
        e.amount for e in expenses
    )

    story.append(
        Paragraph(
            f"Total Family Expense: ₹{total:.2f}",
            stylesheet["BodyText"]
        )
    )

    story.append(
        Spacer(1, 15)
    )

    data = [[
        "Member",
        "Category",
        "Amount",
        "Date",
        "Payment Mode"
    ]]

    category_data = {}

    for e in expenses:
        data.append([
            e.member,
            e.category,
            f"₹{e.amount:.2f}",
            e.date,
            e.payment_mode
        ])

        category_data[e.category] = (
            category_data.get(
                e.category,
                0
            ) + e.amount
        )

    table = Table(data)

    table.setStyle(
        TableStyle([
            (
                "BACKGROUND",
                (0, 0),
                (-1, 0),
                colors.green
            ),
            (
                "TEXTCOLOR",
                (0, 0),
                (-1, 0),
                colors.white
            ),
            (
                "GRID",
                (0, 0),
                (-1, -1),
                1,
                colors.black
            ),
            (
                "FONTNAME",
                (0, 0),
                (-1, 0),
                "Helvetica-Bold"
            )
        ])
    )

    story.append(table)
    story.append(Spacer(1, 20))

    if category_data:
        plt.figure(figsize=(5, 5))
        plt.pie(
            category_data.values(),
            labels=category_data.keys(),
            autopct="%1.1f%%"
        )
        plt.title("Family Expense Distribution")

        chart_path = os.path.join(
            tempfile.gettempdir(),
            "fintrack_family_chart.png"
        )

        plt.savefig(
            chart_path,
            bbox_inches="tight"
        )
        plt.close()

        story.append(
            Image(
                chart_path,
                width=350,
                height=250
            )
        )

    doc.build(story)

    return send_file(
        filename,
        as_attachment=True,
        download_name="FinTrack_Family_Report.pdf"
    )


@app.route("/download_report")
def download_report():
    if "user_id" not in session:
        return redirect("/")
    return redirect("/report")


@app.route("/download_family_report")
def download_family_report():
    if "user_id" not in session:
        return redirect("/")
    return redirect("/family_report")


# ============================================================
# APPLICATION START
# ============================================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False,
        use_reloader=False
    )
