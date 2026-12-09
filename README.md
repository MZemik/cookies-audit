# Does "Reject" Really Mean Reject? – Cookie consent audit of Czech websites

Code and data for the seminar paper *Does 'Reject' Really Mean Reject? An Audit of Cookie Consent Banners and Tracking on Popular Czech Websites* (Matěj Zemánek, External Data and Information Sources, Prague University of Economics and Business, 2026).

The study audits 40 popular Czech websites (news, e-commerce, banking, public sector): how easy it is to refuse cookies, and whether the websites contact trackers before any choice and after refusal. Data were collected on 27 November 2026.

## Scripts

| Script | What it does |
|---|---|
| `01_filter_tranco.py` | Extracts the most popular .cz domains from the Tranco list (ID GQ38K) |
| `02_cloudflare_categories.py` | Adds Cloudflare content categories (needs a Cloudflare API token in `.env`) |
| `03_select_sample.py` | Selects 10 websites per sector according to written sector definitions |
| `04_audit.py` | Visits each website in Chrome (Playwright), records traffic before any choice and after a manual refusal |
| `05_classify.py` | Classifies third-party domains and cookies as trackers using the Disconnect list |
| `06_results.py` | Joins tracking data with the banner coding and creates the result tables |
| `07_figures.py` | Creates the figures used in the paper |

Run them in this order with [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv run 01_filter_tranco.py
```

Inputs that are not included must be downloaded into `data/raw/`: the Tranco list [GQ38K](https://tranco-list.eu/list/GQ38K) as `top-1m.csv` and the Disconnect list [`services.json`](https://github.com/disconnectme/disconnect-tracking-protection) (commit `7a9e2be`). Step 4 requires Google Chrome and a person to refuse cookies on each website.

## Public data

The `public_data/` folder contains:

- `sample.csv` – the audited websites (plus one reserve per sector)
- `banner_codes.xlsx` – manual coding of the consent banners (variables V1–V7, see Appendix B of the paper)
- `results.xlsx` – all result tables, including per-site results
- `fig1_banner_types.png`, `fig2_trackers_before_after.png`, `fig3_top_companies.png` – figures created by `07_figures.py`

Raw network recordings (HAR files), cookies and screenshots are not published, because they may contain identifiers assigned to the measurement browser.
