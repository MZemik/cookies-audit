# Step 2: Cloudflare content categories for the most popular .cz domains (cross-check only).
# Free plan: 100 Intel API calls per month -> bulk requests, resume from earlier runs,
# stop at the first error.
# Input:  data/processed/cz_top.csv (Rank, Domain)
#         data/processed/cloudflare_categories.csv (results of earlier runs, if any)
# Output: data/processed/cloudflare_categories.csv (Rank, Domain, Categories, SuperCategories)

import os
import time
import requests
import pandas as pd
from dotenv import load_dotenv

BATCH_SIZE = 100   # domains per bulk request (100 is confirmed to work)
TEST_RUN = True    # True = only one batch; set to False when the test works
OUTPUT = "data/processed/cloudflare_categories.csv"

load_dotenv()
account = os.getenv("CLOUDFLARE_ACCOUNT_ID")
headers = {"Authorization": f"Bearer {os.getenv('CLOUDFLARE_API_TOKEN')}"}
url = f"https://api.cloudflare.com/client/v4/accounts/{account}/intel/domain/bulk"


def unique(names):
    """Remove duplicates, keep the original order."""
    return list(dict.fromkeys(names))


def parse(item):
    """Split one domain's categories into subcategories and supercategories."""
    categories = item.get("content_categories") or []
    subs = unique(c["name"] for c in categories if "super_category_id" in c)
    supers = unique(c["name"] for c in categories if "super_category_id" not in c)
    return "; ".join(subs), "; ".join(supers)


df = pd.read_csv("data/processed/cz_top.csv", encoding="utf-8-sig")

# Results from earlier runs (keep only domains that were really checked)
results = {}
if os.path.exists(OUTPUT):
    old = pd.read_csv(OUTPUT, encoding="utf-8-sig", keep_default_na=False)
    old = old[old["Categories"] != "NOT CHECKED"]
    results = {d: (c, s) for d, c, s in zip(old["Domain"], old["Categories"], old["SuperCategories"])}

todo = [d for d in df["Domain"] if d not in results]
if TEST_RUN:
    todo = todo[:BATCH_SIZE]
print(f"Already done: {len(results)}, to check now: {len(todo)}", flush=True)

calls = 0
for i in range(0, len(todo), BATCH_SIZE):
    batch = todo[i:i + BATCH_SIZE]
    print(f"Batch {i // BATCH_SIZE + 1}: {batch[0]} ... {batch[-1]}", flush=True)

    # the domain parameter is repeated: ?domain=a&domain=b
    response = requests.get(url, params=[("domain", d) for d in batch], headers=headers)
    calls += 1

    if not response.ok:
        print(f"Request failed ({response.status_code}) - stopping to save the monthly quota.")
        print(response.text[:500])
        break

    for item in response.json().get("result") or []:
        results[item.get("domain")] = parse(item)

    time.sleep(0.5)  # be polite to the API

# Save everything, mark domains we did not get to
rows = []
for rank, domain in zip(df["Rank"], df["Domain"]):
    categories, supers = results.get(domain, ("NOT CHECKED", ""))
    rows.append({"Rank": rank, "Domain": domain, "Categories": categories, "SuperCategories": supers})

result = pd.DataFrame(rows)
result.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

print(f"\nAPI calls used in this run: {calls}")
print(f"Domains with a result: {(result['Categories'] != 'NOT CHECKED').sum()} of {len(result)}")
print("Without a category:", (result["Categories"] == "").sum())
print("Not checked:", (result["Categories"] == "NOT CHECKED").sum())