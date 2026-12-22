"""Побудова математичної моделі задачі оптимального завантаження механізмів."""

from dataclasses import dataclass, field
from fractions import Fraction

from fraction_utils import to_fraction, fmt
from simplex import LinearProblem, solve, OPTIMAL

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
LETTERS = "ABCDEFGHIJ"


@dataclass
class MechanismTask:
    productivity: list                 # p[i][j], м3/год
    cost: list                         # c[i][j], грн/год
    time: list                         # T[i], год
    min_volume: list = None            # мінімальний обсяг робіт кожного виду, м3 (необов'язково)
    budget: Fraction = None            # граничні витрати, грн (необов'язково)
    mechanisms: list = field(default=None)
    works: list = field(default=None)

    def __post_init__(self):
        self.productivity = [[to_fraction(v) for v in row] for row in self.productivity]
        self.cost = [[to_fraction(v) for v in row] for row in self.cost]
        self.time = [to_fraction(v) for v in self.time]
        m, n = len(self.productivity), len(self.productivity[0])
        if self.min_volume is None:
            self.min_volume = [Fraction(0)] * n
        self.min_volume = [to_fraction(v) for v in self.min_volume]
        if self.budget is not None:
            self.budget = to_fraction(self.budget)
        self.mechanisms = self.mechanisms or ROMAN[:m]
        self.works = self.works or list(LETTERS[:n])
        self.validate()

    @property
    def m(self):
        return len(self.productivity)

    @property
    def n(self):
        return len(self.productivity[0])

    def validate(self):
        if any(len(row) != self.n for row in self.productivity + self.cost) or len(self.cost) != self.m:
            raise ValueError("Таблиці продуктивності та вартості мають бути однакового розміру")
        if len(self.time) != self.m or len(self.min_volume) != self.n:
            raise ValueError("Неповно задані ресурси часу або обсяги робіт")
        values = [v for row in self.productivity + self.cost for v in row] + self.time + self.min_volume
        if any(v < 0 for v in values) or (self.budget is not None and self.budget < 0):
            raise ValueError("Усі вихідні дані мають бути невід'ємними числами")

    def var_index(self, i, j):
        return i * self.n + j

    def var_name(self, i, j):
        """Ім'я змінної в симплекс-таблицях (наскрізна нумерація x1, x2, ...)."""
        return f"x{self.var_index(i, j) + 1}"

    def pair_name(self, i, j):
        """Ім'я змінної з подвійним індексом: механізм i, вид робіт j."""
        return f"x{i + 1}{j + 1}" if self.m < 10 and self.n < 10 else f"x{i + 1}_{j + 1}"

    def to_linear_problem(self):
        """Змінна x_ij — час роботи i-го механізму на j-му виді робіт, год."""
        m, n = self.m, self.n
        size = m * n
        objective = [self.productivity[i][j] for i in range(m) for j in range(n)]
        constraints, signs, bounds = [], [], []
        self.constraint_labels = []
        for i in range(m):  # ресурс робочого часу кожного механізму
            row = [Fraction(0)] * size
            for j in range(n):
                row[self.var_index(i, j)] = Fraction(1)
            constraints.append(row)
            signs.append("<=")
            bounds.append(self.time[i])
            self.constraint_labels.append(f"час механізму {self.mechanisms[i]}")
        for j in range(n):  # мінімально необхідний обсяг робіт виду j
            if self.min_volume[j] > 0:
                row = [Fraction(0)] * size
                for i in range(m):
                    row[self.var_index(i, j)] = self.productivity[i][j]
                constraints.append(row)
                signs.append(">=")
                bounds.append(self.min_volume[j])
                self.constraint_labels.append(f"обсяг робіт {self.works[j]}")
        if self.budget is not None:  # обмеження на сумарну вартість робіт
            constraints.append([self.cost[i][j] for i in range(m) for j in range(n)])
            signs.append("<=")
            bounds.append(self.budget)
            self.constraint_labels.append("витрати")
        return LinearProblem(objective, constraints, signs, bounds, "max")

    def model_text(self):
        """Текстовий запис математичної моделі."""
        lp = self.to_linear_problem()

        def linear(coefs):
            parts = []
            for c, name in zip(coefs, lp.var_names):
                if c == 0:
                    continue
                sign = " + " if parts else ""
                coef = "" if c == 1 else fmt(c)
                parts.append(f"{sign}{coef}{name}")
            return "".join(parts) or "0"

        lines = ["Змінні (год роботи механізму на виді робіт):"]
        for i in range(self.m):
            lines.append("  " + ",  ".join(
                f"{self.var_name(i, j)} = {self.pair_name(i, j)} ({self.mechanisms[i]}–{self.works[j]})"
                for j in range(self.n)))
        lines += ["", f"F = {linear(lp.objective)} → max", "", "Обмеження:"]
        for row, s, b in zip(lp.constraints, lp.signs, lp.bounds):
            lines.append(f"  {linear(row)} {s.replace('<=', '≤').replace('>=', '≥')} {fmt(b)}")
        lines.append(f"  x1, ..., x{self.m * self.n} ≥ 0")
        return "\n".join(lines)


@dataclass
class LoadingPlan:
    hours: list            # hours[i][j]
    volume: list           # обсяг робіт за механізмами та видами
    total_volume: Fraction
    total_cost: Fraction
    idle: list             # невикористаний час механізмів
    dual_prices: list
    solution: object


def solve_task(task: MechanismTask):
    """Розв'язує задачу та повертає план завантаження (або Solution з помилкою)."""
    solution = solve(task.to_linear_problem())
    if solution.status != OPTIMAL:
        return None, solution
    m, n = task.m, task.n
    hours = [[solution.values[task.var_name(i, j)] for j in range(n)] for i in range(m)]
    volume = [[hours[i][j] * task.productivity[i][j] for j in range(n)] for i in range(m)]
    total_cost = sum((hours[i][j] * task.cost[i][j] for i in range(m) for j in range(n)), Fraction(0))
    idle = [task.time[i] - sum(hours[i], Fraction(0)) for i in range(m)]
    plan = LoadingPlan(hours, volume, solution.objective_value, total_cost, idle,
                       solution.dual_prices, solution)
    return plan, solution


def variant_task():
    """Вихідні дані варіанту курсової роботи (табл. 1 завдання)."""
    return MechanismTask(
        productivity=[[30, 20, 40], [20, 30, 50], [60, 40, 20]],
        cost=[[2, 4, 3], [3, 2, 5], [5, 3, 6]],
        time=[400, 300, 280],
    )
