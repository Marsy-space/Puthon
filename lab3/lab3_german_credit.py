
"""
Лабораторная работа 3. Обработка данных на языке Python.
Анализ набора данных "German Credit Data" (UCI Statlog).

Скрипт выполняет весь цикл работы и ничего не требует вручную:
  1. загрузка данных и назначение имён столбцов;
  2. обработка пропусков и дубликатов;
  3. описательная статистика и частоты категорий;
  4. кодирование категориальных признаков (ordinal + one-hot);
  5. корреляционная матрица, группировки и агрегация;
  6. графики (гистограммы, boxplot, тепловая карта, countplot, scatter, bar);
  7. база данных SQLite + разнообразные SQL-запросы;
  8. (дополнительно) базовая модель логистической регрессии;
  9. автоматическая сборка PDF-отчёта (report.pdf) со всеми разделами.

Используются только: pandas, numpy, matplotlib, seaborn, scikit-learn, sqlite3.

Запуск:   python lab3_german_credit.py
Результаты появятся в папке ./output  (figures/, german_credit.db, report.pdf, ...)
"""

import sqlite3
import textwrap
import urllib.request
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.backends.backend_pdf import PdfPages
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder, StandardScaler


DATA_URL = ("https://archive.ics.uci.edu/ml/machine-learning-databases/"
            "statlog/german/german.data")
LOCAL_FILE = Path("german.data")        
OUT_DIR = Path("output")
FIG_DIR = OUT_DIR / "figures"
DB_PATH = OUT_DIR / "german_credit.db"
REPORT_PATH = OUT_DIR / "report.pdf"
RANDOM_STATE = 42

FIG_DIR.mkdir(parents=True, exist_ok=True)
sns.set_theme(style="whitegrid")
plt.rcParams["font.family"] = "DejaVu Sans"  
REPORT_TEXT = []

REPORT_FIGS = []


def log(title, lines):
    """Печатает раздел в консоль и запоминает его для отчёта."""
    if isinstance(lines, str):
        lines = [lines]
    
    lines = [part for l in lines for part in str(l).split("\n")]
    print(f"\n=== {title} ===")
    print("\n".join(lines))
    REPORT_TEXT.append((title, lines))



COLUMNS = [
    "checking_status", "duration", "credit_history", "purpose",
    "credit_amount", "savings", "employment", "installment_rate",
    "personal_status", "other_debtors", "residence_since", "property",
    "age", "other_installment_plans", "housing", "existing_credits",
    "job", "people_liable", "telephone", "foreign_worker", "target",
]
NUMERIC = ["duration", "credit_amount", "installment_rate",
           "residence_since", "age", "existing_credits", "people_liable"]

LABELS = {
    "checking_status": {"A11": "< 0 DM", "A12": "0-200 DM",
                        "A13": ">= 200 DM", "A14": "нет счёта"},
    "credit_history": {"A30": "нет кредитов/все погашены",
                       "A31": "все в этом банке погашены",
                       "A32": "текущие погашаются в срок",
                       "A33": "были просрочки",
                       "A34": "критический счёт"},
    "purpose": {"A40": "новый авто", "A41": "подержанный авто",
                "A42": "мебель", "A43": "радио/ТВ", "A44": "бытовая техника",
                "A45": "ремонт", "A46": "образование", "A47": "отпуск",
                "A48": "переподготовка", "A49": "бизнес", "A410": "прочее"},
    "savings": {"A61": "< 100 DM", "A62": "100-500 DM", "A63": "500-1000 DM",
                "A64": ">= 1000 DM", "A65": "неизвестно/нет"},
    "employment": {"A71": "безработный", "A72": "< 1 года",
                   "A73": "1-4 года", "A74": "4-7 лет", "A75": ">= 7 лет"},
    "personal_status": {"A91": "муж., разведён", "A92": "жен., разв./замужем",
                        "A93": "муж., холост", "A94": "муж., женат/вдов.",
                        "A95": "жен., не замужем"},
    "other_debtors": {"A101": "нет", "A102": "созаёмщик", "A103": "поручитель"},
    "property": {"A121": "недвижимость", "A122": "страхование/сбережения",
                 "A123": "автомобиль/прочее", "A124": "нет имущества"},
    "other_installment_plans": {"A141": "банк", "A142": "магазины",
                                "A143": "нет"},
    "housing": {"A151": "аренда", "A152": "своё", "A153": "бесплатно"},
    "job": {"A171": "безработный/неквалиф. нерезидент",
            "A172": "неквалифицированный", "A173": "квалифицированный",
            "A174": "руководитель/высококвалифицир."},
    "telephone": {"A191": "нет", "A192": "есть"},
    "foreign_worker": {"A201": "да", "A202": "нет"},
}

