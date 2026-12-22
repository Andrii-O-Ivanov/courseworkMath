"""Табличний симплекс-метод (двохетапний) у точній арифметиці дробів.

Модуль розв'язує задачу лінійного програмування
    F = c1*x1 + ... + cn*xn -> max (min)
    ai1*x1 + ... + ain*xn  {<=, >=, =}  bi,   i = 1..m
    xj >= 0
і зберігає кожну симплекс-таблицю, щоб її можна було показати користувачу.
"""

from dataclasses import dataclass, field
from fractions import Fraction

from fraction_utils import to_fraction, fmt

MAX_ITERATIONS = 500

OPTIMAL = "optimal"
INFEASIBLE = "infeasible"
UNBOUNDED = "unbounded"


@dataclass
class LinearProblem:
    objective: list            # коефіцієнти цільової функції c
    constraints: list          # матриця A (m x n)
    signs: list                # "<=", ">=" або "=" для кожного обмеження
    bounds: list               # праві частини b
    sense: str = "max"         # "max" або "min"
    var_names: list = None     # імена змінних для виводу

    def __post_init__(self):
        self.objective = [to_fraction(v) for v in self.objective]
        self.constraints = [[to_fraction(v) for v in row] for row in self.constraints]
        self.bounds = [to_fraction(v) for v in self.bounds]
        n = len(self.objective)
        if not self.var_names:
            self.var_names = [f"x{j + 1}" for j in range(n)]
        if any(len(row) != n for row in self.constraints):
            raise ValueError("Кількість коефіцієнтів в обмеженнях не збігається з кількістю змінних")
        if len(self.signs) != len(self.constraints) or len(self.bounds) != len(self.constraints):
            raise ValueError("Неповно задані обмеження")
        if self.sense not in ("max", "min"):
            raise ValueError("Тип задачі має бути max або min")


@dataclass
class Step:
    """Одна симплекс-таблиця разом з поясненнями."""
    title: str
    phase: int
    names: list
    costs: list
    basis: list
    rows: list
    rhs: list
    delta: list
    delta0: Fraction
    pivot: tuple = None
    calculations: list = field(default_factory=list)
    note: str = ""


@dataclass
class Solution:
    status: str
    values: dict = field(default_factory=dict)       # значення вихідних змінних
    objective_value: Fraction = None
    slack_values: dict = field(default_factory=dict)  # значення додаткових змінних
    dual_prices: list = field(default_factory=list)   # двоїсті оцінки обмежень
    steps: list = field(default_factory=list)
    message: str = ""


