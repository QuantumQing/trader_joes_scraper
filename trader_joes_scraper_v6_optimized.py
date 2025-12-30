#!/usr/bin/env python3.11
"""
Trader Joe's Scraper v6 - Optimized Edition
Major performance improvements:
- Uses single browser tab (no window switching)
- Reduced delays (1-2s between products)
- Better error handling
- Faster navigation
"""
import csv
import re
import sys
import time
import random
from datetime import datetime

# Check if Selenium is installed
try:
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from webdriver_manager.chrome import ChromeDriverManager
except ImportError:
    print("Error: Selenium not installed. Run: pip install selenium webdriver-manager")
    sys.exit(1)

BASE_URL = "https://www.traderjoes.com"
START_URL = "https://www.traderjoes.com/home/products/category/food-8"
OUTPUT_FILE = "C:/misc/trader_joes_scraper_v2/trader_joes_food_optimized.csv"
HEADERS = ["name", "price", "serving_size_g", "calories", "total_fat_g", "total_carbs_g", "protein_g"]

# Helper function to extract nutritional value from the nutrition facts section
def get_nutrition_value(driver, label_text, default="0"):
    """
    Extract nutrition value from the nutrition facts table.
    """
    try:
        selectors_to_try = [
            f"//th[@scope='row' and normalize-space(text())='{label_text}']/following-sibling::td[1]",
            f"//th[normalize-space(text())='{label_text}']/following-sibling::td[1]",
            f"//tr[th[normalize-space(text())='{label_text}']]/td[1]",
            f"//tr[.//th[normalize-space()='{label_text}']]/td[1]",
            f"//th[contains(text(), '{label_text}')]/following-sibling::td[1]",
        ]
        
        for selector in selectors_to_try:
            try:
                element = driver.find_element(By.XPATH, selector)
                value_text = element.text.strip()
                
                # Extract number from formats like: "41 g", "4g", "0 g"
                match = re.search(r'(\d+\.?\d*)\s*g', value_text, re.IGNORECASE)
                if match:
                    return match.group(1)
                
                # If no 'g', try to extract any number
                match = re.search(r'(\d+\.?\d*)', value_text)
                if match:
                    return match.group(1)
            except:
                continue
        
        return default
    except:
        return default

def scrape_product_details(driver, product_url, product_num):
    """
    Scrape details from a single product page.
    Returns dict with product info or None if failed.
    """
    try:
        driver.get(product_url)
        time.sleep(1.5)  # Increased wait time to avoid being blocked
        
        # Extract product name
        try:
            name_element = driver.find_element(By.CSS_SELECTOR, "h1[class*='ProductDetails_main__title']")
            name = name_element.text.strip()
            print(f"  [{product_num}] Scraping: {name[:60]}")
        except Exception as e:
            print(f"  [{product_num}] ERROR: Could not find product name - {str(e)[:50]}")
            return None  # Skip if no name found
        
        # Extract price
        price = "N/A"
        try:
            price_element = driver.find_element(By.XPATH, "//p[contains(@class, 'ProductPrice_productPrice__price')] | //span[contains(@class, 'ProductPrice_productPrice__price')]")
            price_spans = price_element.find_elements(By.TAG_NAME, "span")
            if price_spans:
                price = price_spans[0].text.strip()
            else:
                price = price_element.text.strip()
        except:
            pass
        
        # Single scroll to load all content
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(0.8)  # Increased wait after scroll

        # Extract serving size
        serving_size_g = "0"
        try:
            serving_size_label = driver.find_element(By.XPATH, "//div[contains(@class, 'Item_characteristics__title') and normalize-space(.)='serving size']")
            serving_size_value = serving_size_label.find_element(By.XPATH, "./following-sibling::div[contains(@class, 'Item_characteristics__text')]")
            serving_size_text = serving_size_value.text.strip()
            serving_size_g_match = re.search(r'\((\d*\.?\d+)g\)', serving_size_text, re.IGNORECASE)
            if serving_size_g_match:
                serving_size_g = serving_size_g_match.group(1)
        except:
            pass
        
        # Extract calories
        calories = "0"
        try:
            calories_label = driver.find_element(By.XPATH, "//div[contains(@class, 'Item_characteristics__title') and normalize-space(.)='calories per serving']")
            calories_value = calories_label.find_element(By.XPATH, "./following-sibling::div[contains(@class, 'Item_characteristics__text')]")
            calories_text = calories_value.text.strip()
            calories_match = re.search(r"(\d+)", calories_text)
            if calories_match:
                calories = calories_match.group(1)
        except:
            pass
        
        # Extract nutrition values
        total_fat_g = get_nutrition_value(driver, "Total Fat")
        total_carbs_g = get_nutrition_value(driver, "Total Carbohydrate")
        protein_g = get_nutrition_value(driver, "Protein")
        
        return {
            "name": name,
            "price": price,
            "serving_size_g": serving_size_g,
            "calories": calories,
            "total_fat_g": total_fat_g,
            "total_carbs_g": total_carbs_g,
            "protein_g": protein_g
        }
        print(f"      ✓ Written to CSV: {name[:50]}")
        return product_info
    except Exception as e:
        print(f"  [ERROR] Failed to scrape product: {str(e)[:80]}")
        return None