ORDINAL_ORDER = {
    "checking_status": ["A14", "A11", "A12", "A13"],   
    "savings": ["A65", "A61", "A62", "A63", "A64"],
    "employment": ["A71", "A72", "A73", "A74", "A75"],
    "job": ["A171", "A172", "A173", "A174"],
}
CATEGORICAL = list(LABELS.keys())
NOMINAL = [c for c in CATEGORICAL if c not in ORDINAL_ORDER]


def load_data() -> pd.DataFrame:
    """Читает german.data локально или скачивает с сайта UCI."""
    if not LOCAL_FILE.exists():
        print(f"Скачиваю датасет: {DATA_URL}")
        urllib.request.urlretrieve(DATA_URL, LOCAL_FILE)
    
    return pd.read_csv(LOCAL_FILE, sep=r"\s+", header=None, names=COLUMNS,
                       na_values=["?", "NA", ""])


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Проверка качества данных, пропуски, дубликаты, целевая переменная."""
    lines = [f"Размер таблицы: {df.shape[0]} строк x {df.shape[1]} столбцов",
             "Типы данных: " + ", ".join(f"{k}={v}" for k, v in
                                         df.dtypes.astype(str).value_counts().items())]
    miss = df.isna().sum()
    lines.append(f"Пропущенных значений всего: {int(miss.sum())}")
    if miss.sum() > 0:
        lines.append("По столбцам: " + miss[miss > 0].to_string())
    
    for col in df.columns:
        if df[col].isna().any():
            fill = df[col].median() if col in NUMERIC else df[col].mode()[0]
            df[col] = df[col].fillna(fill)
    dups = int(df.duplicated().sum())
    lines.append(f"Полных дубликатов строк: {dups}")
    if dups:
        df = df.drop_duplicates().reset_index(drop=True)
    
    df["bad"] = (df["target"] == 2).astype(int)
    df["target_label"] = df["bad"].map({0: "Хороший", 1: "Плохой"})
    df["purpose_label"] = df["purpose"].map(LABELS["purpose"])
    lines.append("Целевая переменная: 1 (good) -> «Хороший», 2 (bad) -> «Плохой»; "
                 "создан бинарный признак bad (1 = плохой заёмщик).")
    lines.append(f"Доля плохих заёмщиков: {df['bad'].mean():.1%}")
    log("1. Загрузка и подготовка данных", lines)
    return df



def analyze(df: pd.DataFrame):
    desc = df[NUMERIC].describe().T
    desc["skew"] = df[NUMERIC].skew()
    desc["median"] = df[NUMERIC].median()
    cols = ["count", "mean", "median", "std", "min", "max", "skew"]
    lines = ["Описательные статистики числовых признаков:",
             desc[cols].round(2).to_string(), ""]
    sk = desc["skew"].abs().idxmax()
    lines.append(f"Наиболее скошенный признак: {sk} (skew = {desc.loc[sk, 'skew']:.2f}); "
                 "для credit_amount среднее заметно больше медианы -> "
                 "правосторонняя асимметрия, есть крупные кредиты-выбросы.")
    log("2.1 Числовые признаки", lines)

    lines = []
    for col in ["checking_status", "credit_history", "purpose", "savings",
                "employment", "housing", "job"]:
        freq = (df[col].map(LABELS[col]).value_counts(normalize=True) * 100).round(1)
        lines.append(f"[{col}] доля, %:")
        lines.extend("    " + l for l in freq.to_string().split("\n"))
    log("2.2 Частоты категориальных признаков", lines)


def encode(df: pd.DataFrame) -> pd.DataFrame:
    """Кодирует категории: ordinal для упорядоченных, one-hot для номинальных."""
    enc = df[NUMERIC + ["bad"]].copy()
    
    for col, order in ORDINAL_ORDER.items():
        enc[col + "_ord"] = df[col].map({v: i for i, v in enumerate(order)}).astype(int)
    
    ohe = OneHotEncoder(sparse_output=False, handle_unknown="ignore")
    arr = ohe.fit_transform(df[NOMINAL])
    ohe_df = pd.DataFrame(arr, columns=ohe.get_feature_names_out(NOMINAL),
                          index=df.index).astype(int)
    enc = pd.concat([enc, ohe_df], axis=1)
    lines = [f"Порядковое кодирование (ordinal): {', '.join(ORDINAL_ORDER)}",
             f"One-hot кодирование: {', '.join(NOMINAL)}",
             f"Итоговая числовая матрица: {enc.shape[0]} x {enc.shape[1]} признаков",
             "Порядковое кодирование сохраняет смысл «больше/меньше» (напр. размер "
             "сбережений), one-hot не навязывает порядок номинальным категориям."]
    log("3. Кодирование категориальных признаков", lines)
    return enc


def relationships(df: pd.DataFrame, enc: pd.DataFrame):
    num_cols = NUMERIC + ["bad"]
    corr = df[num_cols].corr()
    pairs = corr.abs().where(~np.eye(len(corr), dtype=bool)).stack()
    top = pairs.sort_values(ascending=False).drop_duplicates().head(3)
    lines = ["Наиболее сильные корреляции (по модулю):"]
    for (a, b), _ in top.items():
        lines.append(f"  {a} - {b}: r = {corr.loc[a, b]:.2f}")
    lines.append("Корреляция признаков с bad: " + ", ".join(
        f"{k}={v:.2f}" for k, v in corr["bad"].drop("bad").sort_values(
            key=abs, ascending=False).head(3).items()))
    lines.append("")
    
    by_target = df.groupby("target_label").agg(
        n=("bad", "size"), avg_amount=("credit_amount", "mean"),
        avg_duration=("duration", "mean"), avg_age=("age", "mean")).round(1)
    lines += ["Группировка по статусу заёмщика:", by_target.to_string(), ""]
    by_purpose = df.groupby("purpose_label").agg(
        n=("bad", "size"), avg_amount=("credit_amount", "mean"),
        avg_duration=("duration", "mean"), bad_share=("bad", "mean")
    ).round(2).sort_values("avg_amount", ascending=False)
    lines += ["Группировка по цели кредита:", by_purpose.to_string(), ""]
    by_check = df.assign(check=df["checking_status"].map(LABELS["checking_status"])) \
        .groupby("check")["bad"].mean().round(3).sort_values()
    lines += ["Доля плохих заёмщиков по состоянию текущего счёта:",
              by_check.to_string()]
    log("4. Взаимосвязи, группировки и агрегация", lines)
    return corr, by_check


def save_fig(fig, name, caption):
    path = FIG_DIR / f"{name}.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    REPORT_FIGS.append((path, caption))
    plt.close(fig)


def visualize(df: pd.DataFrame, corr: pd.DataFrame, by_check: pd.Series):
   
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))
    for ax, col in zip(axes.ravel(), ["duration", "credit_amount", "age",
                                      "installment_rate"]):
        sns.histplot(df[col], kde=(col != "installment_rate"), ax=ax,
                     bins=20 if col != "installment_rate" else 4, color="#4C72B0")
        ax.set_title(col)
    fig.suptitle("Гистограммы числовых признаков", y=1.02)
    fig.tight_layout()
    save_fig(fig, "01_histograms",
             "Рис. 1. Гистограммы. Выбраны для оценки формы распределения: "
             "credit_amount и duration скошены вправо, age - ближе к нормальному.")

    
    fig, axes = plt.subplots(1, 3, figsize=(13, 5))
    for ax, col in zip(axes, ["credit_amount", "duration", "age"]):
        sns.boxplot(data=df, x="target_label", y=col, hue="target_label",
                    palette={"Хороший": "#55A868", "Плохой": "#C44E52"},
                    legend=False, ax=ax)
        ax.set_xlabel("")
        ax.set_title(col)
    fig.suptitle("Boxplot по статусу заёмщика", y=1.02)
    fig.tight_layout()
    save_fig(fig, "02_boxplots",
             "Рис. 2. Boxplot. Выбран для сравнения медиан, разброса и выбросов "
             "между хорошими и плохими заёмщиками.")

    
    fig, ax = plt.subplots(figsize=(8, 6.5))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="coolwarm", center=0,
                square=True, linewidths=0.5, ax=ax)
    ax.set_title("Корреляционная матрица числовых признаков")
    save_fig(fig, "03_heatmap",
             "Рис. 3. Тепловая карта. Выбрана, чтобы одновременно увидеть все "
             "парные корреляции; заметна связь суммы кредита и срока.")

    
    order = df["purpose_label"].value_counts().index
    fig, ax = plt.subplots(figsize=(10, 5))
    sns.countplot(data=df, y="purpose_label", hue="target_label", order=order,
                  palette={"Хороший": "#55A868", "Плохой": "#C44E52"}, ax=ax)
    ax.set_xlabel("Количество заёмщиков")
    ax.set_ylabel("")
    ax.set_title("Цели кредита и статус заёмщика")
    save_fig(fig, "04_purpose_count",
             "Рис. 4. Столбчатая диаграмма частот. Подходит для категориального "
             "признака с множеством значений; горизонтальная ориентация - "
             "для читаемости длинных подписей.")

    
    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.barplot(x=by_check.index, y=by_check.values, hue=by_check.index,
                palette="rocket_r", legend=False, ax=ax)
    ax.set_ylabel("Доля плохих заёмщиков")
    ax.set_xlabel("Состояние текущего счёта")
    ax.set_title("Риск дефолта в зависимости от счёта")
    save_fig(fig, "05_risk_by_checking",
             "Рис. 5. Bar-chart доли. Нормирование по группам показывает риск "
             "независимо от размера группы.")

    
    fig, ax = plt.subplots(figsize=(8, 5.5))
    sns.scatterplot(data=df, x="duration", y="credit_amount", hue="target_label",
                    palette={"Хороший": "#55A868", "Плохой": "#C44E52"},
                    alpha=0.6, ax=ax)
    ax.set_title("Сумма кредита и срок")
    save_fig(fig, "06_scatter",
             "Рис. 6. Диаграмма рассеяния. Выбрана для проверки зависимости двух "
             "числовых признаков; цвет добавляет статус заёмщика.")

    log("5. Визуализация", [
        f"Построено графиков: {len(REPORT_FIGS)} (гистограммы, boxplot, heatmap, "
        "countplot, bar, scatter). Все файлы сохранены в output/figures/.",
        "Обоснование выбора типов графиков указано в подписях под рисунками."])

def database(df: pd.DataFrame):
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE credits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            checking_status TEXT, duration INTEGER, credit_history TEXT,
            purpose TEXT, purpose_label TEXT, credit_amount INTEGER,
            savings TEXT, employment TEXT, installment_rate INTEGER,
            personal_status TEXT, other_debtors TEXT, residence_since INTEGER,
            property TEXT, age INTEGER, other_installment_plans TEXT,
            housing TEXT, existing_credits INTEGER, job TEXT,
            people_liable INTEGER, telephone TEXT, foreign_worker TEXT,
            bad INTEGER CHECK (bad IN (0, 1))
        )""")
    cols = [c for c in df.columns if c not in ("target", "target_label")]
    placeholders = ",".join("?" * len(cols))
    rows = df[cols].astype(object).values.tolist()
    cur.executemany(f"INSERT INTO credits ({','.join(cols)}) VALUES ({placeholders})", rows)
    conn.commit()
    
    cur.execute("CREATE INDEX idx_purpose ON credits(purpose_label)")
    conn.commit()

    queries = [
        ("Выборка: 5 самых крупных кредитов",
         "SELECT id, purpose_label, credit_amount, duration, age, bad "
         "FROM credits ORDER BY credit_amount DESC LIMIT 5"),
        ("Фильтр: молодые (до 25 лет), кредит > 5000 DM",
         "SELECT id, age, credit_amount, duration, bad FROM credits "
         "WHERE age < 25 AND credit_amount > 5000 ORDER BY credit_amount DESC LIMIT 8"),
        ("Агрегат: средний кредит по целям",
         "SELECT purpose_label, COUNT(*) AS n, ROUND(AVG(credit_amount),0) AS avg_amount, "
         "ROUND(AVG(duration),1) AS avg_months FROM credits "
         "GROUP BY purpose_label ORDER BY avg_amount DESC"),
        ("Группировка + HAVING: цели с долей плохих > 35% и n >= 10",
         "SELECT purpose_label, COUNT(*) AS n, ROUND(AVG(bad),3) AS bad_share "
         "FROM credits GROUP BY purpose_label "
         "HAVING AVG(bad) > 0.35 AND COUNT(*) >= 10 ORDER BY bad_share DESC"),
        ("Агрегат: статистика по статусу заёмщика",
         "SELECT CASE bad WHEN 1 THEN 'Плохой' ELSE 'Хороший' END AS status, "
         "COUNT(*) AS n, ROUND(AVG(credit_amount),0) AS avg_amount, "
         "MIN(credit_amount) AS min_amount, MAX(credit_amount) AS max_amount "
         "FROM credits GROUP BY bad"),
        ("Возрастные группы (CASE) и доля плохих",
         "SELECT CASE WHEN age < 25 THEN '<25' WHEN age < 35 THEN '25-34' "
         "WHEN age < 50 THEN '35-49' ELSE '50+' END AS age_group, COUNT(*) AS n, "
         "ROUND(AVG(bad),3) AS bad_share, ROUND(AVG(credit_amount),0) AS avg_amount "
         "FROM credits GROUP BY age_group ORDER BY bad_share DESC"),
        ("Подзапрос: кредиты выше среднего по всей выборке (топ-5 целей)",
         "SELECT purpose_label, COUNT(*) AS n_above_avg FROM credits "
         "WHERE credit_amount > (SELECT AVG(credit_amount) FROM credits) "
         "GROUP BY purpose_label ORDER BY n_above_avg DESC LIMIT 5"),
    ]
    lines = [f"Создана БД {DB_PATH}, таблица credits, вставлено строк: "
             f"{cur.execute('SELECT COUNT(*) FROM credits').fetchone()[0]}", ""]
    for title, sql in queries:
        res = pd.read_sql_query(sql, conn)
        lines.append(f"-- {title}")
        lines.append(textwrap.fill(sql, 100, subsequent_indent="   "))
        lines.append(res.to_string(index=False))
        lines.append("")
    conn.close()
    log("6. Работа с базой данных SQLite", lines)