class SimplexSolver:
    def __init__(self, problem: LinearProblem):
        self.problem = problem
        self.steps = []
        self._build_canonical_form()

    # ------------------------------------------------------------------
    # Побудова канонічної форми
    # ------------------------------------------------------------------
    def _build_canonical_form(self):
        p = self.problem
        n, m = len(p.objective), len(p.constraints)

        # Для задачі на мінімум шукаємо максимум функції -F
        sign = 1 if p.sense == "max" else -1
        self.c_main = [sign * v for v in p.objective]

        rows, rhs, kinds, self.row_flip = [], [], [], []
        for a, s, b in zip(p.constraints, p.signs, p.bounds):
            a = list(a)
            flip = 1
            if b < 0:  # права частина має бути невід'ємною
                a, b, flip = [-v for v in a], -b, -1
                s = {"<=": ">=", ">=": "<=", "=": "="}[s]
            rows.append(a)
            rhs.append(b)
            kinds.append(s)
            self.row_flip.append(flip)

        self.names = list(p.var_names)
        self.n_original = n
        self.slack_col = [None] * m   # стовпець додаткової змінної i-го обмеження
        self.slack_sign = [0] * m
        self.art_col = [None] * m     # стовпець штучної змінної

        slack_count = sum(1 for k in kinds if k in ("<=", ">="))
        art_count = sum(1 for k in kinds if k in (">=", "="))
        total = n + slack_count + art_count
        matrix = [row + [Fraction(0)] * (total - n) for row in rows]

        col = n
        for i, k in enumerate(kinds):
            if k in ("<=", ">="):
                self.slack_col[i] = col
                self.slack_sign[i] = 1 if k == "<=" else -1
                matrix[i][col] = Fraction(self.slack_sign[i])
                self.names.append(f"x{col + 1}")
                col += 1
        art_number = 1
        for i, k in enumerate(kinds):
            if k in (">=", "="):
                self.art_col[i] = col
                matrix[i][col] = Fraction(1)
                self.names.append(f"w{art_number}")
                art_number += 1
                col += 1

        self.artificial = {c for c in self.art_col if c is not None}
        self.matrix = matrix
        self.rhs = rhs
        self.basis = [self.slack_col[i] if kinds[i] == "<=" else self.art_col[i] for i in range(m)]
        self.kinds = kinds

    # ------------------------------------------------------------------
    # Основні операції над таблицею
    # ------------------------------------------------------------------
    def _deltas(self, costs):
        cb = [costs[j] for j in self.basis]
        deltas, calculations = [], []
        delta0 = sum((cb[i] * self.rhs[i] for i in range(len(self.basis))), Fraction(0))
        parts = " + ".join(f"{_p(cb[i])}·{_p(self.rhs[i])}" for i in range(len(self.basis)))
        calculations.append(f"Δ0 = {parts} = {fmt(delta0)}")
        for j in range(len(self.names)):
            value = sum((cb[i] * self.matrix[i][j] for i in range(len(self.basis))), Fraction(0)) - costs[j]
            deltas.append(value)
            if j in self.hidden:
                continue
            parts = " + ".join(f"{_p(cb[i])}·{_p(self.matrix[i][j])}" for i in range(len(self.basis)))
            calculations.append(f"Δ{j + 1} = {parts} − {_p(costs[j])} = {fmt(value)}"
                                if self.names[j].startswith("x") else
                                f"Δ({self.names[j]}) = {parts} − {_p(costs[j])} = {fmt(value)}")
        return deltas, delta0, calculations

    def _entering(self, deltas, allowed):
        best = None
        for j in allowed:
            if deltas[j] < 0 and (best is None or deltas[j] < deltas[best]):
                best = j
        return best

    def _leaving(self, col):
        best, best_ratio = None, None
        for i, row in enumerate(self.matrix):
            if row[col] > 0:
                ratio = self.rhs[i] / row[col]
                if (best_ratio is None or ratio < best_ratio
                        or (ratio == best_ratio and self.basis[i] < self.basis[best])):
                    best, best_ratio = i, ratio
        return best

    def _pivot(self, r, c):
        pivot = self.matrix[r][c]
        self.matrix[r] = [v / pivot for v in self.matrix[r]]
        self.rhs[r] /= pivot
        for i in range(len(self.matrix)):
            if i != r and self.matrix[i][c] != 0:
                k = self.matrix[i][c]
                self.matrix[i] = [a - k * b for a, b in zip(self.matrix[i], self.matrix[r])]
                self.rhs[i] -= k * self.rhs[r]
        self.basis[r] = c

    def _snapshot(self, title, phase, costs, deltas, delta0, calculations, pivot=None, note=""):
        visible = [j for j in range(len(self.names)) if j not in self.hidden]
        step = Step(
            title=title,
            phase=phase,
            names=[self.names[j] for j in visible],
            costs=[costs[j] for j in visible],
            basis=[self.names[j] for j in self.basis],
            rows=[[row[j] for j in visible] for row in self.matrix],
            rhs=list(self.rhs),
            delta=[deltas[j] for j in visible],
            delta0=delta0,
            pivot=None if pivot is None else (pivot[0], visible.index(pivot[1])),
            calculations=calculations,
            note=note,
        )
        step.cb = [costs[j] for j in self.basis]
        self.steps.append(step)

    def _run_phase(self, costs, phase, allowed):
        """Виконує ітерації симплекс-методу, доки всі оцінки не стануть невід'ємними."""
        for iteration in range(MAX_ITERATIONS):
            deltas, delta0, calculations = self._deltas(costs)
            col = self._entering(deltas, allowed)
            title = (f"Етап {phase}. " if self.two_phase else "") + (
                "Початкова симплекс-таблиця" if iteration == 0 else f"Ітерація {iteration}")
            if col is None:
                self._snapshot(title, phase, costs, deltas, delta0, calculations,
                               note="Усі оцінки Δj ≥ 0 — план оптимальний.")
                return OPTIMAL
            row = self._leaving(col)
            if row is None:
                self._snapshot(title, phase, costs, deltas, delta0, calculations,
                               note=f"У стовпці {self.names[col]} немає додатних елементів — "
                                    f"цільова функція необмежена.")
                return UNBOUNDED
            note = (f"Напрямний стовпець {self.names[col]} (Δ = {fmt(deltas[col])}), "
                    f"напрямний рядок {self.names[self.basis[row]]} "
                    f"(θ = {fmt(self.rhs[row])}/{fmt(self.matrix[row][col])} = "
                    f"{fmt(self.rhs[row] / self.matrix[row][col])}), "
                    f"напрямний елемент {fmt(self.matrix[row][col])}.")
            self._snapshot(title, phase, costs, deltas, delta0, calculations, (row, col), note)
            self._pivot(row, col)
        raise RuntimeError("Перевищено допустиму кількість ітерацій")

    # ------------------------------------------------------------------
    # Розв'язання
    # ------------------------------------------------------------------
    def solve(self):
        total = len(self.names)
        self.two_phase = bool(self.artificial)
        self.hidden = set()

        if self.two_phase:
            # Етап 1: мінімізуємо суму штучних змінних (максимізуємо -Σw)
            costs1 = [Fraction(-1) if j in self.artificial else Fraction(0) for j in range(total)]
            self._run_phase(costs1, 1, range(total))
            if sum((self.rhs[i] for i, b in enumerate(self.basis) if b in self.artificial), Fraction(0)) > 0:
                return Solution(INFEASIBLE, steps=self.steps,
                                message="Система обмежень несумісна — допустимих планів немає.")
            self._drive_out_artificial()

        # Етап 2: штучні змінні не можуть повертатися до базису і не показуються
        self.hidden = set(self.artificial)
        costs2 = self.c_main + [Fraction(0)] * (total - self.n_original)
        allowed = [j for j in range(total) if j not in self.artificial]
        status = self._run_phase(costs2, 2, allowed)
        if status == UNBOUNDED:
            return Solution(UNBOUNDED, steps=self.steps,
                            message="Цільова функція не обмежена на множині допустимих планів.")
        return self._extract(costs2)

    def _drive_out_artificial(self):
        """Виводить з базису штучні змінні, що залишились на нульовому рівні."""
        i = 0
        while i < len(self.basis):
            if self.basis[i] in self.artificial:
                col = next((j for j in range(len(self.names))
                            if j not in self.artificial and self.matrix[i][j] != 0), None)
                if col is None:  # лінійно залежне обмеження — вилучаємо рядок
                    del self.matrix[i], self.rhs[i], self.basis[i]
                    continue
                self._pivot(i, col)
            i += 1

    def _extract(self, costs):
        values = [Fraction(0)] * len(self.names)
        for i, j in enumerate(self.basis):
            values[j] = self.rhs[i]
        deltas, delta0, _ = self._deltas(costs)

        p = self.problem
        sign = 1 if p.sense == "max" else -1
        result = {p.var_names[j]: values[j] for j in range(self.n_original)}
        slacks = {self.names[c]: values[c] for c in self.slack_col if c is not None}

        # Двоїсті оцінки: оцінка стовпця початкової базисної змінної i-го рядка
        duals = []
        for i in range(len(p.constraints)):
            if self.slack_col[i] is not None:
                y = deltas[self.slack_col[i]] * self.slack_sign[i]
            else:
                y = deltas[self.art_col[i]]
            duals.append(y * self.row_flip[i] * sign)

        return Solution(OPTIMAL, values=result, objective_value=sign * delta0,
                        slack_values=slacks, dual_prices=duals, steps=self.steps,
                        message="Оптимальний план знайдено.")


