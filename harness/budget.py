"""Exact, bounded accounting of reported costs for one guarded tools run."""

from dataclasses import dataclass, field
from decimal import Decimal, DecimalException, Inexact, MAX_EMAX, MIN_EMIN, localcontext


MAX_COST_DIGITS = 4096


def positive_budget(value: Decimal) -> bool:
    return type(value) is Decimal and value.is_finite() and value > 0


def reported_cost(value) -> Decimal | None:
    if type(value) not in (int, Decimal):
        return None
    cost = Decimal(value)
    if cost.is_finite() and cost >= 0 and len(cost.as_tuple().digits) <= MAX_COST_DIGITS:
        return cost
    return None


def exact_combine(left: Decimal, right: Decimal, *, subtract=False) -> Decimal | None:
    """Bound coefficient width before arithmetic; never round a monetary sum."""
    if right.is_zero():
        return left
    if left.is_zero() and not subtract:
        return right
    width = max(left.adjusted(), right.adjusted()) - min(
        left.as_tuple().exponent, right.as_tuple().exponent) + 1
    if width > MAX_COST_DIGITS:
        return None
    try:
        with localcontext() as context:
            context.prec = max(1, width + (not subtract))
            context.Emax, context.Emin = MAX_EMAX, MIN_EMIN
            context.traps[Inexact] = True
            result = left - right if subtract else left + right
            return result if len(result.as_tuple().digits) <= MAX_COST_DIGITS else None
    except DecimalException:
        return None


@dataclass
class BudgetGuard:
    limit: Decimal
    total: Decimal = Decimal(0)
    accounted_calls: int = 0
    _attempts: set[int] = field(default_factory=set, repr=False)
    _overrun_proven: bool = field(default=False, repr=False)

    def __post_init__(self):
        if not positive_budget(self.limit):
            raise ValueError("max_cost_usd must be a positive finite Decimal")

    def record(self, attempt: int, cost: Decimal | None) -> None:
        if attempt in self._attempts:
            return
        self._attempts.add(attempt)
        cost = reported_cost(cost)
        if cost is not None and (cost > self.limit or (cost == self.limit and self.total > 0)):
            self._overrun_proven = True
        total = exact_combine(self.total, cost) if cost is not None else None
        if total is not None:
            self.total = total
            self.accounted_calls += 1

    @property
    def complete(self) -> bool:
        return self.accounted_calls == len(self._attempts)

    @property
    def stop_reason(self) -> str | None:
        if not self.complete:
            return "cost_unavailable"
        if self.total >= self.limit:
            return "budget_limit"
        return None

    def snapshot(self) -> dict:
        proven = self.total > self.limit or self._overrun_proven
        exceeded = proven if self.complete or proven else None
        overrun = None
        if self.complete:
            overrun = exact_combine(self.total, self.limit, subtract=True) if exceeded else Decimal(0)
        return {"max_cost_usd": self.limit, "accumulated_cost_usd": self.total,
                "cost_complete": self.complete, "cost_accounted_calls": self.accounted_calls,
                "cost_attempts": len(self._attempts), "budget_overrun": exceeded,
                "overrun_usd": overrun}
