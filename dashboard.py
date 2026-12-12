import csv
import io
from datetime import date
from decimal import Decimal

from flask import Blueprint, Response, jsonify, render_template, request, send_file
from flask_login import current_user, login_required

from budgets import budget_status, previous_month
from models import SavingsGoal, Transaction, month_bounds, month_totals

bp = Blueprint("dashboard", __name__)


def last_months(n, end=None):
    month = end or date.today().strftime("%Y-%m")
    out = [month]
    for _ in range(n - 1):
        out.append(previous_month(out[-1]))
    return out[::-1]


def forecast_next_month(user_id, month):
    """Expected spending next month per category: weighted average of the last three months
    (the most recent month counts three times, the oldest once)."""
    months = last_months(3, month)
    weights = [1, 2, 3]
    totals = {}
    for w, m in zip(weights, months):
        for name, amount in month_totals(user_id, m)["by_category"]:
            totals.setdefault(name, [Decimal(0)] * 3)[weights.index(w)] = amount
    result = {name: sum(a * w for a, w in zip(vals, weights)) / sum(weights) for name, vals in totals.items()}
    return sorted(((n, v.quantize(Decimal("0.01"))) for n, v in result.items() if v > 0), key=lambda x: -x[1])


@bp.route("/dashboard")
@login_required
def index():
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    totals = month_totals(current_user.id, month)
    alerts = [r for r in budget_status(current_user.id, month) if r["status"] != "ok"]
    goals = SavingsGoal.query.filter_by(user_id=current_user.id).all()
    recent = (Transaction.query.filter_by(user_id=current_user.id)
              .order_by(Transaction.date.desc(), Transaction.id.desc()).limit(6).all())
    forecast = forecast_next_month(current_user.id, month)
    return render_template("dashboard.html", month=month, totals=totals, alerts=alerts, goals=goals,
                           recent=recent, forecast=forecast[:5], forecast_total=sum(v for _, v in forecast))


@bp.route("/dashboard/data")
@login_required
def data():
    """Numbers for the three dashboard charts."""
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    totals = month_totals(current_user.id, month)
    months = last_months(6, month)
    per_month = [month_totals(current_user.id, m) for m in months]
    # running balance at the end of each of the last 6 months
    balance = []
    for m in months:
        _, end = month_bounds(m)
        txs = Transaction.query.filter(Transaction.user_id == current_user.id, Transaction.date < end).all()
        balance.append(float(sum((t.amount if t.kind == "income" else -t.amount for t in txs), Decimal(0))))
    return jsonify({
        "categories": {"labels": [n for n, _ in totals["by_category"]], "values": [float(v) for _, v in totals["by_category"]]},
        "months": {"labels": months, "income": [float(p["income"]) for p in per_month], "expense": [float(p["expense"]) for p in per_month]},
        "balance": {"labels": months, "values": balance},
    })


@bp.route("/reports")
@login_required
def reports():
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    totals = month_totals(current_user.id, month)
    start, end = month_bounds(month)
    count = Transaction.query.filter(Transaction.user_id == current_user.id, Transaction.date >= start, Transaction.date < end).count()
    return render_template("reports.html", month=month, totals=totals, count=count,
                           budgets=budget_status(current_user.id, month), forecast=forecast_next_month(current_user.id, month))


def month_transactions(month):
    start, end = month_bounds(month)
    return (Transaction.query.filter(Transaction.user_id == current_user.id, Transaction.date >= start, Transaction.date < end)
            .order_by(Transaction.date).all())


@bp.route("/reports/<month>.csv")
@login_required
def report_csv(month):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Date", "Type", "Category", "Amount", "Note"])
    for t in month_transactions(month):
        w.writerow([t.date.isoformat(), t.kind, t.category.name, f"{t.amount:.2f}", t.note or ""])
    totals = month_totals(current_user.id, month)
    w.writerow([])
    w.writerow(["Total income", "", "", f"{totals['income']:.2f}"])
    w.writerow(["Total expenses", "", "", f"{totals['expense']:.2f}"])
    w.writerow(["Balance", "", "", f"{totals['balance']:.2f}"])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=spendwise_{month}.csv"})


@bp.route("/reports/<month>.pdf")
@login_required
def report_pdf(month):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    totals = month_totals(current_user.id, month)
    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"SpendWise {month}", leftMargin=50, rightMargin=50)
    blue = colors.HexColor("#3b5bdb")
    grid = TableStyle([("BACKGROUND", (0, 0), (-1, 0), blue), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                       ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")), ("FONTSIZE", (0, 0), (-1, -1), 9),
                       ("ALIGN", (-1, 1), (-1, -1), "RIGHT")])
    story = [Paragraph(f"SpendWise – Monthly report {month}", styles["Title"]),
             Paragraph(f"{current_user.name} &lt;{current_user.email}&gt;", styles["Normal"]), Spacer(1, 12)]
    summary = Table([["", "Amount"], ["Income", f"${totals['income']:,.2f}"], ["Expenses", f"${totals['expense']:,.2f}"],
                     ["Balance", f"${totals['balance']:,.2f}"]], colWidths=[200, 120])
    summary.setStyle(grid)
    story += [summary, Spacer(1, 14), Paragraph("Spending by category", styles["Heading2"])]
    cat_rows = [["Category", "Spent"]] + [[n, f"${v:,.2f}"] for n, v in totals["by_category"]]
    t = Table(cat_rows, colWidths=[200, 120]); t.setStyle(grid)
    story += [t, Spacer(1, 14)]
    budgets = budget_status(current_user.id, month)
    if budgets:
        story.append(Paragraph("Budgets", styles["Heading2"]))
        rows = [["Category", "Limit", "Spent", "Used"]] + [[r["budget"].category.name, f"${r['budget'].limit_amount:,.2f}",
                                                             f"${r['spent']:,.2f}", f"{r['percent']}%"] for r in budgets]
        t = Table(rows, colWidths=[160, 90, 90, 60]); t.setStyle(grid)
        story += [t, Spacer(1, 14)]
    story.append(Paragraph("Transactions", styles["Heading2"]))
    rows = [["Date", "Type", "Category", "Note", "Amount"]] + [
        [x.date.strftime("%b %d"), x.kind, x.category.name, (x.note or "")[:38], f"${x.amount:,.2f}"] for x in month_transactions(month)]
    t = Table(rows, colWidths=[55, 55, 90, 200, 70], repeatRows=1); t.setStyle(grid)
    story.append(t)
    doc.build(story)
    buf.seek(0)
    return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=f"spendwise_{month}.pdf")