def baseline_model(enc: pd.DataFrame):
    X = enc.drop(columns="bad")
    y = enc["bad"]
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.25, stratify=y, random_state=RANDOM_STATE)
    scaler = StandardScaler().fit(X_tr)
    model = LogisticRegression(max_iter=2000, class_weight="balanced")
    model.fit(scaler.transform(X_tr), y_tr)
    proba = model.predict_proba(scaler.transform(X_te))[:, 1]
    pred = (proba >= 0.5).astype(int)
    coef = pd.Series(model.coef_[0], index=X.columns)
    top = coef.reindex(coef.abs().sort_values(ascending=False).index).head(6)
    lines = [f"Логистическая регрессия (train/test 75/25, стратификация).",
             f"Accuracy = {accuracy_score(y_te, pred):.3f}, "
             f"ROC-AUC = {roc_auc_score(y_te, proba):.3f}",
             "Признаки с наибольшим влиянием на вероятность «плохого» заёмщика:",
             top.round(3).to_string()]
    log("7. Дополнительно: базовая модель", lines)



def text_pages(pdf, title, lines, per_page=62, width=105):
    """Выводит текст на страницы A4 моноширинным шрифтом."""
    wrapped = []
    for l in lines:
        wrapped.extend(textwrap.wrap(l, width, subsequent_indent="   ",
                                     replace_whitespace=False) or [""])
    for i in range(0, len(wrapped), per_page):
        fig = plt.figure(figsize=(8.27, 11.69))
        head = title if i == 0 else f"{title} (продолжение)"
        fig.text(0.06, 0.96, head, fontsize=13, fontweight="bold", va="top")
        fig.text(0.06, 0.93, "\n".join(wrapped[i:i + per_page]), fontsize=6.8,
                 family="DejaVu Sans Mono", va="top")
        pdf.savefig(fig)
        plt.close(fig)


