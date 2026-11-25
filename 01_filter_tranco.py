# Step 1: the most popular .cz domains from Tranco list GQ38K.
# 3,700 domains reach down to rank ~706,000, so all banks in the sample are included.
# Output: data/processed/cz_top.csv (Rank, Domain)

import pandas as pd

TOP_N = 3700  # jtbank.cz (the last bank we need) is the 3,688th .cz domain

raw_df = pd.read_csv("data/raw/top-1m.csv", header=None, names=["Rank", "Domain"])
cz_df = raw_df[raw_df["Domain"].str.endswith(".cz")].head(TOP_N)

cz_df.to_csv("data/processed/cz_top.csv", index=False, encoding="utf-8-sig")
print(f"Saved {len(cz_df)} .cz domains (down to rank {cz_df['Rank'].max()})")