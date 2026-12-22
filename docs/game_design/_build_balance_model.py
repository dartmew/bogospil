"""Баланс-модель power = DPS x HPS (Башня Сокровенных Небес): 3 билда + броня/пробивание + честный hit.
Запуск: python _build_balance_model.py"""

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

wb = Workbook()
ws = wb.active
ws.title = "Модель"

ws["A1"] = "Баланс-модель: power = DPS × HPS  (Башня Сокровенных Небес)"
ws["A1"].font = Font(bold=True, size=14)
ws["A2"] = "Урон монстра/Хранителя — за попытку (до учёта шанса попадания)."
ws["A2"].font = Font(italic=True, size=9, color="808080")

# Крит считается из Удачи: crit_expected = 1 + (0.05 + Удача*0.01) * (крит_множитель - 1).
params = [
    ("Параметры (меняй жёлтые ячейки B)", None),          # r3
    ("рост HP монстра / этаж (hp_rate)", 0.15),           # r4  B4
    ("рост урона монстра / этаж (dmg_rate)", 0.12),       # r5  B5
    ("база HP монстра", 30),                              # r6  B6
    ("база урона монстра", 5.5),                          # r7  B7
    ("Хранитель: множитель HP", 2),                       # r8  B8
    ("Хранитель: множитель урона", 1.0),                  # r9  B9
    ("Хранитель: множитель брони", 1.0),                  # r10 B10
    ("базовый стат (все 6)", 5),                          # r11 B11
    ("Сила / этаж (сбалансир.)", 0.5),                    # r12 B12
    ("Выносливость / этаж (сбалансир.)", 0.5),            # r13 B13
    ("урон оружия / этаж (шмот)", 1.0),                   # r14 B14
    ("броня игрока / этаж (шмот)", 2.0),                  # r15 B15
    ("пробивание игрока / этаж (оружие)", 1.0),           # r16 B16
    ("Точность игрока / этаж (шмот)", 0.1),               # r17 B17
    ("Ловкость игрока / этаж (шмот)", 0.1),               # r18 B18
    ("броня монстра: база", 2),                           # r19 B19
    ("броня монстра: рост / этаж", 1.5),                  # r20 B20
    ("статы монстра: рост / этаж", 0.1),                  # r21 B21
    ("пробивание монстра", 0),                            # r22 B22
    ("Удача игрока: база", 5),                            # r23 B23
    ("крит-множитель", 1.5),                              # r24 B24
    ("Сила / этаж (билд в урон)", 1.0),                   # r25 B25
    ("Выносливость / этаж (билд в урон)", 0.0),           # r26 B26
    ("Сила / этаж (билд в танка)", 0.0),                  # r27 B27
    ("Выносливость / этаж (билд в танка)", 1.0),          # r28 B28
]
r = 3
for name, val in params:
    ws.cell(row=r, column=1, value=name)
    if val is not None:
        ws.cell(row=r, column=2, value=val).fill = PatternFill("solid", fgColor="FFF2CC")
    r += 1

r += 1
ws.cell(row=r, column=1, value="Целевые отношения (power врага / power игрока)").font = Font(bold=True)
for name, band in [
    ("монстр обычный", "0.15–0.25"),
    ("Хранитель vs голый игрок (стена)", "2.0–2.5"),
    ("Хранитель vs средний шмот (2–3 попытки)", "1.3–1.7"),
]:
    r += 1
    ws.cell(row=r, column=1, value=name)
    ws.cell(row=r, column=2, value=band)

headers = ["Этаж", "Сила", "Выносл", "HP игр", "Оружие", "Атака", "Точн. игр", "Ловк. игр",
           "Броня игр", "Проб. игр", "HP монстра", "Урон монстра", "Броня монстра", "Статы монстра",
           "Мит-фактор", "hit-ratio", "Отн. монстр",
           "HP Хран.", "Урон Хран.", "Броня Хран.", "Мит-фактор Хран.", "hit-ratio Хран.", "Отн. Хранитель"]

floors = [1, 2, 3, 4, 5, 6, 8, 9, 10, 12, 14, 15, 18, 20]


