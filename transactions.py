import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from models import Category, Transaction, db, month_bounds

bp = Blueprint("transactions", __name__, url_prefix="/transactions")

# keyword -> category, used to suggest a category for imported bank lines
CATEGORY_RULES = {
    "Food": ["restaurant", "cafe", "coffee", "starbucks", "mcdonald", "pizza", "grocery", "walmart", "kroger", "aldi",
             "doordash", "uber eats", "grubhub", "subway", "chipotle", "burger", "dunkin", "taco"],
    "Transport": ["uber", "lyft", "shell", "exxon", "bp ", "gas", "fuel", "parking", "metro", "bus", "train", "amtrak"],
    "Shopping": ["amazon", "target", "best buy", "ikea", "h&m", "zara", "nike", "ebay", "etsy"],
    "Bills": ["electric", "water", "internet", "comcast", "xfinity", "verizon", "at&t", "t-mobile", "insurance", "phone"],
    "Entertainment": ["netflix", "spotify", "hulu", "disney", "cinema", "movie", "steam", "playstation", "xbox", "ticket"],
    "Rent": ["rent", "apartment", "housing", "landlord", "lease"],
    "Salary": ["salary", "payroll", "paycheck", "direct dep", "wage"],
}


def parse_amount(text):
    try:
        value = Decimal(str(text).replace("$", "").replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None
    return value.quantize(Decimal("0.01"))


def parse_date(text):
    text = str(text).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%m/%d/%y", "%d-%m-%Y", "%b %d, %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def suggest_category(description, categories):
    """Pick a category for a bank line: first the user's own earlier notes, then the keyword rules."""
    text = (description or "").lower()
    by_name = {c.name: c for c in categories}
    earlier = (Transaction.query.filter(Transaction.user_id == current_user.id, Transaction.note.isnot(None))
               .order_by(Transaction.date.desc()).limit(300).all())
    for t in earlier:
        if t.note and len(t.note) >= 4 and t.note.lower() in text:
            return t.category
    for name, words in CATEGORY_RULES.items():
        if name in by_name and any(w in text for w in words):
            return by_name[name]
    return by_name.get("Other")


def own_transaction(tx_id):
    tx = db.session.get(Transaction, tx_id)
    if tx is None or tx.user_id != current_user.id:
        abort(404)
    return tx


def read_form(categories):
    """Validate the add/edit form. Returns (values, errors)."""
    errors = []
    kind = request.form.get("kind")
    if kind not in ("income", "expense"):
        errors.append("Choose income or expense.")
    amount = parse_amount(request.form.get("amount", ""))
    if amount is None or amount <= 0:
        errors.append("Enter an amount greater than 0.")
    elif amount > Decimal("1000000"):
        errors.append("The amount is too large.")
    when = parse_date(request.form.get("date", ""))
    if when is None:
        errors.append("Enter a valid date.")
    cat_ids = {c.id for c in categories}
    try:
        category_id = int(request.form.get("category_id", 0))
    except ValueError:
        category_id = 0
    if category_id not in cat_ids:
        errors.append("Choose a category.")
    note = request.form.get("note", "").strip()[:200]
    return dict(kind=kind, amount=amount, date=when, category_id=category_id, note=note or None), errors


@bp.route("/")
@login_required
def index():
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    category_id = request.args.get("category", type=int)
    kind = request.args.get("kind", "")
    search = request.args.get("q", "").strip()
    q = Transaction.query.filter_by(user_id=current_user.id)
    if month != "all":
        try:
            start, end = month_bounds(month)
        except ValueError:
            month = date.today().strftime("%Y-%m")
            start, end = month_bounds(month)
        q = q.filter(Transaction.date >= start, Transaction.date < end)
    if category_id:
        q = q.filter_by(category_id=category_id)
    if kind in ("income", "expense"):
        q = q.filter_by(kind=kind)
    if search:
        q = q.filter(Transaction.note.ilike(f"%{search}%"))
    items = q.order_by(Transaction.date.desc(), Transaction.id.desc()).all()
    income = sum((t.amount for t in items if t.kind == "income"), Decimal(0))
    expense = sum((t.amount for t in items if t.kind == "expense"), Decimal(0))
    months = sorted({t.date.strftime("%Y-%m") for t in Transaction.query.filter_by(user_id=current_user.id)}
                    | {date.today().strftime("%Y-%m")}, reverse=True)
    return render_template("transactions/list.html", items=items, income=income, expense=expense,
                           month=month, months=months, category_id=category_id, kind=kind, search=search,
                           categories=current_user.categories())


@bp.route("/add", methods=["GET", "POST"])
@login_required
def add():
    categories = current_user.categories()
    values = {"kind": request.args.get("kind", "expense"), "date": date.today(), "amount": "", "note": "", "category_id": None}
    if request.method == "POST":
        values, errors = read_form(categories)
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            db.session.add(Transaction(user_id=current_user.id, **values))
            db.session.commit()
            flash("Transaction saved.", "success")
            if request.form.get("again"):
                return redirect(url_for("transactions.add", kind=values["kind"]))
            return redirect(url_for("transactions.index", month=values["date"].strftime("%Y-%m")))
    return render_template("transactions/form.html", values=values, categories=categories, editing=False)


@bp.route("/<int:tx_id>/edit", methods=["GET", "POST"])
@login_required
def edit(tx_id):
    tx = own_transaction(tx_id)
    categories = current_user.categories()
    values = dict(kind=tx.kind, amount=tx.amount, date=tx.date, category_id=tx.category_id, note=tx.note or "")
    if request.method == "POST":
        values, errors = read_form(categories)
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            for k, v in values.items():
                setattr(tx, k, v)
            db.session.commit()
            flash("Transaction updated.", "success")
            return redirect(url_for("transactions.index", month=tx.date.strftime("%Y-%m")))
    return render_template("transactions/form.html", values=values, categories=categories, editing=True, tx=tx)


@bp.route("/<int:tx_id>/delete", methods=["POST"])
@login_required
def delete(tx_id):
    tx = own_transaction(tx_id)
    month = tx.date.strftime("%Y-%m")
    db.session.delete(tx)
    db.session.commit()
    flash("Transaction deleted.", "info")
    return redirect(url_for("transactions.index", month=month))


@bp.route("/categories", methods=["GET", "POST"])
@login_required
def categories():
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:50]
        existing = {c.name.lower() for c in current_user.categories()}
        if not name:
            flash("Enter a category name.", "danger")
        elif name.lower() in existing:
            flash("This category already exists.", "warning")
        else:
            db.session.add(Category(name=name, user_id=current_user.id))
            db.session.commit()
            flash(f"Category \"{name}\" added.", "success")
        return redirect(url_for("transactions.categories"))
    cats = current_user.categories()
    counts = {c.id: Transaction.query.filter_by(user_id=current_user.id, category_id=c.id).count() for c in cats}
    return render_template("transactions/categories.html", categories=cats, counts=counts)


