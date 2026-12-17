from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

import db

st.set_page_config(page_title="30-Day Time Matrix", layout="wide")

QUAD = {
    "YY": "Urgent & Important",
    "NY": "Not Urgent & Important",
    "YN": "Urgent & Not Important",
    "NN": "Not Urgent & Not Important",
}
COLORS = {
    "Urgent & Important": "#e74c3c",
    "Not Urgent & Important": "#2ecc71",
    "Urgent & Not Important": "#f39c12",
    "Not Urgent & Not Important": "#95a5a6",
}
FMT = "%a, %d %b %Y"


def to_frame(days: list[dict]) -> pd.DataFrame:
    rows = []
    for d in days:
        for s in d.get("slots", []):
            if s.get("urgent") in ("Y", "N") and s.get("important") in ("Y", "N"):
                code = s["urgent"] + s["important"]
                rows.append({"date": d["date"], "slot": s["slot"], "task": s.get("task", ""),
                             "code": code, "quadrant": QUAD[code], "happy": d.get("happy", "")})
    return pd.DataFrame(rows)


def matrix_figure(df: pd.DataFrame):
    total = len(df)
    pct = {c: (df["code"] == c).sum() / total * 100 if total else 0 for c in QUAD}
    z = [[pct["YN"], pct["YY"]], [pct["NN"], pct["NY"]]]
    fig = px.imshow(z, x=["Not Important", "Important"], y=["Urgent", "Not Urgent"],
                    color_continuous_scale="Blues", aspect="auto")
    fig.update_traces(texttemplate="%{z:.0f}%")
    fig.update_layout(coloraxis_showscale=False, margin=dict(t=10, b=10))
    return fig


st.title("30-Day Urgent / Important Time Journal")
st.caption("Question to answer: what mix of urgent and important leads to favorable outcomes?")

try:
    days = db.all_days()
except Exception as e:  # connection problems
    st.error(f"Cannot reach MongoDB: {e}")
    st.stop()

tab_log, tab_day, tab_all = st.tabs(["Log a day", "Day view", "Insights"])

# ---------------- Log a day ----------------
with tab_log:
    day = st.date_input("Date", value=date.today(), max_value=date.today(),
                        format="DD/MM/YYYY", key="log_date")
    saved = db.get_day(day) or {}
    st.caption(f"{day.strftime(FMT)} — " + ("editing saved entry" if saved else "new entry"))
    saved_by_slot = {s["slot"]: s for s in saved.get("slots", [])}
    base = pd.DataFrame([{
        "Time Slot": s,
        "Task": saved_by_slot.get(s, {}).get("task", ""),
        "Urgent?": saved_by_slot.get(s, {}).get("urgent") or None,
        "Important?": saved_by_slot.get(s, {}).get("important") or None,
    } for s in db.SLOTS])

    edited = st.data_editor(
        base, hide_index=True, width="stretch", height=900, key=f"ed{day.isoformat()}",
        disabled=["Time Slot"],
        column_config={
            "Urgent?": st.column_config.SelectboxColumn(options=["Y", "N"]),
            "Important?": st.column_config.SelectboxColumn(options=["Y", "N"]),
        },
    )
    c1, c2 = st.columns([1, 3])
    opts = ["", "Yes", "No"]
    happy = c1.radio("Do I feel happy with how the day went?", opts,
                     index=opts.index(saved.get("happy", "")) if saved.get("happy", "") in opts else 0,
                     horizontal=True, format_func=lambda x: x or "Not answered",
                     key=f"happy{day.isoformat()}")
    reason = c2.text_area("(Optional) Why do you feel this way?", saved.get("reason", ""),
                          key=f"reason{day.isoformat()}")

    if st.button("Save day", type="primary"):
        slots = [{"slot": r["Time Slot"], "task": r["Task"] or "",
                  "urgent": r["Urgent?"] or "", "important": r["Important?"] or ""}
                 for _, r in edited.iterrows()]
        db.save_day(day, slots, happy, reason)
        st.success(f"{day.strftime(FMT)} saved.")
        st.rerun()