def emit_table(start_row, str_ref, vit_ref, label):
    """Записывает одну таблицу билда, возвращает строку после неё."""
    ws.cell(row=start_row, column=1, value=label).font = Font(bold=True, color="7C3AED", size=11)
    hdr = start_row + 1
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=hdr, column=c, value=h)
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDEBF7")
        cell.alignment = Alignment(horizontal="center")
    first = hdr + 1
    for i, F in enumerate(floors):
        row = first + i
        ws.cell(row=row, column=1, value=F)
        ws.cell(row=row, column=2, value=f"=$B$11+{str_ref}*(A{row}-1)")     # Сила
        ws.cell(row=row, column=3, value=f"=$B$11+{vit_ref}*(A{row}-1)")     # Выносл
        ws.cell(row=row, column=4, value=f"=20+5*C{row}")                    # HP игр
        ws.cell(row=row, column=5, value=f"=$B$14*(A{row}-1)")               # Оружие
        ws.cell(row=row, column=6, value=f"=2*B{row}+E{row}")                # Атака
        ws.cell(row=row, column=7, value=f"=$B$11+$B$17*(A{row}-1)")         # Точность игр
        ws.cell(row=row, column=8, value=f"=$B$11+$B$18*(A{row}-1)")         # Ловкость игр
        ws.cell(row=row, column=9, value=f"=$B$15*(A{row}-1)")               # Броня игр
        ws.cell(row=row, column=10, value=f"=$B$16*(A{row}-1)")              # Пробивание игр
        ws.cell(row=row, column=11, value=f"=$B$6*(1+$B$4*A{row})")          # HP монстра
        ws.cell(row=row, column=12, value=f"=$B$7*(1+$B$5*A{row})")          # Урон монстра
        ws.cell(row=row, column=13, value=f"=$B$19+$B$20*A{row}")            # Броня монстра
        ws.cell(row=row, column=14, value=f"=$B$11+$B$21*A{row}")            # Статы монстра
        ws.cell(row=row, column=15, value=(                                 # Мит-фактор (монстр)
            f"=((1-MAX(0,I{row}-$B$22)/(MAX(0,I{row}-$B$22)+100))"
            f"/(1-MAX(0,M{row}-J{row})/(MAX(0,M{row}-J{row})+100)))"))
        ws.cell(row=row, column=16, value=(                                 # hit-ratio (монстр)
            f"=(MAX(0.3,MIN(0.95,0.75+(N{row}-H{row})*0.02))"
            f"/MAX(0.3,MIN(0.95,0.75+(G{row}-N{row})*0.02)))"))
        ws.cell(row=row, column=17, value=f"=(L{row}/(F{row}*(1+(0.05+$B$23*0.01)*($B$24-1))))*O{row}*P{row}*(K{row}/D{row})")
        ws.cell(row=row, column=18, value=f"=K{row}*$B$8")                  # HP Хран.
        ws.cell(row=row, column=19, value=f"=L{row}*$B$9")                  # Урон Хран.
        ws.cell(row=row, column=20, value=f"=M{row}*$B$10")                 # Броня Хран.
        ws.cell(row=row, column=21, value=(                                 # Мит-фактор (Хранитель)
            f"=((1-MAX(0,I{row}-$B$22)/(MAX(0,I{row}-$B$22)+100))"
            f"/(1-MAX(0,T{row}-J{row})/(MAX(0,T{row}-J{row})+100)))"))
        ws.cell(row=row, column=22, value=(                                 # hit-ratio (Хранитель)
            f"=(MAX(0.3,MIN(0.95,0.75+(N{row}*1.3-H{row})*0.02))"
            f"/MAX(0.3,MIN(0.95,0.75+(G{row}-N{row}*1.3)*0.02)))"))
        ws.cell(row=row, column=23, value=f"=(S{row}/(F{row}*(1+(0.05+$B$23*0.01)*($B$24-1))))*U{row}*V{row}*(R{row}/D{row})")
    for i in range(len(floors)):
        row = first + i
        for c in (2, 3, 5, 6, 7, 8, 9, 10, 12, 13, 14, 19, 20):
            ws.cell(row=row, column=c).number_format = "0.0"
        for c in (11, 18):
            ws.cell(row=row, column=c).number_format = "0"
        for c in (15, 16, 17, 21, 22, 23):
            ws.cell(row=row, column=c).number_format = "0.000"
    return first + len(floors) + 1  # +1 = пустая строка-разделитель


next_row = r + 2
next_row = emit_table(next_row, "$B$12", "$B$13", "Сбалансированный билд (Сила +0.5, Выносливость +0.5)")
next_row = emit_table(next_row, "$B$25", "$B$26", "Билд в урон (Сила +1.0, Выносливость +0.0)")
emit_table(next_row, "$B$27", "$B$28", "Билд в танка (Сила +0.0, Выносливость +1.0)")

