# Trader Joe's Product Scraper

A robust, Python-based web scraper built with Selenium to extract product information, pricing, and nutrition facts from the Trader Joe's website.

## Features

- **Automated Data Collection:** Scrapes product names, prices, serving sizes, calories, and detailed macronutrients (Fat, Carbs, Protein).
- **Resilient Navigation:** Handles pagination, dynamic loading, cookie consent popups, and newsletters automatically.
- **Optimized Performance:** Uses a single browser session with efficient navigation strategies to minimize overhead.
- **Rate Limiting:** Implements random delays to respect server load and avoid IP bans.
- **Export to CSV:** Automatically saves data to a structured CSV file.

## Prerequisites

- Python 3.8+
- Google Chrome installed

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/QuantumQing/trader_joes_scraper.git
   cd trader_joes_scraper
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

Run the scraper with default settings (scrapes all food products):
```bash
python trader_joes_scraper.py
```

### Options

- Limit the number of products (useful for testing):
  ```bash
  python trader_joes_scraper.py --limit 10
  ```

- Save to a custom file:
  ```bash
  python trader_joes_scraper.py --output my_data.csv
  ```

- Run in visible browser mode (debug mode):
  ```bash
  python trader_joes_scraper.py --no-headless
  ```

## Output Format

The scraper generates a CSV file with the following columns:
- `name`: Product Name
- `price`: Current Price
- `serving_size_g`: Serving size in grams
- `calories`: Calories per serving
- `total_fat_g`: Total Fat (g)
- `total_carbs_g`: Total Carbohydrates (g)
- `protein_g`: Protein (g)

## Disclaimer

This tool is for educational purposes only. Please respect the terms of service of the website you are scraping.