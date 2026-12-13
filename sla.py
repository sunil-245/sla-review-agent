"""All SLA figures are calculated here, in plain code. The AI never does the counting."""
import pandas as pd

REQUIRED = ["Portfolio", "Ticket Number", "Application CI", "Opened Date", "SLA Breached", "Elapsed Hours"]
OPTIONAL = ["Team", "Opened Time", "Priority", "SLA Target Hours", "State", "Breach Reason"]
# If your SNOW export uses other headings, map them here: {"their heading": "heading above"}
ALIASES = {"Number": "Ticket Number", "Configuration item": "Application CI"}


def read_one(file):
    df = pd.read_excel(file, sheet_name="Tickets")
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns=ALIASES).dropna(how="all")
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{file}: missing columns " + ", ".join(missing))
    return df


def load_folder(files):
    """Combine the monthly files. For a repeated ticket, the later file name wins."""
    return clean(pd.concat([read_one(f) for f in files], ignore_index=True))


def load(file):
    return clean(read_one(file))


def clean(df):
    """Return (clean tickets, list of data-quality notes)."""
    for c in OPTIONAL:
        if c not in df.columns:
            df[c] = None
    notes = []
    for c in ["Portfolio", "Team", "Application CI", "Priority"]:
        df[c] = df[c].fillna("Unknown").astype(str).str.strip()

    dup = df["Ticket Number"].notna() & df.duplicated("Ticket Number", keep="last")
    if dup.any():
        notes.append(f"{dup.sum()} duplicate ticket rows removed (last row kept).")
        df = df[~dup]

    df["Opened Date"] = pd.to_datetime(df["Opened Date"], errors="coerce")
    bad = df["Opened Date"].isna()
    if bad.any():
        notes.append(f"{bad.sum()} rows excluded: Opened Date is blank or unreadable.")
        df = df[~bad]

    flag = df["SLA Breached"].astype(str).str.strip().str.lower()
    df["Breached"] = flag.map({"yes": True, "y": True, "no": False, "n": False})
    bad = df["Breached"].isna()
    if bad.any():
        notes.append(f"{bad.sum()} rows excluded: SLA Breached is not Yes or No.")
        df = df[~bad]
    df["Breached"] = df["Breached"].astype(bool)

    df["Elapsed Hours"] = pd.to_numeric(df["Elapsed Hours"], errors="coerce")
    target = pd.to_numeric(df["SLA Target Hours"], errors="coerce")
    clash = target.notna() & df["Elapsed Hours"].notna() & ((df["Elapsed Hours"] > target) != df["Breached"])
    if clash.any():
        notes.append(f"{clash.sum()} tickets where the Yes/No flag disagrees with elapsed vs target hours. "
                     "The Yes/No flag is used; please check these (SNOW may pause the SLA clock).")
    return df, notes


def window(df, as_of, months=6):
    """Last N complete calendar months before the month of as_of."""
    end = pd.Timestamp(as_of).normalize().replace(day=1)
    start = end - pd.DateOffset(months=months)
    return df[(df["Opened Date"] >= start) & (df["Opened Date"] < end)], start, end - pd.Timedelta(days=1)


def summary(df, by):
    g = df.groupby(by)
    out = pd.DataFrame({
        "Tickets": g.size(),
        "Missed": g["Breached"].sum().astype(int),
        "Avg Elapsed Hours": g["Elapsed Hours"].mean().round(1),
    })
    out["Missed %"] = (100 * out["Missed"] / out["Tickets"]).round(1)
    return out.reset_index().sort_values(["Missed %", "Missed"], ascending=False)


def monthly(df):
    """Missed % by month and portfolio. Blank means no tickets that month."""
    m = df.assign(Month=df["Opened Date"].dt.strftime("%Y-%m"))
    return (m.pivot_table(index="Month", columns="Portfolio", values="Breached", aggfunc="mean") * 100).round(1)


def insights(df, end):
    """Plain-English findings, all counted by code."""
    missed = df[df["Breached"]]
    if missed.empty:
        return ["No SLA misses in this selection."]
    out = []
    t = summary(df, ["Portfolio", "Team"]).sort_values(["Missed", "Missed %"], ascending=False)
    top = t[t["Missed"] == t["Missed"].max()]
    out.append(f"Most misses: {', '.join(top['Team'])} ({top['Missed'].iloc[0]} each)." if len(top) > 1 else
               f"Most misses: {top['Team'].iloc[0]} ({top['Missed'].iloc[0]} of {top['Tickets'].iloc[0]} tickets).")
    cut = end.replace(day=1) - pd.DateOffset(months=2)
    new, old = df[df["Opened Date"] >= cut], df[df["Opened Date"] < cut]
    if new["Opened Date"].dt.to_period("M").nunique() == 3 and old["Opened Date"].dt.to_period("M").nunique() == 3:
        out.append(f"Missed rate: {100 * old['Breached'].mean():.1f}% in the earlier 3 months, "
                   f"{100 * new['Breached'].mean():.1f}% in the latest 3.")
    for col, label in [("Application CI", "Application with most misses"),
                       ("Priority", "Priority with most misses"), ("Breach Reason", "Most common recorded reason")]:
        c = missed[col].dropna().value_counts()
        if len(c):
            names = ", ".join(map(str, c[c == c.max()].index))
            out.append(f"{label}: {names} ({c.max()} of {len(missed)} misses).")
    return out
