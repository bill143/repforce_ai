"""
RepForce AI - Next Best Action Recommender
A Streamlit app that suggests the best next action for a sales rep
visiting a given customer.
"""

import datetime
import streamlit as st

# ---------- PAGE CONFIG ----------
st.set_page_config(
    page_title="RepForce AI",
    page_icon="🎯",
    layout="wide",
)

# ---------- HEADER ----------
st.title("🎯 RepForce AI")
st.subheader("Next Best Action Recommender")
st.caption("Your daily strategy feed for smarter customer visits.")

st.divider()

# ---------- SIDEBAR (NAVIGATION / INPUTS) ----------
with st.sidebar:
    st.header("Rep Inputs")
    rep_name = st.text_input("Your name", value="Alex")
    customer_id = st.selectbox(
        "Select a customer",
        options=["CUST-001 — Joe's Corner Store",
                 "CUST-002 — Sunrise Market",
                 "CUST-003 — Downtown Deli"],
    )
    run_button = st.button("Generate Next Best Action", type="primary")

# ---------- MOCK LOGIC (placeholder for real DB calls) ----------
def generate_next_best_action_demo(customer_id: str) -> dict:
    """
    Demo version that returns a fake recommendation so the UI works
    before you wire in a real database.
    """
    if "001" in customer_id:
        return {
            "action_type": "RETENTION_RISK",
            "message": "Customer is overdue for an order. Offer a 'Welcome Back' 5% discount.",
            "priority": "HIGH",
        }
    if "002" in customer_id:
        return {
            "action_type": "UPSELL_OPPORTUNITY",
            "message": "Similar stores are seeing high volume in Premium Coffee. Suggest a trial pack.",
            "priority": "MEDIUM",
        }
    return {
        "action_type": "STANDARD_VISIT",
        "message": "Stock check and relationship building.",
        "priority": "LOW",
    }

# ---------- MAIN PANEL ----------
if run_button:
    rec = generate_next_best_action_demo(customer_id)

    priority_colors = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}
    icon = priority_colors.get(rec["priority"], "⚪")

    st.success(f"Recommendation ready for {rep_name}!")
    col1, col2, col3 = st.columns(3)
    col1.metric("Action Type", rec["action_type"])
    col2.metric("Priority", f"{icon} {rec['priority']}")
    col3.metric("Customer", customer_id.split(" — ")[0])

    st.info(f"**Suggested message:** {rec['message']}")
    st.caption(f"Generated at {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
else:
    st.write("👈 Pick a customer in the sidebar and click **Generate Next Best Action** to see a recommendation.")