# ---------------- Day view ----------------
with tab_day:
    logged = [d["date"] for d in days]
    if not logged:
        st.info("No days saved yet.")
    else:
        pick = st.selectbox("Date", list(reversed(logged)), format_func=lambda d: d.strftime(FMT),
                            key="view_date")
        d0 = next(d for d in days if d["date"] == pick)
        df = to_frame([d0])
        if df.empty:
            st.info("No classified hours on this date.")
        else:
            a, b, c = st.columns(3)
            a.metric("Total hours recorded", len(df))
            b.metric("Urgent", f"{(df['code'].str[0] == 'Y').mean() * 100:.0f}%")
            c.metric("Important", f"{(df['code'].str[1] == 'Y').mean() * 100:.0f}%")
            l, r = st.columns(2)
            l.plotly_chart(matrix_figure(df), width="stretch")
            r.plotly_chart(px.pie(df, names="quadrant", color="quadrant", color_discrete_map=COLORS),
                           width="stretch")
        st.write(f"**Happy:** {d0.get('happy') or 'n/a'}  \n**Why:** {d0.get('reason') or ''}")

# ---------------- Insights ----------------
with tab_all:
    if not days:
        st.info("Log some hours to see insights.")
        st.stop()
    last = days[-1]["date"]
    rng = st.date_input("Date range", value=(max(days[0]["date"], last - timedelta(days=29)), last),
                        format="DD/MM/YYYY", key="range")
    start, end = (rng[0], rng[1]) if len(rng) == 2 else (rng[0], rng[0])
    sel = [d for d in days if start <= d["date"] <= end]
    df = to_frame(sel)
    if df.empty:
        st.info("No classified hours in this range.")
        st.stop()

    a, b, c = st.columns(3)
    a.metric("Days logged", df["date"].nunique())
    b.metric("Hours recorded", len(df))
    hp = [d for d in sel if d.get("happy")]
    c.metric("Happy days", f"{sum(d['happy'] == 'Yes' for d in hp)} / {len(hp)}")

    l, r = st.columns(2)
    l.subheader("Overall matrix")
    l.plotly_chart(matrix_figure(df), width="stretch")
    r.subheader("Quadrant hours per date")
    per = df.groupby(["date", "quadrant"]).size().reset_index(name="hours")
    per["date"] = pd.to_datetime(per["date"])
    fig = px.bar(per, x="date", y="hours", color="quadrant", color_discrete_map=COLORS)
    fig.update_xaxes(tickformat="%d %b")
    r.plotly_chart(fig, width="stretch")

    st.subheader("Does the mix change how the day felt?")
    dd = df[df["happy"].isin(["Yes", "No"])]
    if dd.empty:
        st.info("Answer the happiness question on some days to compare.")
    else:
        counts = dd.groupby(["date", "happy", "quadrant"]).size().rename("h").reset_index()
        counts["share"] = counts["h"] / counts.groupby("date")["h"].transform("sum")
        full = (counts.pivot_table(index=["date", "happy"], columns="quadrant", values="share",
                                   fill_value=0).stack().rename("share").reset_index())
        avg = full.groupby(["happy", "quadrant"], as_index=False)["share"].mean()
        fig = px.bar(avg, x="quadrant", y="share", color="happy", barmode="group",
                     labels={"share": "Avg share of day", "happy": "Happy?"})
        fig.update_yaxes(tickformat=".0%")
        st.plotly_chart(fig, width="stretch")

    st.subheader("Hours by time of day")
    heat = df.groupby(["slot", "quadrant"]).size().reset_index(name="hours")
    st.plotly_chart(px.bar(heat, x="slot", y="hours", color="quadrant", color_discrete_map=COLORS,
                           category_orders={"slot": db.SLOTS}), width="stretch")