widths = {"A": 6, "B": 6, "C": 7, "D": 7, "E": 7, "F": 7, "G": 8, "H": 8, "I": 8, "J": 8,
          "K": 9, "L": 10, "M": 11, "N": 11, "O": 10, "P": 9, "Q": 10,
          "R": 9, "S": 10, "T": 11, "U": 13, "V": 12, "W": 12}
for col, w in widths.items():
    ws.column_dimensions[col].width = w

# ===== Экономика (faucet/sink, золото) =====
we = wb.create_sheet("Экономика")
we["A1"] = "Экономика: faucet/sink (золото)"
we["A1"].font = Font(bold=True, size=14)
we["A2"] = "Целевой ratio (доход/сток) ≈ 1.1–1.3× — лёгкий профицит на накопления."
we["A2"].font = Font(italic=True, size=9, color="808080")

eparams = [
    ("Параметры экономики (меняй жёлтые B)", None),
    ("доход за монстра: база", 8),           # B4
    ("доход за монстра: рост / этаж", 1),    # B5
    ("еда: цена", 15),                       # B6
    ("еда: сытость", 25),                    # B7
    ("зелье: цена (лечит 100% HP)", 15),     # B8
    ("зелья на бой (≈40% HP/бой)", 0.4),     # B9
    ("сон: цена за 1 травму", 40),           # B10
    ("вероятность смерти / бой", 0.03),      # B11
]
r = 3
for name, val in eparams:
    we.cell(row=r, column=1, value=name)
    if val is not None:
        we.cell(row=r, column=2, value=val).fill = PatternFill("solid", fgColor="FFF2CC")
    r += 1

r += 1
we.cell(row=r, column=1, value="Поток золота по этажам (за бой)").font = Font(bold=True)
hdr = r + 1
eheaders = ["Этаж", "Доход/бой", "Еда/бой", "Зелье/бой", "Сон/бой", "Сток/бой", "ratio", "Профицит/бой"]
for c, h in enumerate(eheaders, start=1):
    cell = we.cell(row=hdr, column=c, value=h)
    cell.font = Font(bold=True)
    cell.fill = PatternFill("solid", fgColor="DDEBF7")
    cell.alignment = Alignment(horizontal="center")

for i, F in enumerate([1, 5, 10, 15, 20]):
    row = hdr + 1 + i
    we.cell(row=row, column=1, value=F)
    we.cell(row=row, column=2, value=f"=$B$4+$B$5*A{row}")          # доход
    we.cell(row=row, column=3, value=f"=$B$6/$B$7")                # еда
    we.cell(row=row, column=4, value=f"=$B$8*$B$9")                # зелье
    we.cell(row=row, column=5, value=f"=$B$10*$B$11")              # сон
    we.cell(row=row, column=6, value=f"=C{row}+D{row}+E{row}")     # сток
    we.cell(row=row, column=7, value=f"=B{row}/F{row}")            # ratio
    we.cell(row=row, column=8, value=f"=B{row}-F{row}")            # профицит
for i in range(5):
    row = hdr + 1 + i
    we.cell(row=row, column=2).number_format = "0.0"
    for c in (3, 4, 5, 6, 8):
        we.cell(row=row, column=c).number_format = "0.0"
    we.cell(row=row, column=7).number_format = "0.00"

r = hdr + 7
we.cell(row=r, column=1, value="Накопление (боёв на покупку)").font = Font(bold=True)
for j, (name, price) in enumerate([("Рюкзак (50 зол.)", 50), ("Слот навыка (100 зол.)", 100), ("Класс (200 зол.)", 200)]):
    rr = r + 1 + j
    we.cell(row=rr, column=1, value=name)
    we.cell(row=rr, column=2, value=f"={price}/(B{hdr+1}-F{hdr+1})")  # цена / профицит на этаже 1
    we.cell(row=rr, column=2).number_format = "0"
    we.cell(row=rr, column=3, value="боёв (на этаже 1)")

for col, w in {"A": 26, "B": 12, "C": 10, "D": 10, "E": 10, "F": 10, "G": 8, "H": 12}.items():
    we.column_dimensions[col].width = w

wb.save("02-Баланс-модель.xlsx")
print("saved 02-Баланс-модель.xlsx")
