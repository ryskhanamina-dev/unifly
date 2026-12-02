import pandas as pd
import streamlit as st
import time

MODELS = ["gemini-3.8-flash", "gemini-3.5-flash"]


def ask_gemini(client, prompt):
    last_error = None
    for model in MODELS:
        for attempt in range(3):
            try:
                return client.models.generate_content(model=model, contents=prompt).text
            except Exception as e:
                last_error = e
                msg = str(e)
                if "503" in msg or "429" in msg or "UNAVAILABLE" in msg:
                    time.sleep(2 * (attempt + 1))
                    continue
                break  # басқа қате (мысалы, 404): келесі модельге өту
    raise last_error
from google import genai

st.set_page_config(page_title="Unifly", page_icon="🎓", layout="wide")
st.title("🎓 Unifly")
st.caption("Түркиядағы архитектура магистратурасын таңдауға көмектесетін сервис")

@st.cache_data
def load_data():
    df = pd.read_csv("university.csv")
    for col in ["tuition_usd_year", "living_usd_month", "min_gpa"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["total_usd_year"] = df["tuition_usd_year"] + df["living_usd_month"] * 12
    return df

df = load_data()

# --- Сүзгілер ---
st.sidebar.header("Сіздің талаптарыңыз")
budget = st.sidebar.number_input("Жылдық бюджет (USD, оқу + тұру)", 0, 100000, 10000, step=500)
cities = st.sidebar.multiselect("Қала", sorted(df["city"].dropna().unique()))
langs = st.sidebar.multiselect("Оқыту тілі", sorted(df["language"].dropna().unique()))
thesis = st.sidebar.multiselect("Тезис түрі", sorted(df["thesis"].dropna().unique()))
no_portfolio = st.sidebar.checkbox("Портфолиосыз бағдарламалар ғана")

found = df.copy()
# бағасы белгісіз бағдарламалар да қалады
found = found[(found["total_usd_year"] <= budget) | (found["total_usd_year"].isna())]
if cities:
    found = found[found["city"].isin(cities)]
if langs:
    found = found[found["language"].isin(langs)]
if thesis:
    found = found[found["thesis"].isin(thesis)]
if no_portfolio:
    found = found[found["portfolio_required"].astype(str).str.lower().isin(["жоқ", "no"])]

found = found.sort_values("total_usd_year")

st.subheader(f"Сәйкес келетін бағдарламалар: {len(found)}")
if found.empty:
    st.warning("Сәйкес бағдарлама табылмады. Бюджетті көбейтіп немесе сүзгілерді азайтып көріңіз.")
    st.stop()

show_cols = ["university", "program", "city", "language",
             "tuition_usd_year", "living_usd_month", "total_usd_year"]
st.dataframe(found[show_cols], use_container_width=True, hide_index=True)

# --- Салыстыру ---
st.subheader("Салыстыру (2–3 бағдарлама таңдаңыз)")
found["label"] = found["university"] + " — " + found["program"]
chosen = st.multiselect("Бағдарламалар", found["label"].tolist(), max_selections=3)

if chosen:
    sel = found[found["label"].isin(chosen)].set_index("label")
    cmp_cols = ["city", "language", "thesis", "tuition_usd_year", "living_usd_month",
                "total_usd_year", "scholarship", "deadline", "portfolio_required", "min_gpa"]
    st.table(sel[cmp_cols].T.fillna("—"))

    # --- Чек-лист ---
    st.subheader("✅ Құжаттар чек-листі")
    for label, row in sel.iterrows():
        st.markdown(f"**{label}** (дедлайн: {row['deadline']})")
        docs = [d.strip() for d in str(row["documents"]).split(";") if d.strip() and d.strip() != "nan"]
        for d in docs:
            st.checkbox(d, key=f"{label}-{d}")

    # --- ЖИ кеңесі ---
    st.subheader("🤖 ЖИ кеңесшісі")
    if st.button("ЖИ-дан кеңес алу"):
        try:
            client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
            data_text = sel.reset_index().drop(columns=["label"]).to_json(orient="records", force_ascii=False)
            prompt = f"""Сен Түркиядағы архитектура магистратурасын таңдауға көмектесетін кеңесшісің.
Пайдаланушы: Қазақстандық студент, жылдық бюджеті {budget} USD.
Мына бағдарламаларды салыстыр және бюджетке, шығынға, тілге, құжат талаптарына қарап қайсысы тиімді екенін қазақ тілінде түсіндір.
Тек берілген деректерді қолдан, жоқ ақпаратты ойдан қоспа. Мәлімет жоқ болса, «деректе жоқ» деп айт.
Дедлайн мен бағаны университеттің ресми сайтынан тексеруді ескерт.

Деректер (JSON): {data_text}"""
            with st.spinner("ЖИ ойланып жатыр..."):
                answer = ask_gemini(client, prompt)
            st.write(answer)
        except Exception as e:
            st.error(f"ЖИ қатесі: {e}")

st.caption("Деректер ақпараттық мақсатта. Нақты баға мен мерзімдерді ресми сайттан тексеріңіз.")
