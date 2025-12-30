# Trader Joe's Web Scraper

A Python tool to scrape Trader Joe's website for product information, pricing, and nutritional facts.

## Features

- Scrapes Trader Joe's food product listings
- Extracts product names, prices, and nutritional information including:
  - Serving size
  - Calories
  - Total fat
  - Total carbohydrates
  - Protein
- Outputs data to a CSV file for easy analysis

## Requirements

- Python 3.11 or higher
- Playwright for Python
- Other standard Python libraries: csv, re, time

## Installation

1. Clone this repository:
```bash
git clone https://github.com/yourusername/trader-joes-scraper.git
cd trader-joes-scraper
```

2. Install required packages:
```bash
pip install playwright
playwright install chromium
```

## Usage

1. Edit the configuration variables at the top of the script to adjust output location and scraping parameters:
```python
# Configuration variables
OUTPUT_FILE = "trader_joes_food.csv"  # Update with your preferred output location
max_products_to_scrape = 5  # Default is limited for testing; increase or remove limit for full scraping
```

2. Run the scraper:
```bash
python trader_joes_scraper.py
```

3. Check the generated CSV file for the scraped data.

## Customization

- Adjust the `max_products_to_scrape` variable to control how many products to scrape (set to a higher number for full scraping)
- Modify the `time.sleep()` delay to avoid potential rate limiting
- Update the number of pages to scrape by changing the condition in the `while current_page_num <= 74:` loop

## Notes

- This scraper is designed to respect the website's structure and avoid aggressive scraping that could cause issues
- The script handles common obstacles like cookie consent banners and newsletter popups
- Detailed console output shows progress and any errors encountered during scraping

## Disclaimer

This tool is for educational purposes only. Be sure to review Trader Joe's terms of service before use. Web scraping may be against the terms of service of some websites.

## License

[MIT License](LICENSE)
