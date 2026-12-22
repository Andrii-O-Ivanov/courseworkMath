"""Графічний інтерфейс програми (Tkinter)."""

import tkinter as tk
from tkinter import ttk, filedialog

from fraction_utils import to_fraction, fmt, fmt_decimal
from model import MechanismTask, solve_task, variant_task, ROMAN, LETTERS
from simplex import render_step, INFEASIBLE

FONT = ("Segoe UI", 10)
MONO = ("Consolas", 10)
ERROR_BG = "#ffd6d6"


class EntryGrid(ttk.Frame):
    """Таблиця полів введення з підписами рядків і стовпців."""

    def __init__(self, master, rows, cols, row_labels, col_labels, width=7):
        super().__init__(master)
        self.entries = []
        for j, text in enumerate(col_labels):
            ttk.Label(self, text=text, anchor="center").grid(row=0, column=j + 1, padx=2)
        for i in range(rows):
            ttk.Label(self, text=row_labels[i], width=4, anchor="e").grid(row=i + 1, column=0, padx=(0, 4))
            line = []
            for j in range(cols):
                e = tk.Entry(self, width=width, justify="center", font=FONT, relief="solid", bd=1)
                e.grid(row=i + 1, column=j + 1, padx=2, pady=2)
                line.append(e)
            self.entries.append(line)

    def values(self, allow_empty=False):
        result, errors = [], []
        for line in self.entries:
            row = []
            for e in line:
                e.configure(bg="white")
                text = e.get().strip()
                if not text and allow_empty:
                    row.append(to_fraction(0))
                    continue
                try:
                    value = to_fraction(text)
                    if value < 0:
                        raise ValueError
                    row.append(value)
                except (ValueError, ZeroDivisionError):
                    e.configure(bg=ERROR_BG)
                    errors.append(e)
                    row.append(None)
            result.append(row)
        return result, errors

    def fill(self, data):
        for line, values in zip(self.entries, data):
            for e, v in zip(line, values):
                e.delete(0, tk.END)
                e.insert(0, fmt(v))
                e.configure(bg="white")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Оптимальне завантаження механізмів — симплекс-метод")
        self.geometry("1560x900")
        self.minsize(1100, 650)
        self.option_add("*Font", FONT)
        style = ttk.Style(self)
        style.theme_use("vista" if "vista" in style.theme_names() else "clam")
        style.configure("Title.TLabel", font=("Segoe UI", 11, "bold"))
        style.configure("Result.TLabel", font=("Segoe UI", 11))
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"))
        self.report_text = ""
        self._build_layout()
        self.create_tables()

    # ------------------------------------------------------------------
    # Побудова інтерфейсу
    # ------------------------------------------------------------------
    def _build_layout(self):
        left = ttk.Frame(self, padding=10)
        left.pack(side="left", fill="y")
        right = ttk.Frame(self, padding=(0, 10, 10, 10))
        right.pack(side="left", fill="both", expand=True)

        size = ttk.LabelFrame(left, text="Розмірність задачі", padding=8)
        size.pack(fill="x")
        ttk.Label(size, text="Кількість механізмів:").grid(row=0, column=0, sticky="w")
        self.m_var = tk.IntVar(value=3)
        ttk.Spinbox(size, from_=1, to=10, width=5, textvariable=self.m_var).grid(row=0, column=1, padx=6)
        ttk.Label(size, text="Кількість видів робіт:").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.n_var = tk.IntVar(value=3)
        ttk.Spinbox(size, from_=1, to=10, width=5, textvariable=self.n_var).grid(row=1, column=1, padx=6, pady=(4, 0))
        buttons = ttk.Frame(size)
        buttons.grid(row=2, column=0, columnspan=2, pady=(8, 0), sticky="w")
        ttk.Button(buttons, text="Створити таблиці", command=self.create_tables).pack(side="left")
        ttk.Button(buttons, text="Дані варіанту", command=self.load_variant).pack(side="left", padx=6)

        actions = ttk.Frame(left)
        actions.pack(fill="x", pady=(10, 0))
        ttk.Button(actions, text="Розв'язати", style="Accent.TButton", command=self.solve).pack(side="left")
        ttk.Button(actions, text="Очистити", command=self.clear).pack(side="left", padx=6)
        ttk.Button(actions, text="Зберегти звіт", command=self.save_report).pack(side="left")

        self.data_frame = ttk.LabelFrame(left, text="Вихідні дані", padding=8)
        self.data_frame.pack(fill="x", pady=10)

        self.status = tk.Label(left, text="", fg="#b00020", justify="left", wraplength=430, anchor="w", font=FONT)
        self.status.pack(fill="x", pady=(10, 0))

        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)
        self.model_text = self._text_tab("Математична модель")
        self.steps_text = self._text_tab("Симплекс-таблиці")
        self._build_result_tab()

    def _text_tab(self, title):
        frame = ttk.Frame(self.tabs)
        text = tk.Text(frame, font=MONO, wrap="none", relief="flat", padx=10, pady=8)
        sy = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        sx = ttk.Scrollbar(frame, orient="horizontal", command=text.xview)
        text.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        text.tag_configure("title", font=("Consolas", 11, "bold"), foreground="#1f4e79")
        text.tag_configure("note", foreground="#2e7d32")
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        text.pack(fill="both", expand=True)
        self.tabs.add(frame, text=title)
        return text

    def _build_result_tab(self):
        frame = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(frame, text="Результат")
        ttk.Label(frame, text="План завантаження механізмів, год (обсяг робіт, м³)",
                  style="Title.TLabel").pack(anchor="w")
        self.plan_tree = ttk.Treeview(frame, show="headings", height=8)
        self.plan_tree.pack(fill="x", pady=(6, 12))
        self.summary = ttk.Label(frame, text="", style="Result.TLabel", justify="left")
        self.summary.pack(anchor="w")

    def create_tables(self):
        try:
            m, n = int(self.m_var.get()), int(self.n_var.get())
            if not (1 <= m <= 10 and 1 <= n <= 10):
                raise ValueError
        except (ValueError, tk.TclError):
            self.show_error("Кількість механізмів і видів робіт має бути цілим числом від 1 до 10.")
            return
        for child in self.data_frame.winfo_children():
            child.destroy()
        rows = ROMAN[:m]
        cols = list(LETTERS[:n])
        ttk.Label(self.data_frame, text="Продуктивність механізмів, м³/год").pack(anchor="w")
        self.prod_grid = EntryGrid(self.data_frame, m, n, rows, cols)
        self.prod_grid.pack(anchor="w", pady=(2, 8))
        ttk.Label(self.data_frame, text="Питома вартість роботи, грн/год").pack(anchor="w")
        self.cost_grid = EntryGrid(self.data_frame, m, n, rows, cols)
        self.cost_grid.pack(anchor="w", pady=(2, 8))
        ttk.Label(self.data_frame, text="Ресурс робочого часу, год").pack(anchor="w")
        self.time_grid = EntryGrid(self.data_frame, 1, m, ["T"], rows)
        self.time_grid.pack(anchor="w", pady=(2, 8))
        ttk.Label(self.data_frame, text="Мінімальний обсяг робіт, м³ (необов'язково)").pack(anchor="w")
        self.volume_grid = EntryGrid(self.data_frame, 1, n, ["V"], cols)
        self.volume_grid.pack(anchor="w", pady=(2, 8))
        budget_row = ttk.Frame(self.data_frame)
        budget_row.pack(anchor="w")
        ttk.Label(budget_row, text="Граничні витрати, грн (необов'язково):").pack(side="left")
        self.budget_entry = tk.Entry(budget_row, width=10, justify="center", font=FONT, relief="solid", bd=1)
        self.budget_entry.pack(side="left", padx=6)
        self.show_error("")

    def load_variant(self):
        task = variant_task()
        self.m_var.set(task.m)
        self.n_var.set(task.n)
        self.create_tables()
        self.prod_grid.fill(task.productivity)
        self.cost_grid.fill(task.cost)
        self.time_grid.fill([task.time])

    def clear(self):
        self.create_tables()
        for widget in (self.model_text, self.steps_text):
            widget.delete("1.0", tk.END)
        self.plan_tree.delete(*self.plan_tree.get_children())
        self.summary.configure(text="")
        self.report_text = ""

    def show_error(self, message):
        self.status.configure(text=message)

    # ------------------------------------------------------------------
    # Розв'язання та виведення результатів
    # ------------------------------------------------------------------
    def read_task(self):
        prod, e1 = self.prod_grid.values()
        cost, e2 = self.cost_grid.values()
        time, e3 = self.time_grid.values()
        volume, e4 = self.volume_grid.values(allow_empty=True)
        budget, e5 = None, []
        self.budget_entry.configure(bg="white")
        if self.budget_entry.get().strip():
            try:
                budget = to_fraction(self.budget_entry.get())
                if budget < 0:
                    raise ValueError
            except (ValueError, ZeroDivisionError):
                self.budget_entry.configure(bg=ERROR_BG)
                e5 = [self.budget_entry]
        if e1 or e2 or e3 or e4 or e5:
            raise ValueError("Некоректні дані у виділених полях. Введіть невід'ємні числа "
                             "(допускаються десяткові дроби та дроби виду 3/4).")
        return MechanismTask(prod, cost, time[0], volume[0], budget)

    def solve(self):
        try:
            task = self.read_task()
        except ValueError as error:
            self.show_error(str(error))
            return
        self.show_error("")
        plan, solution = solve_task(task)

        self.model_text.delete("1.0", tk.END)
        self.model_text.insert(tk.END, "Математична модель задачі\n\n", "title")
        self.model_text.insert(tk.END, task.model_text())

        self.steps_text.delete("1.0", tk.END)
        report = [task.model_text(), ""]
        for step in solution.steps:
            table = render_step(step, width=7)
            self.steps_text.insert(tk.END, table + "\n")
            self.steps_text.insert(tk.END, "\n".join(step.calculations) + "\n")
            self.steps_text.insert(tk.END, step.note + "\n\n", "note")
            report += [table, *step.calculations, step.note, ""]

        self.plan_tree.delete(*self.plan_tree.get_children())
        if plan is None:
            self.summary.configure(text=solution.message)
            self.show_error(solution.message if solution.status == INFEASIBLE else "")
            self.report_text = "\n".join(report + [solution.message])
            self.tabs.select(2)
            return

        columns = ["mech"] + [f"w{j}" for j in range(task.n)] + ["idle"]
        self.plan_tree.configure(columns=columns)
        self.plan_tree.heading("mech", text="Механізм")
        self.plan_tree.column("mech", width=90, anchor="center")
        for j in range(task.n):
            self.plan_tree.heading(f"w{j}", text=f"Робота {task.works[j]}")
            self.plan_tree.column(f"w{j}", width=130, anchor="center")
        self.plan_tree.heading("idle", text="Невикористаний час")
        self.plan_tree.column("idle", width=150, anchor="center")
        for i in range(task.m):
            cells = [f"{fmt_decimal(plan.hours[i][j])} ({fmt_decimal(plan.volume[i][j])})" for j in range(task.n)]
            self.plan_tree.insert("", tk.END, values=[task.mechanisms[i], *cells, fmt_decimal(plan.idle[i])])
        totals = [fmt_decimal(sum(plan.volume[i][j] for i in range(task.m))) for j in range(task.n)]
        self.plan_tree.insert("", tk.END, values=["Разом, м³", *totals, ""])

        duals = "\n  ".join(f"y{i + 1} = {fmt_decimal(y)}  ({label})"
                             for i, (y, label) in enumerate(zip(plan.dual_prices, task.constraint_labels)))
        summary = (f"Максимальний сумарний обсяг робіт: F max = {fmt_decimal(plan.total_volume)} м³\n"
                   f"Вартість виконання робіт за оптимальним планом: {fmt_decimal(plan.total_cost)} грн\n"
                   f"Кількість симплекс-таблиць: {len(solution.steps)}\n\n"
                   f"Двоїсті оцінки обмежень (зміна F max при збільшенні правої частини на одиницю):\n  {duals}")
        self.summary.configure(text=summary)
        lines = []
        for i in range(task.m):
            for j in range(task.n):
                if plan.hours[i][j] > 0:
                    lines.append(f"Механізм {task.mechanisms[i]} — робота {task.works[j]}: "
                                 f"{fmt_decimal(plan.hours[i][j])} год, {fmt_decimal(plan.volume[i][j])} м³")
        self.report_text = "\n".join(report + ["Оптимальний план:", *lines, "", summary])
        self.tabs.select(2)

    def save_report(self):
        if not self.report_text:
            self.show_error("Спочатку розв'яжіть задачу.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Текстовий файл", "*.txt")],
                                            initialfile="звіт_розв'язання.txt")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.report_text)
            self.status.configure(text=f"Звіт збережено: {path}", fg="#2e7d32")
            self.after(4000, lambda: self.status.configure(text="", fg="#b00020"))
