"""AI Estate Governance Dashboard (Streamlit). Read-only view over the SQLite read model.

    streamlit run dashboard/app.py

Northbridge Bank is fictional; all data is synthetic.
"""
from __future__ import annotations

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from governance.estate_db import DEFAULT_DB, build, connect_readonly  # noqa: E402

BLUE, ORANGE = "#257de0", "#f47230"          # categorical slots 1-2 (validated reference palette)
INK2, GRID = "#666666", "#e7e7e7"
CHECKS = {"passed": "✅ passed", "failed": "❌ failed"}
REVIEW = {"approved": "🟢 approved", "approved_with_exception": "🟠 approved w/ exception",
          "awaiting_review": "👀 awaiting review", "blocked": "⛔ blocked", "returned": "↩️ returned",
          "rejected": "🔴 rejected"}

st.set_page_config(page_title="AI Estate Governance (fictional bank)", layout="wide")


@st.cache_data(ttl=60)
def load() -> dict[str, pd.DataFrame]:
    if not DEFAULT_DB.exists():
        build(DEFAULT_DB)
    con = connect_readonly(DEFAULT_DB)
    q = lambda sql: pd.read_sql_query(sql, con)  # noqa: E731
    return {
        "assets": q("SELECT * FROM assets"),
        "findings": q("SELECT f.*, a.name, a.technical_owner FROM findings f JOIN assets a USING(agent_id)"),
        "exceptions": q("SELECT e.*, a.name, a.technical_owner, a.accountable_executive FROM exceptions e JOIN assets a USING(agent_id)"),
        "decisions": q("SELECT * FROM decisions ORDER BY decided_on DESC"),
        "criteria": q("SELECT * FROM criteria"),
        "wau": q("SELECT w.*, a.reference_pattern FROM wau_history w JOIN assets a USING(agent_id)"),
        "meta": q("SELECT * FROM meta"),
    }


def bar(df: pd.DataFrame, x: str, y: str, x_title: str, tooltip: list[str]) -> alt.Chart:
    return (alt.Chart(df).mark_bar(color=BLUE, cornerRadiusEnd=4)
            .encode(x=alt.X(f"{x}:Q", title=x_title, axis=alt.Axis(tickMinStep=1, gridColor=GRID, labelColor=INK2, titleColor=INK2)),
                    y=alt.Y(f"{y}:N", sort="-x", title=None, scale=alt.Scale(paddingInner=0.35),
                            axis=alt.Axis(labelColor=INK2, labelLimit=320)),
                    tooltip=tooltip)
            .properties(height=48 * len(df) + 40))


# ------------------------------------------------------------------ header
c1, c2 = st.columns([5, 1])
c1.title("AI Estate Governance")
c1.caption("Northbridge Bank (fictional). Independent portfolio project, synthetic data. "
           "**Checks** = what the pipeline says now. **Review** = what the board decided. They are tracked separately.")
if c2.button("↻ Rebuild from Git"):
    # Re-run checks and re-read decisions from the repo, then drop the cached data.
    # (A cache argument can't force this: Streamlit ignores arguments whose names start with "_".)
    build(DEFAULT_DB)
    load.clear()
    st.toast("Rebuilt from Git: checks re-run, decisions re-read.")
data = load()
A, F, E = data["assets"], data["findings"], data["exceptions"]
open_f = F[F.status == "open"]

k = st.columns(5)
k[0].metric("AI assets", len(A))
k[1].metric("Approved (incl. exception)", int(A.review_status.isin(["approved", "approved_with_exception"]).sum()))
k[2].metric("Checks passing", f"{int((A.checks_status == 'passed').sum())} / {len(A)}")
k[3].metric("Open high-severity findings", int((open_f.severity == "high").sum()))
k[4].metric("Overdue exceptions", int(E.overdue.sum()))

# ------------------------------------------------------------------ portfolio table
st.subheader("Portfolio: checks vs. approval")
drift = A[(A.review_status.isin(["approved", "approved_with_exception"])) & (A.checks_status == "failed")]
if len(drift):
    st.warning(f"⚠️ {len(drift)} approved asset(s) now fail automated checks: "
               + ", ".join(drift.agent_id) + ". Approval is not a one-time event.")
stale = A[A.approval_stale == 1]
if len(stale):
    st.error("🔁 Submission changed after approval (digest mismatch): " + ", ".join(stale.agent_id))
view = A.assign(checks=A.checks_status.map(CHECKS), review=A.review_status.map(REVIEW),
                open_findings=A.agent_id.map(open_f.groupby("agent_id").size()).fillna(0).astype(int))
st.dataframe(view[["agent_id", "name", "reference_pattern", "lifecycle", "risk_tier", "checks", "review",
                   "open_findings", "technical_owner", "last_decision_id"]],
             hide_index=True, width="stretch")

