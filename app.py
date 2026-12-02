import re
import time
import pandas as pd
import streamlit as st
from google import genai

# Бірінші модель істемесе, келесісіне ауысады
MODELS = ["gemini-3.8-flash", "gemini-3.5-flash"]

st.set_page_config(page_title="Unifly", page_icon="🎓", layout="wide")
st.title("🎓 Unifly")
st.caption("Түркиядағы архитектура магистратурасын таңдауға көмектесетін сервис")


@st.cache_data
def load_data():
    df = pd.read_csv("programs.csv")
    for col in ["tuition_usd_year", "living_usd_month", "min_gpa"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["total_usd_year"] = df["tuition_usd_year"] + df["living_usd_month"] * 12
    return df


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
                break  # басқа қате: келесі модельге өту
    raise last_error


df = load_data()

# ---------------- 1. ЖИ кеңесшісі ----------------
st.header("🤖 ЖИ кеңесшісі")
st.write("Өз жағдайыңызды еркін жазыңыз: бюджет, қала, тіл, портфолио бар-жоғы, GPA және т.б.")

user_text = st.text_area(
    "Сіздің жағдайыңыз",
    placeholder="Мысалы: Бюджетім жылына 8000 доллар, ағылшынша оқығым келеді, "
                "портфолиом жоқ, GPA 3.2, Ыстамбұлды қалаймын.",
    height=120,
)

if st.button("ЖИ-дан ұсыныс алу", type="primary"):
    if not user_text.strip():
        st.warning("Алдымен өз жағдайыңызды жазыңыз.")
    else:
        try:
            client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
            data_text = df.to_json(orient="records", force_ascii=False)
            prompt = f"""Сен Түркиядағы архитектура магистратурасын таңдауға көмектесетін кеңесшісің.
Пайдаланушы Қазақстандық студент. Оның жағдайы:
\"\"\"{user_text}\"\"\"

Төменде бағдарламалар базасы (JSON). Тек осы базадағы деректерді қолдан, жоқ ақпаратты ойдан қоспа.
Мәлімет жоқ болса, «деректе жоқ» деп жаз. total_usd_year = оқу ақысы + 12 айлық тұру шығыны.

Тапсырма:
1. Пайдаланушының жағдайына ең қолайлы 3 бағдарламаны таңда (3-ке жетпесе, неше болса сонша).
2. Әрқайсысы үшін: неге сәйкес келетінін, жылдық толық шығынды, дедлайнды, тәуекелдер мен жетіспейтін ақпаратты жаз.
3. Ең соңында осы таңдалған бағдарламалар үшін жеке құжат дайындау жоспарын бер.
4. Егер ештеңе сәйкес келмесе, ашық айт және не өзгерту керектігін ұсын.
Жауапты қазақ тілінде, түсінікті тізіммен жаз. Соңында баға мен мерзімді ресми сайттан тексеруді ескерт.

База: {data_text}"""
            with st.spinner("ЖИ ойланып жатыр..."):
                answer = ask_gemini(client, prompt)
            st.session_state["ai_answer"] = answer
        except Exception as e:
            st.session_state["ai_answer"] = None
            msg = str(e)
            if "503" in msg or "UNAVAILABLE" in msg:
                st.error("Google серверлері қазір бос емес. 1 минуттан кейін қайта басып көріңіз.")
            else:
                st.error(f"ЖИ қатесі: {e}")

if st.session_state.get("ai_answer"):
    st.markdown(st.session_state["ai_answer"])

st.divider()

# ---------------- 2. Сүзгі және тізім ----------------
st.header("🔎 Бағдарламаларды іздеу")
st.sidebar.header("Сүзгілер")
budget = st.sidebar.number_input("Жылдық бюджет (USD, оқу + тұру)", 0, 100000, 10000, step=500)
cities = st.sidebar.multiselect("Қала", sorted(df["city"].dropna().unique()))
langs = st.sidebar.multiselect("Оқыту тілі", sorted(df["language"].dropna().unique()))
thesis = st.sidebar.multiselect("Тезис түрі", sorted(df["thesis"].dropna().unique()))
no_portfolio = st.sidebar.checkbox("Портфолиосыз бағдарламалар ғана")

found = df.copy()
found = found[(found["total_usd_year"] <= budget) | (found["total_usd_year"].isna())]
if cities:
    found = found[found["city"].isin(cities)]
if langs:
    found = found[found["language"].isin(langs)]
if thesis:
    found = found[found["thesis"].isin(thesis)]
if no_portfolio:
    found = found[found["portfolio_required"].astype(str).str.lower().isin(["жоқ", "no"])]
found = found.sort_values("total_usd_year").copy()

st.subheader(f"Сәйкес келетін бағдарламалар: {len(found)}")
if found.empty:
    st.warning("Сәйкес бағдарлама табылмады. Бюджетті көбейтіп немесе сүзгілерді азайтып көріңіз.")
    st.stop()

show_cols = ["university", "program", "city", "language",
             "tuition_usd_year", "living_usd_month", "total_usd_year"]
st.dataframe(found[show_cols], hide_index=True)

# ---------------- 3. Салыстыру және чек-лист ----------------
st.header("⚖️ Салыстыру (2–3 бағдарлама таңдаңыз)")
found["label"] = found["university"] + " — " + found["program"]
chosen = st.multiselect("Бағдарламалар", found["label"].tolist(), max_selections=3)

if chosen:
    sel = found[found["label"].isin(chosen)].set_index("label")
    cmp_cols = ["city", "language", "thesis", "tuition_usd_year", "living_usd_month",
                "total_usd_year", "scholarship", "deadline", "portfolio_required", "min_gpa"]
    st.table(sel[cmp_cols].T.fillna("—").astype(str))

    st.subheader("✅ Құжаттар чек-листі")
    for label, row in sel.iterrows():
        st.markdown(f"**{label}** (дедлайн: {row['deadline']})")
        docs = [d.strip() for d in re.split(r"[;,]", str(row["documents"]))
                if d.strip() and d.strip().lower() != "nan"]
        for d in docs:
            st.checkbox(d, key=f"{label}-{d}")

st.caption("Деректер ақпараттық мақсатта. Нақты баға мен мерзімдерді ресми сайттан тексеріңіз.")