def build_report():
    with PdfPages(REPORT_PATH) as pdf:
        fig = plt.figure(figsize=(8.27, 11.69))
        fig.text(0.5, 0.65, "Лабораторная работа 3", ha="center", fontsize=22,
                 fontweight="bold")
        fig.text(0.5, 0.60, "Обработка данных на языке Python", ha="center", fontsize=15)
        fig.text(0.5, 0.55, "Анализ набора данных «German Credit Data»",
                 ha="center", fontsize=15)
        fig.text(0.5, 0.40, "Студент: ____________    Группа: ______", ha="center",
                 fontsize=11)
        pdf.savefig(fig)
        plt.close(fig)

        text_pages(pdf, "Цель и ход работы", [
            "Цель: закрепить навыки работы с наборами данных, описательной статистики, "
            "визуализации, обработки данных и взаимодействия с БД.",
            "",
            "Датасет: Statlog (German Credit Data), UCI, 1000 клиентов, 20 признаков "
            "(7 числовых, 13 категориальных) и целевая переменная (1 - хороший, "
            "2 - плохой заёмщик).",
            "",
            "Ход работы: загрузка и подготовка -> анализ -> кодирование -> "
            "корреляции и группировки -> графики -> SQLite -> модель -> выводы.",
            "Библиотеки: pandas, numpy, matplotlib, seaborn, scikit-learn, sqlite3."])
        for title, lines in REPORT_TEXT:
            text_pages(pdf, title, lines)
            if title.startswith("5."):
                for path, caption in REPORT_FIGS:
                    fig = plt.figure(figsize=(8.27, 11.69))
                    img = plt.imread(path)
                    ax = fig.add_axes([0.05, 0.25, 0.9, 0.65])
                    ax.imshow(img)
                    ax.axis("off")
                    fig.text(0.06, 0.2, "\n".join(textwrap.wrap(caption, 95)),
                             fontsize=9, va="top")
                    pdf.savefig(fig)
                    plt.close(fig)
        text_pages(pdf, "8. Выводы", [
            "1. Данные чистые: пропусков и дубликатов нет, 30% заёмщиков - «плохие» "
            "(дисбаланс классов 70/30).",
            "2. credit_amount и duration имеют правостороннюю асимметрию; у плохих "
            "заёмщиков кредиты в среднем крупнее и дольше (см. boxplot, группировки).",
            "3. Сильнее всего с суммой кредита связан срок (heatmap, scatter).",
            "4. Наиболее информативны состояние текущего счёта и срок/сумма кредита: "
            "риск выше при отрицательном/малом остатке на счёте.",
            "5. SQL-запросы подтверждают результаты pandas (средние по целям, доли "
            "плохих по возрастным группам).",
            "6. Простая логистическая регрессия даёт базовое качество; для "
            "улучшения можно подбирать порог и модели.",
            "",
            "Приложения: скрипт lab3_german_credit.py, графики output/figures/, "
            "база output/german_credit.db."])
    print(f"\nОтчёт сохранён: {REPORT_PATH}")



def main():
    df = prepare(load_data())
    analyze(df)
    enc = encode(df)
    corr, by_check = relationships(df, enc)
    visualize(df, corr, by_check)
    database(df)
    baseline_model(enc)
    build_report()


if __name__ == "__main__":
    main()