# ------------------------------------------------------------------ charts
left, right = st.columns(2)
with left:
    st.subheader("Controls that fail most often")
    st.caption("Open findings by review criterion")
    top = (open_f.groupby("criterion").size().rename("open_findings").reset_index()
           .merge(data["criteria"], on="criterion", how="left"))
    top["label"] = top.criterion + " " + top.title.fillna("")
    st.altair_chart(bar(top, "open_findings", "label", "Open findings", ["criterion", "title", "open_findings", "automation"]),
                    width="stretch")
with right:
    st.subheader("Adoption by reference pattern")
    st.caption("Weekly active users, current week")
    adopt = (A.groupby("reference_pattern").agg(assets=("agent_id", "count"), wau=("weekly_active_users", "sum"))
             .reset_index())
    st.altair_chart(bar(adopt, "wau", "reference_pattern", "Weekly active users", ["reference_pattern", "assets", "wau"]),
                    width="stretch")

st.subheader("Adoption trend, last 8 weeks")
trend = data["wau"].groupby(["reference_pattern", "week"]).wau.sum().reset_index()
patterns = sorted(trend.reference_pattern.unique())
color = alt.Color("reference_pattern:N", title="Reference pattern",
                  scale=alt.Scale(domain=patterns, range=[BLUE, ORANGE][:len(patterns)]),
                  legend=alt.Legend(orient="top", labelColor=INK2, titleColor=INK2, labelLimit=400))
base = alt.Chart(trend).encode(x=alt.X("week:O", title="Week", axis=alt.Axis(labelAngle=0, labelColor=INK2, titleColor=INK2)),
                               y=alt.Y("wau:Q", title="Weekly active users", axis=alt.Axis(gridColor=GRID, labelColor=INK2, titleColor=INK2)),
                               color=color)
hover = alt.selection_point(fields=["week"], nearest=True, on="pointerover", empty=False)
lines = base.mark_line(strokeWidth=2)
points = base.mark_point(size=70, filled=True).encode(opacity=alt.condition(hover, alt.value(1), alt.value(0)),
                                                      tooltip=["reference_pattern", "week", "wau"]).add_params(hover)
rule = alt.Chart(trend).mark_rule(color="#c2c2c2").encode(x="week:O").transform_filter(hover)
st.altair_chart((lines + points + rule).properties(height=260), width="stretch")

# ------------------------------------------------------------------ exceptions
st.subheader("Exceptions")
ex = E.assign(state=E.overdue.map({1: "⛔ overdue", 0: "⏳ active"}))
st.dataframe(ex[["exception_id", "agent_id", "criterion", "state", "expires_on", "days_overdue", "technical_owner",
                 "accountable_executive", "board_decision", "evidence_link"]], hide_index=True, width="stretch")

# ------------------------------------------------------------------ drill-down
st.subheader("Drill down")
overdue_ids = E[E.overdue == 1].agent_id.tolist()
default = A.agent_id.tolist().index(overdue_ids[0]) if overdue_ids else 0   # open on the most urgent asset
aid = st.selectbox("Asset", A.agent_id.tolist(), index=default,
                   format_func=lambda x: f"{x}: {A.set_index('agent_id').loc[x, 'name']}")
a = A.set_index("agent_id").loc[aid]
d1, d2, d3 = st.columns(3)
d1.markdown(f"**Owner team:** {a.owner_team}  \n**Technical owner:** {a.technical_owner}  \n"
            f"**Accountable exec:** {a.accountable_executive}")
d2.markdown(f"**Checks:** {CHECKS[a.checks_status]}  \n**Review:** {REVIEW.get(a.review_status, a.review_status)}  \n"
            f"**Last decision:** {a.last_decision_id if pd.notna(a.last_decision_id) else '-'}")
d3.markdown(f"**Pattern:** `{a.reference_pattern}`  \n**Endpoint:** `{a.endpoint_id}`  \n"
            f"**Next review:** {a.next_review_date}")
if pd.notna(a.review_packet) and a.review_packet:
    st.markdown(f"📄 Review packet: `{a.review_packet}`")
st.markdown("**Findings** (evidence links are repo paths a reviewer can open)")
st.dataframe(F[F.agent_id == aid][["finding_id", "criterion", "severity", "status", "summary", "evidence_link", "source"]],
             hide_index=True, width="stretch")
st.markdown("**Board decisions**")
st.dataframe(data["decisions"][data["decisions"].agent_id == aid][["decision_id", "decision", "decided_on", "reviewers",
                                                                     "rationale", "file"]],
             hide_index=True, width="stretch")
st.caption(f"Data as of {data['meta'].set_index('key').loc['as_of', 'value']}. Rebuilt from Git by governance/estate_db.py.")
