# 05_classify.py
"""
Step 5: classify third-party requests and cookies recorded by 04_audit.py (Disconnect list).

Rules
  third party     the request's registrable domain (e.g. google-analytics.com) differs from
                  the site's own domain(s) (Domain and AuditURL in sample.csv)
  tracker         a third-party domain on the Disconnect list in a tracking category
                  (Advertising, Analytics, Social, Fingerprinting, Cryptomining)
  tracker cookie  a cookie whose domain is a third party listed on Disconnect
                  (same rule as for requests; no list of cookie names)
  Google consent  value of the gcs parameter sent to Google tags
                  (G100 = everything denied; G101, G110, G111 = something granted)

Only sites with a DONE file are analysed. The phase after_reject is kept in the
output files but not printed, as it is not analysed. The printed overview covers all
sites; after_reload is a refusal only where the banner allowed one (RQ3 subset and
final tables are produced by 06_results.py, which uses the banner coding).

Inputs:  data/processed/sample.csv
         data/collection/requests.csv, cookies.csv, <SiteID>/DONE
         data/raw/disconnect_services.json
Outputs (data/analysis/):
         summary_by_site.csv      one row per site x phase -> main analysis table
         third_party_domains.csv  one row per site x phase x third-party domain
         tracker_cookies.csv      every tracker cookie
         list_info.json           hash of the Disconnect file used
"""

import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
import tldextract

SAMPLE = Path("data/processed/sample.csv")
COLLECTION = Path("data/collection")
DISCONNECT = Path("data/raw/disconnect_services.json")
OUT = Path("data/analysis")

PHASES = ["before", "after_reject", "after_reload"]
REPORTED = ["before", "after_reload"]

# Disconnect categories counted as tracking (not: Content, ConsentManagers, Anti-fraud, Email)
TRACKER_CATEGORIES = {"Advertising", "Analytics", "Social", "FingerprintingInvasive",
                      "FingerprintingGeneral", "Cryptomining"}

# Bundled public suffix list -> no download, reproducible
extract = tldextract.TLDExtract(suffix_list_urls=())


def reg_domain(host):
    """Registrable domain: www.alza.cz -> alza.cz, msp.gov.cz -> gov.cz."""
    return extract((host or "").lower().lstrip(".")).top_domain_under_public_suffix


def load_disconnect():
    """domain -> (category, company) for the tracking categories."""
    services = json.loads(DISCONNECT.read_text(encoding="utf-8"))
    domains = {}
    for category, entries in services["categories"].items():
        if category in TRACKER_CATEGORIES:
            for entry in entries:
                for company, props in entry.items():
                    for value in props.values():
                        if isinstance(value, list):
                            for d in value:
                                domains.setdefault(d.lower(), (category, company))
    return domains


def lookup(host, domains):
    """(category, company) if the host or a parent domain is listed, else None
    (a.b.tracker.com matches tracker.com)."""
    parts = (host or "").lower().lstrip(".").split(".")
    for i in range(len(parts) - 1):
        hit = domains.get(".".join(parts[i:]))
        if hit:
            return hit
    return None


