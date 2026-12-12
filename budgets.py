from datetime import date
from decimal import Decimal

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from models import Budget, Category, SavingsGoal, db, month_totals
from transactions import parse_amount, parse_date

bp = Blueprint("budgets", __name__)


def previous_month(month):
    y, m = map(int, month.split("-"))
    return f"{y - (m == 1)}-{(m - 2) % 12 + 1:02d}"


def budget_status(user_id, month):
    """Every budget of the month with spent amount, percent used and a status: ok / warning / over."""
    spent = dict(month_totals(user_id, month)["by_category"])
    warn = current_app.config["BUDGET_WARNING_PERCENT"]
    rows = []
    for b in Budget.query.filter_by(user_id=user_id, month=month).all():
        used = spent.get(b.category.name, Decimal(0))
        pct = round(float(used) / float(b.limit_amount) * 100) if b.limit_amount else 0
        status = "over" if pct >= 100 else "warning" if pct >= warn else "ok"
        rows.append({"budget": b, "spent": used, "left": b.limit_amount - used, "percent": pct, "status": status})
    return sorted(rows, key=lambda r: -r["percent"])


@bp.route("/budgets", methods=["GET", "POST"])
@login_required
def index():
    month = request.values.get("month", date.today().strftime("%Y-%m"))
    categories = [c for c in current_user.categories() if c.name != "Salary"]
    if request.method == "POST":
        cat_id = request.form.get("category_id", type=int)
        limit = parse_amount(request.form.get("limit", ""))
        if cat_id not in {c.id for c in categories} or limit is None or limit <= 0:
            flash("Choose a category and enter a limit greater than 0.", "danger")
        else:
            b = Budget.query.filter_by(user_id=current_user.id, category_id=cat_id, month=month).first()
            if b:
                b.limit_amount = limit
                flash("Budget updated.", "success")
            else:
                db.session.add(Budget(user_id=current_user.id, category_id=cat_id, month=month, limit_amount=limit))
                flash("Budget added.", "success")
            db.session.commit()
        return redirect(url_for("budgets.index", month=month))
    rows = budget_status(current_user.id, month)
    total_limit = sum((r["budget"].limit_amount for r in rows), Decimal(0))
    total_spent = sum((r["spent"] for r in rows), Decimal(0))
    return render_template("budgets.html", month=month, rows=rows, categories=categories,
                           total_limit=total_limit, total_spent=total_spent, prev=previous_month(month))


@bp.route("/budgets/copy", methods=["POST"])
@login_required
def copy_previous():
    month = request.form.get("month")
    prev = previous_month(month)
    existing = {b.category_id for b in Budget.query.filter_by(user_id=current_user.id, month=month)}
    n = 0
    for b in Budget.query.filter_by(user_id=current_user.id, month=prev):
        if b.category_id not in existing:
            db.session.add(Budget(user_id=current_user.id, category_id=b.category_id, month=month, limit_amount=b.limit_amount))
            n += 1
    db.session.commit()
    flash(f"{n} budgets copied from {prev}." if n else f"No budgets to copy from {prev}.", "info")
    return redirect(url_for("budgets.index", month=month))


@bp.route("/budgets/<int:budget_id>/delete", methods=["POST"])
@login_required
def delete(budget_id):
    b = db.session.get(Budget, budget_id)
    if b is None or b.user_id != current_user.id:
        abort(404)
    month = b.month
    db.session.delete(b)
    db.session.commit()
    flash("Budget removed.", "info")
    return redirect(url_for("budgets.index", month=month))


@bp.route("/goals", methods=["GET", "POST"])
@login_required
def goals():
    if request.method == "POST":
        title = request.form.get("title", "").strip()[:100]
        target = parse_amount(request.form.get("target", ""))
        when = parse_date(request.form.get("target_date", "")) if request.form.get("target_date") else None
        if not title or target is None or target <= 0:
            flash("Enter a name and a target amount greater than 0.", "danger")
        else:
            db.session.add(SavingsGoal(user_id=current_user.id, title=title, target_amount=target, saved_amount=0, target_date=when))
            db.session.commit()
            flash(f"Goal \"{title}\" created.", "success")
        return redirect(url_for("budgets.goals"))
    items = SavingsGoal.query.filter_by(user_id=current_user.id).order_by(SavingsGoal.target_date.is_(None), SavingsGoal.target_date).all()
    today = date.today()
    for g in items:
        g.months_left = None
        g.per_month = None
        if g.target_date and g.target_date > today:
            g.months_left = max(1, (g.target_date.year - today.year) * 12 + g.target_date.month - today.month)
            g.per_month = max(Decimal(0), g.target_amount - (g.saved_amount or 0)) / g.months_left
    return render_template("goals.html", goals=items)


@bp.route("/goals/<int:goal_id>/add", methods=["POST"])
@login_required
def add_to_goal(goal_id):
    g = db.session.get(SavingsGoal, goal_id)
    if g is None or g.user_id != current_user.id:
        abort(404)
    amount = parse_amount(request.form.get("amount", ""))
    if amount is None or amount == 0:
        flash("Enter an amount.", "danger")
    else:
        g.saved_amount = max(Decimal(0), (g.saved_amount or 0) + amount)
        db.session.commit()
        flash("Goal reached – well done!" if g.percent >= 100 else "Goal updated.", "success")
    return redirect(url_for("budgets.goals"))


@bp.route("/goals/<int:goal_id>/delete", methods=["POST"])
@login_required
def delete_goal(goal_id):
    g = db.session.get(SavingsGoal, goal_id)
    if g is None or g.user_id != current_user.id:
        abort(404)
    db.session.delete(g)
    db.session.commit()
    flash("Goal deleted.", "info")
    return redirect(url_for("budgets.goals"))
