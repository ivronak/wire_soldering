"""Tally ke baaki default account groups (Accounts T3)

Revision ID: c3f6b9d2e5a8
Revises: b2e5a8c1d4f7
Create Date: 2026-12-09

Tally ke predefined groups me se jo abhi nahi the wo jodta hai (system group = rename / hatana nahi hota), aur Reserves & Surplus ko Capital Account ke andar
rakhta hai. Jo group pehle se hai (naam se) wo chhua nahi jaata. Reports classification se chalti hain, isliye parent badalne se koi amount nahi badalta.
"""
import sqlalchemy as sa
from alembic import op

revision = "c3f6b9d2e5a8"
down_revision = "b2e5a8c1d4f7"
branch_labels = None
depends_on = None

# (name, classification, parent name)
NEW_GROUPS = [
    ("Direct Incomes", "INCOME", None),
    ("Indirect Incomes", "INCOME", None),
    ("Investments", "ASSET", None),
    ("Misc. Expenses (ASSET)", "ASSET", None),
    ("Suspense A/c", "ASSET", None),
    ("Deposits (Asset)", "ASSET", "Current Assets"),
    ("Loans & Advances (Asset)", "ASSET", "Current Assets"),
    ("Provisions", "LIABILITY", "Current Liabilities"),
    ("Bank OD A/c", "LIABILITY", "Loans"),
    ("Secured Loans", "LIABILITY", "Loans"),
    ("Unsecured Loans", "LIABILITY", "Loans"),
]


def upgrade():
    conn = op.get_bind()
    groups = sa.table("chart_of_accounts_groups", sa.column("id", sa.Integer), sa.column("name", sa.String), sa.column("classification", sa.String),
                      sa.column("parent_id", sa.Integer), sa.column("is_system", sa.Boolean), sa.column("created_at", sa.DateTime))

    def group_id(name):
        return conn.execute(sa.select(groups.c.id).where(groups.c.name == name)).scalar()

    for name, classification, parent in NEW_GROUPS:
        if group_id(name) is not None:
            continue
        conn.execute(groups.insert().values(name=name, classification=classification, parent_id=group_id(parent) if parent else None,
                                            is_system=True, created_at=sa.func.current_timestamp()))
    capital = group_id("Capital Account")
    if capital is not None:
        conn.execute(groups.update().where(groups.c.name == "Reserves & Surplus").values(parent_id=capital))


def downgrade():
    conn = op.get_bind()
    names = ", ".join("'%s'" % n.replace("'", "''") for n, _c, _p in NEW_GROUPS)
    # Sirf wo jo khaali hain (koi ledger / sub-group nahi)
    conn.execute(sa.text("DELETE FROM chart_of_accounts_groups WHERE name IN (%s) AND id NOT IN (SELECT group_id FROM ledgers) "
                         "AND id NOT IN (SELECT parent_id FROM chart_of_accounts_groups WHERE parent_id IS NOT NULL)" % names))
    conn.execute(sa.text("UPDATE chart_of_accounts_groups SET parent_id = NULL WHERE name = 'Reserves & Surplus'"))
