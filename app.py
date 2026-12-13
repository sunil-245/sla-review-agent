import io, os
from datetime import datetime
from pathlib import Path
import pandas as pd
import streamlit as st
import sla

st.set_page_config(page_title="SLA Review", layout="wide")
st.title("SLA Review")
DATA_DIR = Path(os.getenv("SLA_DATA_DIR", Path(__file__).parent / "data"))


@st.cache_data(show_spinner="Loading latest data...")
def read(stamp):
    """Re-runs only when a file in the folder is added, changed or removed."""
    return sla.load_folder([path for path, _ in stamp])


files = sorted((f for f in DATA_DIR.glob("*.xlsx") if not f.name.startswith("~$")), key=lambda f: f.name)
if not files:
    st.error("No SLA data is available yet. Please contact the report owner.")
    st.stop()
try:
    stamp = tuple((str(f), f.stat().st_mtime) for f in files)
    df, notes = read(stamp)
except Exception as e:
    st.error(f"The SLA data could not be loaded, so no figures are shown. Please contact the report owner. ({e})")
    st.stop()
updated = datetime.fromtimestamp(max(t for _, t in stamp))
st.caption(f"Data last updated {updated:%d %b %Y}")

as_of = st.sidebar.date_input("Report date", pd.Timestamp.today())
months = st.sidebar.slider("Complete months to review", 1, 12, 6)
df, start, end = sla.window(df, as_of, months)
for label in ["Portfolio", "Priority", "Application CI"]:
    pick = st.sidebar.multiselect(label, sorted(df[label].unique()))
    if pick:
        df = df[df[label].isin(pick)]

st.caption(f"Tickets opened {start:%d %b %Y} to {end:%d %b %Y}")
if notes:
    with st.expander(f"Data quality notes ({len(notes)})"):
        for n in notes:
            st.write(n)
if df.empty:
    st.error("No tickets match this period and these filters.")
    st.stop()
found = df["Opened Date"].dt.to_period("M").nunique()
if found < months:
    st.warning(f"Data exists for only {found} of the {months} months selected.")

a, b, c = st.columns(3)
a.metric("Tickets", f"{len(df):,}")
b.metric("Missed SLA", f"{int(df['Breached'].sum()):,}")
c.metric("Missed %", f"{100 * df['Breached'].mean():.1f}%")

st.subheader("Key insights")
for line in sla.insights(df, end):
    st.markdown("- " + line)

portfolio = sla.summary(df, "Portfolio")
teams = sla.summary(df, ["Portfolio", "Team"])
teams = teams[teams["Missed"] > 0]
teams.insert(0, "Rank", teams["Missed %"].rank(ascending=False, method="min").astype(int))
apps = sla.summary(df, ["Portfolio", "Application CI"])
apps = apps[apps["Missed"] > 0].sort_values("Missed", ascending=False)
trend = sla.monthly(df)
breached = df[df["Breached"]].drop(columns="Breached")

st.subheader("By portfolio")
st.dataframe(portfolio, hide_index=True)
st.subheader("Teams that missed SLA (highest missed % first)")
st.dataframe(teams, hide_index=True)
st.subheader("Monthly trend (missed %)")
st.line_chart(trend)
st.subheader("Applications with the most misses")
st.dataframe(apps.head(10), hide_index=True)
with st.expander("Breached tickets"):
    st.dataframe(breached, hide_index=True)

buf = io.BytesIO()
with pd.ExcelWriter(buf, engine="openpyxl") as w:
    for name, table, idx in [("Portfolios", portfolio, False), ("Teams", teams, False),
                             ("Applications", apps, False), ("Monthly", trend, True),
                             ("Breached Tickets", breached, False)]:
        table.to_excel(w, sheet_name=name, index=idx)
    for ws in w.book:
        ws.freeze_panes = "A2"
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 22
            for cell in col:
                if cell.data_type == "f":  # text from tickets must never run as a formula
                    cell.data_type = "s"
st.download_button("Download Excel report", buf.getvalue(), f"SLA_report_{start:%Y%m}_{end:%Y%m}.xlsx")

# Optional AI summary: only the totals below leave your machine, never ticket rows.
key, url, model = (os.getenv(k) for k in ["LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"])
st.subheader("Ask about these results")
if not (key and url and model):
    st.info("AI is off. Set LLM_API_KEY, LLM_BASE_URL and LLM_MODEL to turn it on (see README).")
    st.stop()
question = st.text_input("Question", "Summarise who missed SLA and what leadership should follow up on.")
facts = (f"Period {start:%d %b %Y} to {end:%d %b %Y}\n\nPortfolios:\n{portfolio.to_csv(index=False)}"
         f"\nTeams with misses:\n{teams.to_csv(index=False)}\nMonthly missed %:\n{trend.to_csv()}")
with st.expander("Exactly what will be sent"):
    st.text(facts)
if st.button("Ask AI"):
    try:
        from openai import OpenAI
        reply = OpenAI(api_key=key, base_url=url).chat.completions.create(model=model, messages=[
            {"role": "system", "content": "Answer for business leadership using only the data given. Do not invent "
             "causes or compute new figures. If the data cannot answer, say so."},
            {"role": "user", "content": facts + "\nQuestion: " + question}])
        st.write(reply.choices[0].message.content)
        st.caption("AI-written. Check figures against the tables above.")
    except Exception as e:
        st.error(f"AI request failed: {e}")
