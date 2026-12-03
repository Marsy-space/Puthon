"""
https://german-credit-data-q9ecas2dgp4b37jqwu4d4g.streamlit.app/

Веб-приложение к лабораторной работе 3 (German Credit Data).
Запуск локально:  streamlit run app.py
Использует модуль lab3_german_credit.py (весь анализ, графики, SQLite, PDF-отчёт).
"""
import sqlite3

import pandas as pd
import streamlit as st

import lab3_german_credit as lab

st.set_page_config(page_title="German Credit Data", page_icon="💳", layout="wide")


@st.cache_resource(show_spinner="Выполняю анализ данных, строю графики и базу...")
def run_pipeline():
    """Один раз запускает весь анализ и кэширует результаты."""
    lab.REPORT_TEXT.clear()
    lab.REPORT_FIGS.clear()
    df = lab.prepare(lab.load_data())
    lab.analyze(df)
    enc = lab.encode(df)
    corr, by_check = lab.relationships(df, enc)
    lab.visualize(df, corr, by_check)
    lab.database(df)
    lab.baseline_model(enc)
    lab.build_report()
    return df, enc, list(lab.REPORT_TEXT), list(lab.REPORT_FIGS)


df, enc, sections, figures = run_pipeline()

st.title("💳 Анализ набора данных German Credit Data")
st.caption("Лабораторная работа 3 · pandas, matplotlib, seaborn, scikit-learn, sqlite3")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Клиентов", len(df))
c2.metric("Признаков", len(lab.COLUMNS) - 1)
c3.metric("Доля «плохих»", f"{df['bad'].mean():.1%}")
c4.metric("Средний кредит, DM", f"{df['credit_amount'].mean():,.0f}".replace(",", " "))

tab_data, tab_text, tab_fig, tab_sql, tab_dl = st.tabs(
    ["📋 Данные", "📊 Анализ", "📈 Графики", "🗄️ SQL-консоль", "⬇️ Отчёт и файлы"])


with tab_data:
    purposes = st.multiselect("Цель кредита", sorted(df["purpose_label"].unique()))
    age_min, age_max = int(df["age"].min()), int(df["age"].max())
    ages = st.slider("Возраст", age_min, age_max, (age_min, age_max))
    status = st.radio("Статус заёмщика", ["Все", "Хороший", "Плохой"], horizontal=True)
    view = df[df["age"].between(*ages)]
    if purposes:
        view = view[view["purpose_label"].isin(purposes)]
    if status != "Все":
        view = view[view["target_label"] == status]
    st.write(f"Найдено строк: **{len(view)}**")
    st.dataframe(view.drop(columns=["target", "bad"]), use_container_width=True)


with tab_text:
    for title, lines in sections:
        with st.expander(title, expanded=title.startswith("2.1")):
            st.code("\n".join(lines), language=None)


with tab_fig:
    for path, caption in figures:
        st.image(str(path), caption=caption, use_container_width=True)


with tab_sql:
    st.markdown("Таблица **credits**. Разрешены только запросы `SELECT`.")
    example = ("SELECT purpose_label, COUNT(*) AS n, ROUND(AVG(credit_amount),0) AS avg_amount\n"
               "FROM credits GROUP BY purpose_label ORDER BY avg_amount DESC")
    sql = st.text_area("SQL-запрос", example, height=130)
    if st.button("Выполнить"):
        if not sql.strip().lower().startswith("select") or ";" in sql.strip().rstrip(";"):
            st.error("Разрешён один запрос SELECT.")
        else:
            try:
               
                conn = sqlite3.connect(f"file:{lab.DB_PATH.resolve()}?mode=ro", uri=True)
                st.dataframe(pd.read_sql_query(sql, conn), use_container_width=True)
                conn.close()
            except Exception as exc: 
                st.error(f"Ошибка запроса: {exc}")


with tab_dl:
    st.download_button("📄 Скачать PDF-отчёт", lab.REPORT_PATH.read_bytes(),
                       "report.pdf", "application/pdf")
    st.download_button("🗄️ Скачать базу SQLite", lab.DB_PATH.read_bytes(),
                       "german_credit.db", "application/octet-stream")
    st.download_button("📑 Скачать данные (CSV)", df.to_csv(index=False).encode("utf-8"),
                       "german_credit_clean.csv", "text/csv")
