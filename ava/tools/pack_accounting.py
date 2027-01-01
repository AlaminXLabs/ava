"""25 accounting and company ratios."""
from math import log

from ..formulas import formulas

formulas(globals(), "pack_accounting", "Accounting ratios", "ratio|asset|profit|account|হিসাববিজ্ঞান|মূলধন|সম্পদ|দায়", {
    "gross_profit": lambda sales=1000, goods_cost=600: sales - goods_cost,
    "net_profit": lambda sales=1000, goods_cost=600, expenses=150, tax=50: sales - goods_cost - expenses - tax,
    "net_margin": lambda net=200, sales=1000: net / sales * 100,
    "current_ratio": lambda current_assets=500, current_debts=250: current_assets / current_debts,
    "quick_ratio": lambda current_assets=500, stock=100, current_debts=250: (current_assets - stock) / current_debts,
    "cash_ratio": lambda cash=100, current_debts=250: cash / current_debts,
    "working_capital": lambda current_assets=500, current_debts=250: current_assets - current_debts,
    "debt_equity": lambda debt=400, equity=800: debt / equity,
    "debt_ratio": lambda debt=400, assets=1200: debt / assets,
    "owner_equity": lambda assets=1200, debt=400: assets - debt,
    "return_on_assets": lambda net=120, assets=1200: net / assets * 100,
    "return_on_equity": lambda net=120, equity=800: net / equity * 100,
    "asset_turnover": lambda sales=2400, assets=1200: sales / assets,
    "stock_turnover": lambda goods_cost=600, average_stock=100: goods_cost / average_stock,
    "stock_days": lambda goods_cost=600, average_stock=100: average_stock / goods_cost * 365,
    "receivable_days": lambda receivable=100, credit_sales=1200: receivable / credit_sales * 365,
    "payable_days": lambda payable=80, purchases=800: payable / purchases * 365,
    "contribution_margin": lambda price=50, variable_cost=30: price - variable_cost,
    "break_even_sales": lambda fixed=10000, margin_percent=40: fixed / (margin_percent / 100),
    "target_units": lambda fixed=10000, target=5000, price=50, variable_cost=30: (fixed + target) / (price - variable_cost),
    "operating_leverage": lambda contribution=4000, operating_profit=1000: contribution / operating_profit,
    "straight_depreciation": lambda cost=10000, scrap=1000, years=5: (cost - scrap) / years,
    "present_value": lambda future=1000, rate=10, years=2: future / (1 + rate / 100) ** years,
    "annual_growth_rate": lambda start=100, end=200, years=5: ((end / start) ** (1 / years) - 1) * 100,
    "years_to_target": lambda now=1000, target=2000, rate=10: log(target / now) / log(1 + rate / 100),
})
