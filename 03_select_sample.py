# 03_select_sample.py
# Step 3: select the sample of websites for the cookie audit.
#
# Candidates:
#   - news, ecommerce, public: the 300 highest-ranked .cz domains in Tranco GQ38K
#     whose Cloudflare category matches the sector (data/processed/cloudflare_categories.csv),
#     minus domains excluded by the written sector definitions (EXCLUDE below)
#   - banking: banks and branches of foreign banks listed by the Czech National Bank
#     that offer current accounts to the public (BANKS below)
# Rule: in each sector, the 10 highest-ranked eligible domains (Tranco) form the sample,
#       the 11th is the replacement.
# Inputs:  data/processed/cloudflare_categories.csv, data/raw/top-1m.csv
# Outputs: data/processed/sample.csv, data/processed/excluded.csv

import pandas as pd

N_SAMPLE = 10
N_RESERVE = 1
SECTORS = ["news", "ecommerce", "banking", "public"]

# Cloudflare categories that make a domain a candidate for each sector
SECTOR_CATEGORIES = {
    "news": ["News & Media"],
    "ecommerce": ["Ecommerce", "Auctions & Marketplaces"],
    "public": ["Politics, Advocacy, and Government-Related", "Government/Legal"],
}

# Candidates excluded by the written sector definitions
EXCLUDE = {
    # news = general and economic news outlets, incl. tabloid dailies
    "seznam.cz": "search engine / portal",
    "centrum.cz": "web portal",
    "volny.cz": "web portal",
    "livescore.cz": "sports results",
    "sport.cz": "sports news",
    "hokej.cz": "sports news",
    "eurofotbal.cz": "sports news",
    "windguru.cz": "weather forecast",
    "in-pocasi.cz": "weather forecast",
    "ceskatelevize.cz": "broadcaster homepage",
    "zive.cz": "specialised (technology)",
    "antee.cz": "web hosting",
    "toplist.cz": "web analytics service",
    "szn.cz": "technical domain",
    # ecommerce = online retailers selling their own goods
    "allegro.cz": "marketplace (third-party sellers)",
    "vinted.cz": "marketplace (consumer-to-consumer)",
    "aukro.cz": "marketplace / auctions",
    "bazos.cz": "classified ads",
    "sbazar.cz": "classified ads",
    "heureka.cz": "price comparison",
    "glami.cz": "price comparison",
    # public = website operator listed in the register of public authorities (SOVM)
    "allwyn.cz": "lottery operator, not a public authority",
    "chmi.cz": "operator not in the OVM register (state-funded institute)",
    "nkp.cz": "operator not in the OVM register (national library)",
    "dpp.cz": "public transport company, not a public authority",
    "zakonyprolidi.cz": "private legal database",
    "hlidacstatu.cz": "NGO",
    "raby.cz": "redirects to historie.cz (history magazine), not a public authority",
    "hrad.cz": "operated by Prague Castle Administration, not in the OVM register",
}

# Banks and branches of foreign banks listed by the Czech National Bank (CNB),
# retrieved 3 Nov 2026. Value: None = eligible, otherwise the reason for exclusion.
BANKS = {
    "fio.cz": None,
    "csob.cz": None,
    "csas.cz": None,
    "rb.cz": None,
    "kb.cz": None,
    "moneta.cz": None,
    "airbank.cz": None,
    "mbank.cz": None,
    "unicreditbank.cz": None,
    "trinitybank.cz": None,
    "creditas.cz": None,
    "partnersbanka.cz": None,
    "jtbank.cz": "private banking (no retail current accounts)",
    "ceb.cz": "export bank (no retail customers)",
    "nrb.cz": "development bank (no retail customers)",
    "ppfbanka.cz": "corporate bank",
    "hypotecnibanka.cz": "mortgage bank (part of CSOB)",
    "rsts.cz": "building society",
    "burinka.cz": "building society",
    "modrapyramida.cz": "building society",
    "cmss.cz": "building society",
    "maxbanka.eu": "not a .cz domain",
}

