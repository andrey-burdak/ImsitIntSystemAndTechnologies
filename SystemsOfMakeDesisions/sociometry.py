#!/usr/bin/env python3
"""
Социометрический анализ группы по матрице выборов.

Вход: CSV-файл (разделитель , или ;).
  - первая строка: заголовок (первая ячейка любая, далее номера/имена — не обязательны);
  - каждая следующая строка: ФИО, затем N ячеек — выбор этого человека в отношении каждого.
  Значения ячеек: "+" или "1"  — положительный выбор,
                  "-" или "-1" — отрицательный выбор (отвержение),
                  пусто, "0", "x", "~" — нет выбора / диагональ.

Запуск:
  python sociometry.py matrix.csv
  python sociometry.py matrix.csv --plot sociogram.png   # картинка (нужны networkx, matplotlib)
  cat matrix.csv | python sociometry.py -                    # чтение из stdin
"""
import argparse
import csv
import io
import sys

POS = {"+", "1", "+1"}
NEG = {"-", "−", "–", "-1"}


def parse_cell(s):
    s = s.strip()
    if s in POS:
        return 1
    if s in NEG:
        return -1
    return 0


def read_matrix(path):
    text = sys.stdin.read() if path == "-" else open(path, encoding="utf-8-sig").read()
    dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;\t")
    rows = [r for r in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in r)]
    body = rows[1:]  # первая строка — заголовок
    names = [r[0].strip() for r in body]
    n = len(names)
    m = []
    for i, r in enumerate(body):
        cells = (r[1:] + [""] * n)[:n]
        row = [parse_cell(c) for c in cells]
        row[i] = 0  # себя не выбирают
        m.append(row)
    return names, m


def analyze(names, m):
    n = len(names)
    rp = [sum(1 for i in range(n) if m[i][j] == 1) for j in range(n)]
    rn = [sum(1 for i in range(n) if m[i][j] == -1) for j in range(n)]
    status = [(rp[j] - rn[j]) / (n - 1) for j in range(n)]
    mutual_pos = [(i, j) for i in range(n) for j in range(i + 1, n) if m[i][j] == 1 and m[j][i] == 1]
    mutual_neg = [(i, j) for i in range(n) for j in range(i + 1, n) if m[i][j] == -1 and m[j][i] == -1]
    conflicts = [(i, j) for i in range(n) for j in range(n) if m[i][j] == 1 and m[j][i] == -1]
    cohesion = len(mutual_pos) / (n * (n - 1) / 2)
    return rp, rn, status, mutual_pos, mutual_neg, conflicts, cohesion


def report(names, m):
    n = len(names)
    rp, rn, status, mpos, mneg, confl, coh = analyze(names, m)
    w = max(len(x) for x in names)

    print(f"{'№':>3}  {'ФИО':<{w}}  R+  R-  Статус")
    for j in sorted(range(n), key=lambda j: -status[j]):
        print(f"{j + 1:>3}  {names[j]:<{w}}  {rp[j]:>2}  {rn[j]:>2}  {status[j]:+.2f}")

    best = max(status)
    leaders = [j for j in range(n) if status[j] == best and best > 0]
    rejected = [j for j in range(n) if status[j] < 0]
    isolated = [j for j in range(n) if rp[j] == 0 and rn[j] == 0]
    unchosen = [j for j in range(n) if rp[j] == 0]

    # «Мост»: лидер с наибольшим числом взаимных выборов
    deg_mut = [sum(1 for a, b in mpos if j in (a, b)) for j in range(n)]

    nm = lambda js: ", ".join(names[j] for j in js) or "—"
    pair = lambda ps, sep: ", ".join(f"{names[a]} {sep} {names[b]}" for a, b in ps) or "—"

    print("\nЛидеры:", nm(leaders))
    print("Отвергаемые:", nm(rejected))
    print("Изолированные (нет ни одного выбора):", nm(isolated))
    print("Не получили ни одного «+»:", nm(unchosen))
    print("Взаимные симпатии:", pair(mpos, "↔"))
    print("Взаимные антипатии:", pair(mneg, "↔"))
    print("Односторонние конфликты (A выбрал B, B отверг A):", pair(confl, "→"))
    print(f"Индекс сплочённости: {coh:.2f}  (норма ≈ 0.6–0.7)")

    print("\nРекомендации ЛПР:")
    if leaders:
        # при равенстве — тот, кто ни с кем из лидеров не конфликтует и меньше отвергаем
        def leader_conflicts(j):
            return sum(1 for k in leaders if k != j and (m[j][k] == -1 or m[k][j] == -1))

        hub = max(leaders, key=lambda j: (deg_mut[j], -leader_conflicts(j), -rn[j]))
        print(f" • Руководитель проекта: {names[hub]} (лидер, взаимных связей: {deg_mut[hub]}).")
        for a in leaders:
            for b in leaders:
                if a < b and (m[a][b] == -1 or m[b][a] == -1):
                    print(f" • Лидеры {names[a]} и {names[b]} в конфликте — развести по разным подзадачам.")
    for j in unchosen:
        friends = [i for i in range(n) if m[j][i] == 1 and m[i][j] != -1]
        via = f" (в паре с тем, кого он выбрал: {nm(friends)})" if friends else ""
        print(f" • {names[j]}: включать в работу{via}, давать заметную роль.")
    for a, b in mneg + [(a, b) for a, b in confl]:
        print(f" • Не ставить в пару: {names[a]} и {names[b]}.")
    if coh < 0.3:
        print(" • Группа слабо сплочена — нужны командообразующие мероприятия.")
    return mpos


def plot(names, m, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import networkx as nx

    n = len(names)
    G = nx.DiGraph()
    G.add_nodes_from(range(n))
    for i in range(n):
        for j in range(n):
            if m[i][j]:
                G.add_edge(i, j, w=m[i][j])
    rp = [sum(1 for i in range(n) if m[i][j] == 1) for j in range(n)]
    layout = nx.circular_layout(G)
    plt.figure(figsize=(9, 9))
    sizes = [600 + 400 * r for r in rp]
    nx.draw_networkx_nodes(G, layout, node_size=sizes, node_color="#cfe3ff")
    nx.draw_networkx_labels(G, layout, {i: f"{i + 1}. {names[i]}" for i in range(n)}, font_size=9)
    posE = [(a, b) for a, b, d in G.edges(data=True) if d["w"] == 1]
    negE = [(a, b) for a, b, d in G.edges(data=True) if d["w"] == -1]
    nx.draw_networkx_edges(G, layout, posE, edge_color="green", arrows=True, arrowsize=18,
                           connectionstyle="arc3,rad=0.08", node_size=sizes)
    nx.draw_networkx_edges(G, layout, negE, edge_color="red", style="dashed", arrows=True,
                           arrowsize=18, connectionstyle="arc3,rad=0.08", node_size=sizes)
    plt.title("Социограмма: зелёные — выбор, красные пунктиром — отвержение")
    plt.axis("off")
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    print(f"\nСоциограмма сохранена: {path}")


def main():
    ap = argparse.ArgumentParser(description="Социометрический анализ")
    ap.add_argument("matrix", help="CSV с социоматрицей или '-' для stdin")
    ap.add_argument("--plot", metavar="PNG", help="сохранить социограмму в файл")
    args = ap.parse_args()
    names, m = read_matrix(args.matrix)
    report(names, m)
    if args.plot:
        plot(names, m, args.plot)


if __name__ == "__main__":
    main()