def gcs(url):
    values = parse_qs(urlparse(url).query).get("gcs")
    return values[0] if values else ""


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    # 1) Sites: only complete ones, with their own registrable domains
    sample = pd.read_csv(SAMPLE, encoding="utf-8-sig")
    sample = sample[sample["SiteID"].map(lambda s: (COLLECTION / s / "DONE").exists())]
    own = {r.SiteID: {reg_domain(r.Domain), reg_domain(r.AuditURL)} for r in sample.itertuples()}
    sector = dict(zip(sample["SiteID"], sample["Sector"]))
    domain = dict(zip(sample["SiteID"], sample["Domain"]))

    # 2) Disconnect list
    disconnect = load_disconnect()
    (OUT / "list_info.json").write_text(json.dumps({
        "file": DISCONNECT.name,
        "sha256": hashlib.sha256(DISCONNECT.read_bytes()).hexdigest(),
        "tracker_domains": len(disconnect)}, indent=2))
    print(f"Sites: {len(sample)} | Disconnect tracker domains: {len(disconnect)}")

    # 3) Requests: Google consent signal (all requests) and third-party domains
    req = pd.read_csv(COLLECTION / "requests.csv", encoding="utf-8", keep_default_na=False)
    req = req[req["SiteID"].isin(own)].copy()
    req["gcs"] = req["url"].map(gcs)
    req["reg_domain"] = req["host"].map(reg_domain)
    req["third_party"] = [d != "" and d not in own[s]          # "" = e.g. invalid hosts
                          for s, d in zip(req["SiteID"], req["reg_domain"])]

    third = req[req["third_party"]].copy()
    hits = third["host"].map(lambda h: lookup(h, disconnect))
    third["category"] = hits.map(lambda x: x[0] if x else "")
    third["company"] = hits.map(lambda x: x[1] if x else "")

    tp = (third.groupby(["SiteID", "phase", "reg_domain"])
               .agg(requests=("url", "size"), example_host=("host", "first"),
                    category=("category", "max"), company=("company", "max"))
               .reset_index())
    tp["tracker"] = tp["category"] != ""
    tp.insert(1, "Sector", tp["SiteID"].map(sector))
    tp.to_csv(OUT / "third_party_domains.csv", index=False, encoding="utf-8-sig")

    # 4) Cookies of trackers
    ck = pd.read_csv(COLLECTION / "cookies.csv", encoding="utf-8", keep_default_na=False)
    ck = ck[ck["SiteID"].isin(own)].copy()
    ck["third_party"] = [reg_domain(d) not in own[s] for s, d in zip(ck["SiteID"], ck["domain"])]
    hits = ck["domain"].map(lambda d: lookup(d, disconnect))
    ck["company"] = hits.map(lambda x: x[1] if x else "")
    tc = ck[ck["third_party"] & (ck["company"] != "")]
    tc[["SiteID", "phase", "name", "domain", "company", "expires"]].to_csv(
        OUT / "tracker_cookies.csv", index=False, encoding="utf-8-sig")

    # 5) Summary: one row per site x phase
    rows = []
    for sid in sample["SiteID"]:
        for phase in PHASES:
            d = tp[(tp["SiteID"] == sid) & (tp["phase"] == phase)]
            t = d[d["tracker"]]
            r = req[(req["SiteID"] == sid) & (req["phase"] == phase)]
            rows.append({
                "SiteID": sid, "Sector": sector[sid], "Domain": domain[sid], "phase": phase,
                "requests": len(r),
                "third_party_domains": len(d),
                "tracker_domains": len(t),
                "tracker_cookies": int(((tc["SiteID"] == sid) & (tc["phase"] == phase)).sum()),
                "google_consent": " ".join(sorted(set(r["gcs"]) - {""})),
                "tracker_domain_list": " ".join(sorted(t["reg_domain"])),
            })
    summary = pd.DataFrame(rows)
    summary.to_csv(OUT / "summary_by_site.csv", index=False, encoding="utf-8-sig")

    # 6) Print: per site, then per sector
    rep = summary[summary["phase"].isin(REPORTED)]
    per_site = rep.pivot_table(index=["Sector", "SiteID", "Domain"], columns="phase",
                               values=["tracker_domains", "tracker_cookies"], aggfunc="first")
    per_site.columns = [f"{v}_{p}" for v, p in per_site.columns]
    per_site = per_site[[f"{v}_{p}" for v in ("tracker_domains", "tracker_cookies") for p in REPORTED]]
    consent = rep.pivot_table(index=["Sector", "SiteID", "Domain"], columns="phase",
                              values="google_consent", aggfunc="first")
    per_site["google_before"] = consent["before"]
    per_site["google_after_reload"] = consent["after_reload"]
    sectors = sorted(sample["Sector"].unique())
    pd.set_option("display.width", 200)
    print("\nTracker domains and tracker cookies per site (Disconnect only; all sites -")
    print("after_reload = after refusal only where refusal was possible):")
    print(per_site.to_string())

    print("\nSites with at least one tracker domain (per sector):")
    print(rep[rep["tracker_domains"] > 0].groupby(["Sector", "phase"])["SiteID"].nunique()
          .unstack(fill_value=0).reindex(index=sectors, columns=REPORTED, fill_value=0).to_string())

    print("\nSites with at least one tracker cookie (per sector):")
    print(rep[rep["tracker_cookies"] > 0].groupby(["Sector", "phase"])["SiteID"].nunique()
          .unstack(fill_value=0).reindex(index=sectors, columns=REPORTED, fill_value=0).to_string())

    print("\nMedian number of tracker domains per site:")
    print(rep.groupby(["Sector", "phase"])["tracker_domains"].median()
          .unstack().reindex(columns=REPORTED).to_string())
    print(f"\nOutputs written to {OUT}/")


if __name__ == "__main__":
    main()