def _p(value):
    """Від'ємні множники беремо в дужки: 2·(-1)."""
    return fmt(value) if value >= 0 else f"({fmt(value)})"


def solve(problem: LinearProblem) -> Solution:
    return SimplexSolver(problem).solve()


def render_step(step: Step, width=8) -> str:
    """Форматує симплекс-таблицю як моноширинний текст."""
    def cell(text):
        return str(text).rjust(width)

    head_c = cell("") + cell("C") + cell("-") + "".join(cell(fmt(c)) for c in step.costs)
    head_b = cell("Cб") + cell("Базис") + cell("A0") + "".join(cell(n) for n in step.names)
    line = "-" * len(head_b)
    out = [step.title, line, head_c, head_b, line]
    for i, row in enumerate(step.rows):
        cells = []
        for j, v in enumerate(row):
            text = fmt(v)
            if step.pivot and step.pivot == (i, j):
                text = f"[{text}]"
            cells.append(cell(text))
        out.append(cell(fmt(step.cb[i])) + cell(step.basis[i]) + cell(fmt(step.rhs[i])) + "".join(cells))
    out.append(line)
    out.append(cell("") + cell("Δ") + cell(fmt(step.delta0)) + "".join(cell(fmt(d)) for d in step.delta))
    out.append(line)
    return "\n".join(out)
