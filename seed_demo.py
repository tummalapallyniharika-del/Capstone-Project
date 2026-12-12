"""Creates a demo account with three months of realistic student data.
Run:  python seed_demo.py      then log in with  demo@spendwise.app / demo1234"""
import random
from datetime import date, timedelta
from decimal import Decimal

from app import app
from models import Budget, Category, SavingsGoal, Transaction, User, db

EMAIL, PASSWORD = "demo@spendwise.app", "demo1234"


def month_start(d, back):
    y, m = d.year, d.month - back
    while m <= 0:
        m += 12; y -= 1
    return date(y, m, 1)


def seed(today=None):
    today = today or date.today()
    rnd = random.Random(7)
    old = User.query.filter_by(email=EMAIL).first()
    if old:
        db.session.delete(old); db.session.commit()
    user = User(name="Alex Student", email=EMAIL)
    user.set_password(PASSWORD)
    db.session.add(user); db.session.commit()
    cat = {c.name: c.id for c in Category.query.filter_by(user_id=None)}
    gym = Category(name="Gym", user_id=user.id); db.session.add(gym); db.session.commit()
    cat["Gym"] = gym.id

    def add(kind, name, amount, day, note):
        if day <= today:
            db.session.add(Transaction(user_id=user.id, kind=kind, category_id=cat[name], amount=Decimal(str(round(amount, 2))), date=day, note=note))

    for back in (3, 2, 1, 0):
        start = month_start(today, back)
        add("income", "Salary", 1450, start, "Campus library job")
        add("income", "Salary", 1450, start + timedelta(days=14), "Campus library job")
        add("expense", "Rent", 650, start, "Monthly rent")
        add("expense", "Bills", 45, start + timedelta(days=8), "Internet")
        add("expense", "Bills", 38 + rnd.random() * 20, start + timedelta(days=11), "Electricity")
        add("expense", "Entertainment", 15.49, start + timedelta(days=4), "Netflix")
        add("expense", "Entertainment", 10.99, start + timedelta(days=13), "Spotify")
        add("expense", "Gym", 29.99, start + timedelta(days=2), "Gym membership")
        for i in range(9):
            add("expense", "Food", 25 + rnd.random() * 45, start + timedelta(days=1 + i * 3), rnd.choice(["Groceries Kroger", "Walmart groceries", "Aldi"]))
        for i in range(7):
            add("expense", "Food", 6 + rnd.random() * 12, start + timedelta(days=2 + i * 4), rnd.choice(["Starbucks", "Chipotle", "Pizza with friends", "Subway"]))
        for i in range(5 + back):
            add("expense", "Transport", 9 + rnd.random() * 18, start + timedelta(days=3 + i * 5), rnd.choice(["Uber", "Bus pass top-up", "Gas"]))
        for i in range(2 + (back == 1) * 3):
            add("expense", "Shopping", 20 + rnd.random() * 60, start + timedelta(days=6 + i * 6), rnd.choice(["Amazon", "Target", "New shoes", "Books"]))
    month = today.strftime("%Y-%m")
    for name, limit in [("Food", 450), ("Transport", 110), ("Shopping", 120), ("Entertainment", 40), ("Bills", 100)]:
        db.session.add(Budget(user_id=user.id, category_id=cat[name], month=month, limit_amount=Decimal(limit)))
    db.session.add(SavingsGoal(user_id=user.id, title="New laptop", target_amount=Decimal(1200), saved_amount=Decimal(540),
                               target_date=today + timedelta(days=120)))
    db.session.add(SavingsGoal(user_id=user.id, title="Emergency fund", target_amount=Decimal(1000), saved_amount=Decimal(1000)))
    db.session.add(SavingsGoal(user_id=user.id, title="Spring break trip", target_amount=Decimal(800), saved_amount=Decimal(150),
                               target_date=today + timedelta(days=150)))
    db.session.commit()
    return user


if __name__ == "__main__":
    with app.app_context():
        seed()
    print(f"Demo data created. Log in with {EMAIL} / {PASSWORD}")