# Domains redirecting to a new address (gov.cz migration, June 2026); the landing page is audited
REDIRECTS = {
    "justice.cz": "msp.gov.cz",
    "cssz.cz": "cssz.gov.cz",
    "mpsv.cz": "mpsv.gov.cz",
    "mzv.cz": "mzv.gov.cz",
    "uoou.cz": "uoou.gov.cz",
    "mfcr.cz": "mf.gov.cz",
    "mvcr.cz": "mv.gov.cz",
    "gov.cz": "portal.gov.cz",
    "cuzk.cz": "cuzk.gov.cz",
}

eligible_rows, excluded_rows = [], []

# --- 1. Candidates from Cloudflare categories ---
cf = pd.read_csv("data/processed/cloudflare_categories.csv", encoding="utf-8-sig", keep_default_na=False)
cf = cf[cf["Categories"] != "NOT CHECKED"]  # only the top 300 .cz domains have categories
cf["CategoryList"] = cf["Categories"].str.split("; ")

for sector, wanted in SECTOR_CATEGORIES.items():
    matches = cf[cf["CategoryList"].apply(lambda cats: any(c in wanted for c in cats))].sort_values("Rank")
    for _, site in matches.iterrows():
        if site["Domain"] in EXCLUDE:
            excluded_rows.append({"Sector": sector, "Rank": site["Rank"], "Domain": site["Domain"],
                                  "Cloudflare": site["Categories"], "Reason": EXCLUDE[site["Domain"]]})
        else:
            eligible_rows.append({"Sector": sector, "Rank": site["Rank"], "Domain": site["Domain"]})

# --- 2. Banks from the CNB list, ranked by Tranco ---
tranco = pd.read_csv("data/raw/top-1m.csv", header=None, names=["Rank", "Domain"])
ranks = dict(zip(tranco["Domain"], tranco["Rank"]))

for domain, reason in BANKS.items():
    rank = ranks.get(domain)
    if reason is None and rank is None:
        reason = "not in Tranco top 1M"
    if reason is None:
        eligible_rows.append({"Sector": "banking", "Rank": rank, "Domain": domain})
    else:
        excluded_rows.append({"Sector": "banking", "Rank": rank, "Domain": domain,
                              "Cloudflare": "", "Reason": reason})

eligible = pd.DataFrame(eligible_rows)

# --- 3. Selection rule ---
selected = []
for sector in SECTORS:
    top = eligible[eligible["Sector"] == sector].sort_values("Rank").head(N_SAMPLE + N_RESERVE)
    if len(top) < N_SAMPLE + N_RESERVE:
        print(f"Warning: only {len(top)} eligible domains in {sector}")
    for i, (_, site) in enumerate(top.iterrows()):
        selected.append({**site, "Role": "sample" if i < N_SAMPLE else "reserve"})

sample = pd.DataFrame(selected)
sample["Rank"] = sample["Rank"].astype(int)
sample["AuditURL"] = sample["Domain"].map(REDIRECTS).fillna(sample["Domain"])

# --- 4. Site IDs: S01-S40 for the sample, R01-R04 for replacements ---
is_sample = sample["Role"] == "sample"
sample.loc[is_sample, "SiteID"] = [f"S{i:02d}" for i in range(1, is_sample.sum() + 1)]
sample.loc[~is_sample, "SiteID"] = [f"R{i:02d}" for i in range(1, (~is_sample).sum() + 1)]
sample = sample[["SiteID", "Role", "Sector", "Rank", "Domain", "AuditURL"]]

# --- 5. Save ---
sample.to_csv("data/processed/sample.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(excluded_rows).to_csv("data/processed/excluded.csv", index=False, encoding="utf-8-sig")

print(sample.to_string(index=False))
print("\nPer sector:", sample.groupby(["Sector", "Role"]).size().to_dict())
print(f"Excluded: {len(excluded_rows)} domains -> data/processed/excluded.csv")