def scrape_trader_joes():
    # Configuration
    max_products_to_scrape = None  # None = scrape all products
    
    # Rate limiting - increased to avoid being blocked
    DELAY_BETWEEN_PRODUCTS = (2, 4)  # Increased to avoid connection resets
    DELAY_BETWEEN_PAGES = (4, 7)     # Increased to avoid being blocked
    
    # Setup Chrome options
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("--disable-notifications")
    chrome_options.add_argument("--disable-popup-blocking")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    # Performance optimizations
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.page_load_strategy = 'eager'  # Don't wait for all resources
    
    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=chrome_options
    )
    wait = WebDriverWait(driver, 15)  # Reduced from 30
    
    try:
        print("\n" + "=" * 70)
        print(" " * 10 + "TRADER JOE'S SCRAPER - OPTIMIZED VERSION")
        print("=" * 70)
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Target: {'ALL PRODUCTS' if max_products_to_scrape is None else f'{max_products_to_scrape} products'}")
        print(f"Output: {OUTPUT_FILE}")
        print(f"Rate Limiting: {DELAY_BETWEEN_PRODUCTS[0]}-{DELAY_BETWEEN_PRODUCTS[1]}s between products")
        print("=" * 70 + "\n")
        
        print(f"\n[STEP 1] Navigating to {START_URL}")
        driver.get(START_URL)
        print(f"[SUCCESS] Page loaded. Title: {driver.title}")
        time.sleep(1)

        # Handle cookie consent
        print("\n[STEP 2] Checking for cookie consent popup...")
        try:
            cookie_button = WebDriverWait(driver, 5).until(
                EC.element_to_be_clickable((By.XPATH, "//button[contains(., 'Got It')]"))
            )
            cookie_button.click()
            print("[SUCCESS] Clicked 'Got It' for cookies.")
            time.sleep(1)
        except:
            print(f"[INFO] No cookie consent button found")

        # Handle newsletter popup
        print("\n[STEP 3] Checking for newsletter popup...")
        try:
            newsletter_close_selectors = [
                (By.CSS_SELECTOR, "button[aria-label='close']"),
                (By.CSS_SELECTOR, "button[aria-label='Close Dialog']"),
                (By.CSS_SELECTOR, "button[data-testid='popup-close-button']")
            ]
            for selector in newsletter_close_selectors:
                try:
                    newsletter_button = WebDriverWait(driver, 3).until(
                        EC.element_to_be_clickable(selector)
                    )
                    newsletter_button.click()
                    print("[SUCCESS] Closed newsletter pop-up.")
                    time.sleep(0.5)
                    break
                except:
                    pass
        except:
            pass

        products_data = []
        product_count = 0
        start_time = datetime.now()
        
        print("\nSTARTING PRODUCT SCRAPING...")
        print("-" * 70)

        with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=HEADERS)
            writer.writeheader()

            current_page_num = 1
            processed_urls_overall = set()

            while current_page_num <= 74:
                page_url = f"{START_URL}?filters=%7B%22page%22%3A{current_page_num}%7D"
                print(f"\n[PAGE {current_page_num}/74] Loading...")
                driver.get(page_url)
                
                try:
                    time.sleep(1.5)  # Reduced wait time
                    wait.until(
                        EC.presence_of_element_located((By.XPATH, "//a[contains(@href, '/home/products/pdp/')]"))
                    )
                except Exception as e:
                    print(f"[PAGE {current_page_num}] No products found. Ending scrape.")
                    break
                
                product_link_elements = driver.find_elements(By.XPATH, "//a[contains(@href, '/home/products/pdp/')]")
                
                if not product_link_elements:
                    print(f"[PAGE {current_page_num}] No products found. Ending scrape.")
                    break
                
                print(f"[PAGE {current_page_num}/74] Found {len(product_link_elements)} product links")

                # Collect unique product URLs from this page
                product_urls_on_this_page = []
                for link_element in product_link_elements:
                    href = link_element.get_attribute("href")
                    if href and "/home/products/pdp/" in href:
                        full_url = href if href.startswith("http") else BASE_URL + href
                        
                        # Check if the link has a product title
                        try:
                            link_text_element = link_element.find_element(By.XPATH, ".//h3 | .//p[contains(@class, 'title')]")
                            if link_text_element and link_text_element.text.strip():
                                if full_url not in processed_urls_overall:
                                    product_urls_on_this_page.append(full_url)
                        except:
                            if full_url not in processed_urls_overall:
                                product_urls_on_this_page.append(full_url)
                
                # Remove duplicates while preserving order
                product_urls_on_this_page = list(dict.fromkeys(product_urls_on_this_page))
                
                if not product_urls_on_this_page:
                    print(f"[PAGE {current_page_num}] No new products. Moving to next page...")
                    current_page_num += 1
                    continue

                print(f"[PAGE {current_page_num}/74] Scraping {len(product_urls_on_this_page)} new products...")

                for idx, product_url in enumerate(product_urls_on_this_page, 1):
                    if product_url in processed_urls_overall:
                        continue
                    
                    # Check if we've reached the maximum (if set)
                    if max_products_to_scrape and product_count >= max_products_to_scrape:
                        break
                    
                    processed_urls_overall.add(product_url)
                    
                    # Scrape product details with retry logic
                    max_retries = 3
                    product_info = None
                    
                    for retry in range(max_retries):
                        try:
                            product_info = scrape_product_details(driver, product_url, product_count + 1)
                            if product_info:
                                break
                        except Exception as e:
                            if retry < max_retries - 1:
                                print(f"      Retry {retry + 1}/{max_retries} after error: {str(e)[:50]}")
                                time.sleep(3)
                            else:
                                print(f"      Failed after {max_retries} retries")
                    
                    if product_info:
                        products_data.append(product_info)
                        writer.writerow(product_info)
                        f.flush()
                        product_count += 1
                        
                        # Progress update every 10 products
                        if product_count % 10 == 0:
                            elapsed = (datetime.now() - start_time).total_seconds()
                            rate = product_count / elapsed * 60  # products per minute
                            estimated_total_time = (74 * 15 / rate) if rate > 0 else 0
                            print(f"\n>>> Progress: {product_count} products | {rate:.1f}/min | Est. total: {estimated_total_time:.0f} min\n")
                        
                        # Check if we've reached the maximum
                        if max_products_to_scrape and product_count >= max_products_to_scrape:
                            print(f"\n{'='*70}")
                            print(f"REACHED TARGET: {max_products_to_scrape} products scraped!")
                            print(f"{'='*70}")
                            break

                    # Smart rate limiting - random delay
                    delay = random.uniform(*DELAY_BETWEEN_PRODUCTS)
                    time.sleep(delay)
                
                # Check if we've reached the maximum after processing this page
                if max_products_to_scrape and product_count >= max_products_to_scrape:
                    print(f"\nStopping - target reached")
                    break

                # Delay between pages
                if current_page_num < 74:
                    page_delay = random.uniform(*DELAY_BETWEEN_PAGES)
                    print(f"  Pausing {page_delay:.1f}s before next page...")
                    time.sleep(page_delay)
                
                current_page_num += 1

        elapsed_time = (datetime.now() - start_time).total_seconds()
        print(f"\n{'='*70}")
        print(f"SCRAPING COMPLETE")
        print(f"{'='*70}")
        print(f"Total products scraped: {len(products_data)}")
        print(f"Time elapsed: {elapsed_time/60:.1f} minutes")
        print(f"Average rate: {len(products_data)/(elapsed_time/60):.1f} products/minute")
        print(f"Output file: {OUTPUT_FILE}")
        print(f"Completed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*70}\n")
        return products_data
        
    finally:
        driver.quit()

if __name__ == "__main__":
    scraped_data = scrape_trader_joes()