@bp.route("/categories/<int:cat_id>/delete", methods=["POST"])
@login_required
def delete_category(cat_id):
    cat = db.session.get(Category, cat_id)
    if cat is None or cat.user_id != current_user.id:
        abort(404)
    if Transaction.query.filter_by(category_id=cat.id).count():
        flash("This category is used by transactions. Move or delete them first.", "warning")
    else:
        db.session.delete(cat)
        db.session.commit()
        flash("Category deleted.", "info")
    return redirect(url_for("transactions.categories"))


def read_bank_csv(raw):
    """Read a bank CSV export. Needs a date column, a description column and either one amount
    column (negative = money out) or separate debit/credit columns."""
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("The file is empty.")
    cols = {c.lower().strip(): c for c in reader.fieldnames}

    def find(*names):
        for n in names:
            for low, orig in cols.items():
                if n in low:
                    return orig
        return None

    c_date = find("date")
    c_desc = find("description", "details", "memo", "name", "payee")
    c_amount = find("amount")
    c_debit, c_credit = find("debit", "withdrawal"), find("credit", "deposit")
    if not c_date or not c_desc or not (c_amount or c_debit or c_credit):
        raise ValueError("Could not find the date, description and amount columns in the file.")
    rows, skipped = [], 0
    for r in reader:
        when = parse_date(r.get(c_date, ""))
        if c_amount:
            value = parse_amount(r.get(c_amount, ""))
        else:
            debit = parse_amount(r.get(c_debit, "") or 0) or Decimal(0)
            credit = parse_amount(r.get(c_credit, "") or 0) or Decimal(0)
            value = credit - debit
        if when is None or value is None or value == 0:
            skipped += 1
            continue
        rows.append({"date": when, "description": (r.get(c_desc) or "").strip()[:200],
                     "amount": abs(value), "kind": "income" if value > 0 else "expense"})
    return rows, skipped


@bp.route("/import", methods=["GET", "POST"])
@login_required
def import_csv():
    categories = current_user.categories()
    if request.method == "POST" and request.form.get("step") == "confirm":
        count = 0
        for i in range(int(request.form.get("rows", 0))):
            if not request.form.get(f"use_{i}"):
                continue
            amount = parse_amount(request.form.get(f"amount_{i}"))
            when = parse_date(request.form.get(f"date_{i}"))
            kind = request.form.get(f"kind_{i}")
            cat_id = request.form.get(f"cat_{i}", type=int)
            if amount is None or when is None or kind not in ("income", "expense") or cat_id not in {c.id for c in categories}:
                continue
            db.session.add(Transaction(user_id=current_user.id, kind=kind, amount=amount, date=when,
                                       category_id=cat_id, note=request.form.get(f"desc_{i}", "")[:200] or None))
            count += 1
        db.session.commit()
        flash(f"{count} transactions imported.", "success")
        return redirect(url_for("transactions.index", month="all"))
    if request.method == "POST":
        file = request.files.get("file")
        if not file or not file.filename.lower().endswith(".csv"):
            flash("Please choose a .csv file.", "danger")
            return redirect(url_for("transactions.import_csv"))
        try:
            rows, skipped = read_bank_csv(file.read())
        except ValueError as e:
            flash(str(e), "danger")
            return redirect(url_for("transactions.import_csv"))
        if not rows:
            flash("No transactions were found in the file.", "warning")
            return redirect(url_for("transactions.import_csv"))
        # mark lines that are already saved (same date, amount and description)
        for r in rows:
            r["category"] = suggest_category(r["description"], categories)
            r["duplicate"] = Transaction.query.filter_by(user_id=current_user.id, date=r["date"], amount=r["amount"],
                                                         note=r["description"] or None).first() is not None
        return render_template("transactions/import.html", rows=rows, skipped=skipped, categories=categories, preview=True)
    return render_template("transactions/import.html", preview=False)
