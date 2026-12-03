"""06_results.py – tables for the paper (RQ1–RQ3).

Inputs : data/processed/banner_codes.xlsx      (manual coding V1–V7)
         data/analysis/summary_by_site.csv     (from 05_classify.py)
         data/analysis/third_party_domains.csv
         data/analysis/tracker_cookies.csv
Output : data/results/results.xlsx  (one sheet per table)
"""
from pathlib import Path
import pandas as pd

ANALYSIS = Path("data/analysis")
OUT = Path("data/results")
OUT.mkdir(parents=True, exist_ok=True)
SECTORS = ["news", "ecommerce", "banking", "public"]
GRANTED = {"G101", "G110", "G111"}  # Google Consent Mode: ad_storage or analytics_storage granted


def read(name):
    return pd.read_csv(ANALYSIS / name, encoding="utf-8-sig")


tables = {}


def save(df, name):
    tables[name] = df
    print(f"\n=== {name} ===")
    print(df.to_string(index=False))


def by_sector(df, func):
    """Apply func to each sector and to all sites; return one table."""
    rows = [{"Sector": s, **func(df[df["Sector"] == s])} for s in SECTORS]
    rows.append({"Sector": "total", **func(df)})
    return pd.DataFrame(rows)


def granted(value):
    return bool(set(str(value).split()) & GRANTED)


# ---------- load and join ----------
codes = pd.read_excel("data/processed/banner_codes.xlsx")
codes = codes[codes["Role"] == "sample"]
for col in ["V3_clicks_to_accept", "V4_clicks_to_reject", "V7_contrast_ratio"]:
    codes[col] = pd.to_numeric(codes[col], errors="coerce")  # "na" -> NaN

summary = read("summary_by_site.csv")
wide = summary.pivot(index="SiteID",
                     columns="phase",
                     values=["tracker_domains", "tracker_cookies", "google_consent"])
wide.columns = [f"{v}_{p}" for v, p in wide.columns]
sites = codes.merge(wide.reset_index(), on="SiteID")
for p in ["before", "after_reload"]:
    sites[f"granted_{p}"] = sites[f"google_consent_{p}"].apply(granted)
    for v in ["tracker_domains", "tracker_cookies"]:
        sites[f"{v}_{p}"] = sites[f"{v}_{p}"].astype(int)

choice = sites[sites["V1_banner_type"] == "consent_choice"]  # sites where refusal was possible

# ---------- RQ1: banner design ----------
save(by_sector(sites, lambda d: {
    "sites": len(d),
    "consent_choice": (d["V1_banner_type"] == "consent_choice").sum(),
    "pay_or_consent": (d["V1_banner_type"] == "pay_or_consent").sum(),
    "notice_only": (d["V1_banner_type"] == "notice_only").sum(),
    "no_banner": (d["V1_banner_type"] == "no_banner").sum(),
}), "rq1_banner_types")

save(by_sector(choice, lambda d: {
    "sites": len(d),
    "reject_first_layer": (d["V2_reject_first_layer"] == "y").sum(),
    "median_clicks_reject": d["V4_clicks_to_reject"].median(),
    "max_clicks_reject": d["V4_clicks_to_reject"].max(),
    "median_clicks_accept": d["V3_clicks_to_accept"].median(),
    "reject_more_clicks": (d["V4_clicks_to_reject"] > d["V3_clicks_to_accept"]).sum(),
    "reject_button": (d["V5_reject_style"] == "button").sum(),
    "reject_link": d["V5_reject_style"].isin(["link", "link_in_text"]).sum(),
    "different_fill": (d["V6_different_fill"] == "y").sum(),
    "low_contrast": (d["V7_low_contrast_reject"] == "y").sum(),
    "median_contrast": d["V7_contrast_ratio"].median(),
}), "rq1_banner_design")

# ---------- RQ2: tracking before any choice (all 40 sites) ----------
save(by_sector(sites, lambda d: {
    "sites": len(d),
    "with_tracker_domain": (d["tracker_domains_before"] > 0).sum(),
    "median_tracker_domains": d["tracker_domains_before"].median(),
    "max_tracker_domains": d["tracker_domains_before"].max(),
    "with_tracker_cookie": (d["tracker_cookies_before"] > 0).sum(),
    "median_tracker_cookies": d["tracker_cookies_before"].median(),
    "google_granted": d["granted_before"].sum(),
}), "rq2_before_choice")

# ---------- RQ3: tracking after refusal (consent_choice only) ----------
save(by_sector(choice, lambda d: {
    "sites": len(d),
    "with_tracker_domain_before": (d["tracker_domains_before"] > 0).sum(),
    "with_tracker_domain_after": (d["tracker_domains_after_reload"] > 0).sum(),
    "median_domains_before": d["tracker_domains_before"].median(),
    "median_domains_after": d["tracker_domains_after_reload"].median(),
    "with_tracker_cookie_after": (d["tracker_cookies_after_reload"] > 0).sum(),
    "google_granted_after": d["granted_after_reload"].sum(),
}), "rq3_after_refusal")

# tracker cookies after refusal: already set before the choice (kept) or newly set
ck = read("tracker_cookies.csv")
ck["key"] = ck["name"] + "|" + ck["domain"]
rows = []
for sid in choice["SiteID"]:
    before = set(ck[(ck["SiteID"] == sid) & (ck["phase"] == "before")]["key"])
    after = set(ck[(ck["SiteID"] == sid) & (ck["phase"] == "after_reload")]["key"])
    if after:
        rows.append({"SiteID": sid, "cookies_after": len(after),
                     "kept_from_before": len(after & before), "new_after_refusal": len(after - before)})
save(pd.DataFrame(rows), "rq3_cookies_kept_vs_new")

# ---------- who tracks: companies and Disconnect categories ----------
tp = read("third_party_domains.csv")
tp = tp[tp["tracker"] == True]
before = tp[tp["phase"] == "before"]
after = tp[tp["phase"] == "after_reload"]
in_choice = lambda d: d[d["SiteID"].isin(choice["SiteID"])]
sites_per_company = lambda d: d.groupby("company")["SiteID"].nunique()

companies = (sites_per_company(before).sort_values(ascending=False).head(10)
             .rename("all_sites_before").reset_index())
# same 28 consent_choice sites in both columns, so before vs after refusal is comparable
companies["choice_sites_before"] = companies["company"].map(sites_per_company(in_choice(before))).fillna(0).astype(int)
companies["choice_sites_after_refusal"] = companies["company"].map(sites_per_company(in_choice(after))).fillna(0).astype(int)
save(companies, "top_companies")

categories = (before.groupby(["category", "Sector"])["SiteID"].nunique()
              .unstack(fill_value=0).reindex(columns=SECTORS, fill_value=0).reset_index())
save(categories, "categories_by_sector")

# ---------- per-site table (appendix) ----------
cols = ["SiteID", "Sector", "Domain", "V1_banner_type", "V2_reject_first_layer", "V4_clicks_to_reject",
        "V5_reject_style", "V7_contrast_ratio", "tracker_domains_before", "tracker_domains_after_reload",
        "tracker_cookies_before", "tracker_cookies_after_reload", "google_consent_before", "google_consent_after_reload"]
tables["per_site"] = sites[cols]

with pd.ExcelWriter(OUT / "results.xlsx") as writer:
    for name, df in tables.items():
        df.to_excel(writer, sheet_name=name, index=False)
print(f"\nSaved {len(tables)} tables to {OUT}/results.xlsx")