from datetime import date, datetime, timezone
from decimal import Decimal

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

DEFAULT_CATEGORIES = ["Rent", "Food", "Transport", "Shopping", "Bills", "Entertainment", "Salary", "Other"]


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    transactions = db.relationship("Transaction", backref="user", lazy=True, cascade="all, delete-orphan")
    budgets = db.relationship("Budget", backref="user", lazy=True, cascade="all, delete-orphan")
    goals = db.relationship("SavingsGoal", backref="user", lazy=True, cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def categories(self):
        """Default categories plus the user's own ones, sorted by name."""
        return (Category.query.filter((Category.user_id.is_(None)) | (Category.user_id == self.id))
                .order_by(Category.name).all())


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))  # NULL = default category for everyone

    @property
    def is_default(self):
        return self.user_id is None


class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False)
    kind = db.Column(db.String(10), nullable=False)  # "income" or "expense"
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    date = db.Column(db.Date, nullable=False, default=date.today)
    note = db.Column(db.String(200))

    category = db.relationship("Category")


class Budget(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False)
    month = db.Column(db.String(7), nullable=False)  # e.g. "2026-11"
    limit_amount = db.Column(db.Numeric(10, 2), nullable=False)

    category = db.relationship("Category")
    __table_args__ = (db.UniqueConstraint("user_id", "category_id", "month"),)


class SavingsGoal(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    target_amount = db.Column(db.Numeric(10, 2), nullable=False)
    saved_amount = db.Column(db.Numeric(10, 2), default=0)
    target_date = db.Column(db.Date)

    @property
    def percent(self):
        if not self.target_amount:
            return 0
        return min(100, round(float(self.saved_amount or 0) / float(self.target_amount) * 100))


def add_default_categories():
    if Category.query.filter_by(user_id=None).count() == 0:
        db.session.add_all([Category(name=n) for n in DEFAULT_CATEGORIES])
        db.session.commit()


def month_bounds(month):
    """'2026-11' -> (date(2026, 11, 1), date(2026, 12, 1))"""
    y, m = map(int, month.split("-"))
    start = date(y, m, 1)
    end = date(y + (m == 12), m % 12 + 1, 1)
    return start, end


def month_totals(user_id, month):
    """Income, expenses and spending per category for one month."""
    start, end = month_bounds(month)
    q = Transaction.query.filter(Transaction.user_id == user_id, Transaction.date >= start, Transaction.date < end)
    income = sum((t.amount for t in q if t.kind == "income"), Decimal(0))
    expense = sum((t.amount for t in q if t.kind == "expense"), Decimal(0))
    by_cat = (db.session.query(Category.name, func.sum(Transaction.amount))
              .join(Category, Transaction.category_id == Category.id)
              .filter(Transaction.user_id == user_id, Transaction.kind == "expense",
                      Transaction.date >= start, Transaction.date < end)
              .group_by(Category.name).order_by(func.sum(Transaction.amount).desc()).all())
    return {"income": income, "expense": expense, "balance": income - expense,
            "by_category": [(name, Decimal(total)) for name, total in by_cat]}
