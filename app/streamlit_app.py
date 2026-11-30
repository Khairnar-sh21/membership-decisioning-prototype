"""Demo interface for the membership decisioning prototype.

Run:  streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from engine import age_on, decide, get_repository  # noqa: E402
from member_view import explain, phone_html  # noqa: E402

# Public GitHub repository; set REPO_URL to override.
REPO_URL = os.getenv("REPO_URL", "https://github.com/Khairnar-sh21/membership-decisioning-prototype")
DEFAULT_AS_OF = date(2026, 11, 26)

st.set_page_config(page_title="Membership Decisioning Prototype", page_icon="🧭", layout="wide")


@st.cache_resource
def load_repo():
    return get_repository("story")


repo = load_repo()
catalog = repo.get_catalog()
members = sorted(repo.list_members(), key=lambda m: m["memberId"])
by_id = {m["memberId"]: m for m in members}
clients = {c["clientId"]: c for c in repo.list_clients()}


def short_label(mid: str) -> str:
    return f"{by_id[mid]['displayName'].replace(' (fictional)', '')} ({mid})"


st.title("Membership Decisioning Prototype")
st.caption("A concept prototype by Shubham Khairnar, built from the public job description for Technical Product Manager, "
           "MyBSWHealth Membership Experience. All people, clients and data are fictional. "
           "Not affiliated with Baylor Scott & White Health.")

tab_demo, tab_how = st.tabs(["Try it", "How it works"])

# --- Try it -------------------------------------------------------------------
with tab_demo:
    c1, c2, c3 = st.columns([3, 2, 1.2])
    ids = [m["memberId"] for m in members]
    member_id = c1.selectbox("Member", ids, index=ids.index("M006"),
                             format_func=lambda mid: f"{short_label(mid)} — {by_id[mid]['scenario']}")
    granted = [g["viewerId"] for g in by_id[member_id].get("proxyGrants", [])]
    others = [i for i in ids if i != member_id and i not in granted]
    viewer_choice = c2.selectbox("Signed in as", [member_id] + granted + others,
                                 format_func=lambda v: "The member themselves" if v == member_id else
                                 f"{short_label(v)}" + (" · has proxy access" if v in granted else " · no proxy access"))
    as_of = c3.date_input("Date", DEFAULT_AS_OF)
    viewer_id = None if viewer_choice == member_id else viewer_choice

    member = by_id[member_id]
    viewer = by_id.get(viewer_id) if viewer_id else None
    out = decide(repo, member_id, as_of, viewer_id, include_trace=True)

    mode = st.segmented_control("View", ["Member view", "Team view"], default="Member view",
                                label_visibility="collapsed")

    if mode != "Team view":
        left, right = st.columns([1, 1.15], gap="large")
        with left:
            # Our own generated HTML (names are escaped), shown in an iframe so the SVG icons render.
            # st.iframe exists in newer Streamlit; older versions use components.html.
            screen = phone_html(out, member, viewer, catalog, clients)
            if hasattr(st, "iframe"):
                st.iframe(screen, height=740)
            else:
                import streamlit.components.v1 as components
                components.html(screen, height=740)
        with right:
            st.subheader("Why the screen looks like this")
            st.caption(f"{member['scenario']}. Every line below comes from the decision rules.")
            shown, hidden = explain(out, member, viewer, catalog, clients)
            if shown:
                st.markdown("**What's shown**")
                st.markdown("\n".join(f"- {s}" for s in shown))
            if hidden:
                st.markdown("**What's hidden, and why**")
                st.markdown("\n".join(f"- {h}" for h in hidden))
            st.divider()
            st.markdown("**Try this next**")
            tips = {
                "M004": "Sign in as Priya (M003) to see what a parent sees for a 15-year-old.",
                "M003": "Switch the member to Ethan (M004) and sign in as Priya to see the teen privacy rule.",
                "M005": "Change the date to Jan 5, 2027. Headache Care disappears when the grace period ends.",
                "M006": "Switch to Team view to see every rule that ran for Aisha.",
                "M007": "Sign in as Maria (M001), then move the date past Feb 1, 2027, when her access expires.",
                "M009": "Change the date to Oct 15, 2026, between Grace's hospital stays.",
            }
            st.markdown(tips.get(member_id, "Try another member, or switch to Team view for the full rule trace."))
    else:
        st.caption("What the platform team sees: the data that went in, the decision that came out, and every rule that ran.")
        left, right = st.columns([1.1, 1.4])
        with left:
            st.subheader("Input: membership data")
            st.markdown(f"**{member['displayName']}** · age {age_on(date.fromisoformat(member['dateOfBirth']), as_of)} · "
                        f"state on file: {member['state']}")
            st.dataframe(pd.DataFrame([{
                "Client": clients[m["clientId"]]["displayName"],
                "Population": clients[m["clientId"]]["populationType"],
                "Role": m["role"],
                "Membership": f"{m['effectiveFrom']} → {m.get('effectiveTo') or 'open'}",
                "Contract": f"{clients[m['clientId']]['contract']['start']} → {clients[m['clientId']]['contract'].get('end') or 'open'}",
            } for m in member["memberships"]]), hide_index=True, width="stretch")
            if member["enrollments"]:
                st.markdown("Programs started: " + ", ".join(
                    f"{catalog['programs'][e['programId']]['displayName']} ({e['startedOn']})" for e in member["enrollments"]))
            if member.get("admissions"):
                st.markdown("Hospital admissions: " + ", ".join(
                    f"{a['admittedOn']} → {a.get('dischargedOn') or 'still admitted'}" for a in member["admissions"]))
            if member["proxyGrants"]:
                st.markdown("Proxy grants: " + ", ".join(
                    f"{g['viewerId']} ({g['type'].replace('_', ' ').lower()}, until {g.get('expiresOn') or 'open'})"
                    for g in member["proxyGrants"]))
        with right:
            st.subheader("Output: the decision")
            if out["access"] == "DENIED":
                st.error("Access denied. " + out["restrictions"][0]["detail"])
            else:
                a, b = st.columns(2)
                a.markdown("**Features**\n\n" + "\n".join(f"- {catalog['features'][f]['label']}" for f in out["features"]))
                b.markdown("**Programs**\n\n" + ("\n".join(
                    f"- {p['displayName']} · {clients[p['sponsorClientId']]['displayName']} · "
                    f"{p['basis'].replace('_', ' ').lower()} · until {p['availableUntil'] or 'open'}"
                    for p in out["programs"]) or "None"))
                for r in out["restrictions"]:
                    st.warning(f"{r['code']}: withheld {', '.join(r.get('affects', []))}")
                st.markdown(f"**Home banner:** `{out['content']['homeBanner']['key']}`")
        st.subheader("Decision trace")
        st.caption("Every rule that ran, in order. Internal-only in the real API.")
        trace_df = pd.DataFrame(out["trace"])
        trace_df["outcome"] = trace_df["outcome"].map({"pass": "✅ pass", "fail": "⛔ fail", "info": "ℹ️ info"})
        st.dataframe(trace_df, hide_index=True, width="stretch")
        with st.expander("API response (what consuming app teams receive)"):
            qs = f"?asOf={as_of.isoformat()}" + (f"&viewerId={viewer_id}" if viewer_id else "")
            st.code(f"GET /v1/members/{member_id}/experience{qs}", language="http")
            st.code(json.dumps(dict(out, trace=None), indent=2), language="json")

# --- How it works ---------------------------------------------------------------
with tab_how:
    st.header("One set of rules decides what every member sees")
    st.markdown(
        "People reach MyBSWHealth in different ways: as patients, as BSW employees, through a health plan partnership, "
        "or through an employer that buys it as a benefit. Many belong to more than one group. This prototype puts the "
        "answer to *\"what should this person see right now?\"* behind one set of rules that every app team can rely on.")

    st.subheader("How a decision is made")
    s1, s2, s3 = st.columns(3)
    with s1.container(border=True):
        st.markdown("#### 1 · Who is this?")
        st.markdown("Their memberships, age and location, and who is signed in: the member, a parent or a caregiver.")
    with s2.container(border=True):
        st.markdown("#### 2 · What are they entitled to?")
        st.markdown("Combine every active membership, respect contract dates, and keep care that's already under way.")
    with s3.container(border=True):
        st.markdown("#### 3 · What should they see?")
        st.markdown("The features, programs and home message for this person, with private information protected.")

    st.subheader("Four ways people get access")
    p1, p2, p3, p4 = st.columns(4)
    for col, title, text in (
        (p1, "Patients", "Anyone receiving care. Everyone starts here."),
        (p2, "BSW employees", "Team members, with employee benefits on top."),
        (p3, "Health plan partners", "Members who come through a payer partnership."),
        (p4, "Employer clients", "Employees whose company buys programs as a benefit."),
    ):
        with col.container(border=True):
            st.markdown(f"**{title}**\n\n{text}")

    st.subheader("The rules, in plain English")
    groups = {
        "Access and privacy": [
            ("R1", "Only the member, a parent of a minor, or an adult they've authorized can view an account.", "Job description; healthcare practice"),
            ("R8", "A parent viewing a 13–17-year-old doesn't see their messages or test results.", "Healthcare practice"),
            ("R12", "Caregivers see the accounts they can switch to; access ends when a child turns 18.", "Member reviews"),
        ],
        "Who gets what": [
            ("R2", "Benefits start and stop with the membership and the client's contract.", "Job description"),
            ("R3", "Dependents are covered only if the employer covers them.", "Job description; benefits practice"),
            ("R4", "Benefits from every membership are combined.", "Product judgment"),
            ("R5", "Care that's already started continues through a grace period when a contract ends.", "Healthcare practice; product judgment"),
            ("R7", "Adult-only programs, and virtual care only where it can be delivered (Texas).", "Healthcare practice"),
        ],
        "What appears on screen": [
            ("R6", "When two memberships offer the same program, one is credited, by a set priority.", "Product judgment"),
            ("R9", "One home message, from the highest-priority membership.", "Job description"),
            ("R10", "The menu shows only what this person can use.", "Job description; member reviews"),
            ("R11", "The hospital stay section appears while someone is admitted, not based on their Wi-Fi.", "Member reviews"),
        ],
    }
    for group, rules in groups.items():
        with st.expander(group, expanded=(group == "Access and privacy")):
            st.markdown("\n".join(f"- **{rid}** {text} *Based on: {basis}.*" for rid, text, basis in rules))

    st.subheader("How it's tested")
    t1, t2, t3 = st.columns(3)
    t1.metric("Acceptance criteria", "21", help="Written as Given / When / Then; each runs automatically")
    t2.metric("Synthetic members checked", "1,000", help="Generated with Synthea; every rule is checked for every member")
    t3.metric("Automated tests passing", "57")

    st.subheader("Go deeper")
    docs = [
        ("The rules and why", "docs/capability-spec.md", "Capability spec: inputs, the 12 rules, outputs and privacy"),
        ("Acceptance criteria", "docs/acceptance-criteria.md", "All 21 Given / When / Then scenarios"),
        ("API contract", "docs/api-contract.md", "What app teams receive, and how versions change"),
        ("Data model", "docs/data-model.md", "Azure Cosmos DB design and its cost tradeoffs"),
        ("Synthetic population", "docs/synthea-population.md", "How the 1,000 Synthea members were built"),
    ]
    st.markdown(f"**[Full project on GitHub]({REPO_URL})**: code, tests, Azure DevOps backlog and Monday.com OKRs.")
    st.markdown("\n".join(f"- [{title}]({REPO_URL}/blob/main/{path}): {desc}" for title, path, desc in docs))
    st.caption("Built with AI tools (Claude) for research and code, directed and reviewed by me.")
