"""Расчет экономии при досрочном погашении (аннуитет, ставка из договора).

Считаем кодом, а не моделью: это точная арифметика, модель здесь не нужна.
"""


def _annuity(principal: float, r: float, n: int) -> float:
    if r == 0:
        return principal / n
    return principal * r / (1 - (1 + r) ** -n)


def _schedule_interest(principal: float, r: float, payment: float, extra: float = 0.0,
                       payoff_after: int | None = None, max_months: int = 600):
    """Возвращает (месяцев, сумма процентов) до полного погашения."""
    bal, months, interest = principal, 0, 0.0
    while bal > 0.5 and months < max_months:
        months += 1
        i = bal * r
        interest += i
        if payoff_after is not None and months == payoff_after:
            return months, interest
        bal = bal + i - payment - extra
    return months, interest


def _round_extra(payment: float) -> int:
    step = 5000 if payment >= 20000 else 1000
    return max(step, int(round(payment * 0.15 / step)) * step)


def early_repayment(summary: dict) -> dict | None:
    amount = summary.get("amount")
    rate = summary.get("rate")
    n = summary.get("term_months")
    if not amount or rate is None or not n or n < 3:
        return None
    r = rate / 100 / 12
    pay = _annuity(amount, r, n)
    _, base_interest = _schedule_interest(amount, r, pay)

    extra = _round_extra(pay)
    m_extra, i_extra = _schedule_interest(amount, r, pay, extra=extra)

    half = max(1, n // 2)
    _, i_half = _schedule_interest(amount, r, pay, payoff_after=half)

    return {
        "extra": extra,
        "months_saved": max(0, n - m_extra),
        "saved_extra": max(0.0, base_interest - i_extra),
        "half_months": half,
        "saved_half": max(0.0, base_interest - i_half),
    }
