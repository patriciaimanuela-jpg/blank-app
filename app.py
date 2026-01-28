import streamlit as st
import pandas as pd
import gspread
from google.auth import default

# =========================
# CONFIG
# =========================
SHEET_ID = "1WfHEMZ9qVWWFhDlUMb7LAzD84aadKVg7iYtIKPqzcWk"
SRC_SHEET = "Combined Class Database"
OUT_SHEET = "Master Sheet"

FIXED_COLS = [
    "Center","Status","Class ID","Program","Level",
    "Schedule Day","Schedule Time","Class","Room",
    "Main Teacher","Student Advisor","Start Date"
]

# =========================
# CONNECT TO GOOGLE SHEETS
# =========================
@st.cache_resource
def connect():
    creds, _ = default(scopes=["https://www.googleapis.com/auth/spreadsheets"])
    return gspread.authorize(creds)

gc = connect()
sh = gc.open_by_key(SHEET_ID)

# =========================
# SHEET HELPERS
# =========================
def load_sheet(name):
    ws = sh.worksheet(name)
    values = ws.get_values()
    return pd.DataFrame(values[1:], columns=values[0])

def write_sheet(name, df):
    try:
        ws = sh.worksheet(name)
        ws.clear()
    except:
        ws = sh.add_worksheet(title=name, rows=2000, cols=50)

    ws.update([df.columns.tolist()] + df.fillna("").astype(str).values.tolist())

# =========================
# REBUILD LOGIC
# =========================
def rebuild_master(raw, old_master):
    raw.columns = raw.columns.str.strip()

    activity_cols = [c for c in raw.columns if c not in FIXED_COLS]

    long = raw.melt(
        id_vars=FIXED_COLS,
        value_vars=activity_cols,
        var_name="Activity List",
        value_name="Activity ETA"
    )

    long = long[long["Activity ETA"].notna() & (long["Activity ETA"] != "")]

    long["ETA_ts"] = pd.to_datetime(long["Activity ETA"], errors="coerce")

    long = long.sort_values("ETA_ts")
    long = long.drop_duplicates(
        subset=["Class ID", "Activity List"],
        keep="last"
    )

    if not old_master.empty:
        preserve = old_master[[
            "Class ID", "Activity List",
            "Actual Date (SA input)", "Notes"
        ]]
        long = long.merge(
            preserve,
            on=["Class ID", "Activity List"],
            how="left"
        )
    else:
        long["Actual Date (SA input)"] = ""
        long["Notes"] = ""

    eta = pd.to_datetime(long["Activity ETA"], errors="coerce")
    long["Days Late"] = ""
    long["Compliance"] = ""
    long["Week (ISO)"] = eta.dt.strftime("%Y-%V")
    long["Month (YYYY-MM)"] = eta.dt.strftime("%Y-%m")

    final_cols = [
        "Center","Status","Class ID","Program","Level",
        "Schedule Day","Schedule Time","Class","Room","Main Teacher",
        "Student Advisor","Start Date",
        "Activity List","Activity ETA",
        "Actual Date (SA input)","Days Late","Compliance",
        "Week (ISO)","Month (YYYY-MM)","Notes"
    ]

    return long[final_cols].reset_index(drop=True)

# =========================
# UI
# =========================
st.title("📘 SA Master Manager")

with st.sidebar:
    if st.button("🔄 Rebuild Master Sheet"):
        with st.spinner("Processing..."):
            raw = load_sheet(SRC_SHEET)
            try:
                old = load_sheet(OUT_SHEET)
            except:
                old = pd.DataFrame()

            new_master = rebuild_master(raw, old)
            write_sheet(OUT_SHEET, new_master)

        st.success(f"Rebuilt {len(new_master)} rows")

master = load_sheet(OUT_SHEET)

st.subheader("Edit Actual Date & Notes")

editable = master.copy()
editable["Actual Date (SA input)"] = pd.to_datetime(
    editable["Actual Date (SA input)"], errors="coerce"
)

edited = st.data_editor(
    editable,
    use_container_width=True,
    disabled=[c for c in editable.columns if c not in ["Actual Date (SA input)", "Notes"]],
    column_config={
        "Actual Date (SA input)": st.column_config.DateColumn(),
        "Notes": st.column_config.TextColumn()
    }
)

if st.button("💾 Save Changes"):
    write_sheet(OUT_SHEET, edited)
    st.success("Saved successfully")
