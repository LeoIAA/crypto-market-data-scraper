# Crypto Market Data Scraper

Automated crypto market data collector that scrapes live rankings, prices, and market caps from CoinMarketCap into a structured CSV for downstream analysis.

## Features

- Scrapes the full CoinMarketCap rankings table in one run
- Handles cookie/consent overlays automatically
- Manages lazy-loading by scrolling until all rows are visible
- Tries to load the maximum rows per page (All → 500 → 200 → 100)
- Outputs clean, structured CSV data ready for analysis

## Output Fields

| Field | Description |
|---|---|
| Rank | Market cap ranking |
| Name | Cryptocurrency name |
| Symbol | Ticker symbol |
| Price | Current price (USD) |
| 24h Change | % price change over 24 hours |
| 7d Change | % price change over 7 days |
| Market Cap | Total market capitalization |
| 24h Volume | Trading volume over 24 hours |
| Circulating Supply | Coins currently in circulation |

## Requirements

```
selenium
beautifulsoup4
```

Install with:

```bash
pip install selenium beautifulsoup4
```

You also need [ChromeDriver](https://chromedriver.chromium.org/) installed and matching your Chrome version.

## Usage

```bash
python scraper.py
```

A Chrome window will open, navigate to CoinMarketCap, load the full table, and close automatically. The data is saved to `coinmarketcap_data.csv` in the working directory.

To run headlessly (no browser window), uncomment this line in `scraper.py`:

```python
# options.add_argument("--headless=new")
```
