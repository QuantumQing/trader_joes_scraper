#!/usr/bin/env python3.11
"""
Trader Joe's Scraper v5 - Selenium Edition
Fixed version with proper product limit enforcement and error handling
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
OUTPUT_FILE = "C:/misc/trader_joes_scraper_v2/trader_joes_food_test.csv"
HEADERS = ["name", "price", "serving_size_g", "calories", "total_fat_g", "total_carbs_g", "protein_g"]

# Helper function to extract nutritional value from the nutrition facts section
def get_nutrition_value(driver, label_text, default="0"):
    """
    Extract nutrition value from the nutrition facts table.
    Based on the screenshot, the structure shows labels like "Total Fat", "Total Carbohydrate", "Protein"
    with values like "0 g", "41 g", "4 g" in the AMOUNT column.
    """
    try:
        # The nutrition facts appear to be in a structured table/list format
        # Look for the exact label text and extract the amount value
        
        selectors_to_try = [
            # Strategy 1: Find th with scope="row" containing label, get following td sibling
            f"//th[@scope='row' and normalize-space(text())='{label_text}']/following-sibling::td[1]",
            # Strategy 2: Find th containing label text, get next td
            f"//th[normalize-space(text())='{label_text}']/following-sibling::td[1]",
            # Strategy 3: Find row with th containing label, get first td
            f"//tr[th[normalize-space(text())='{label_text}']]/td[1]",
            # Strategy 4: More flexible - find row containing label text in th
            f"//tr[.//th[normalize-space()='{label_text}']]/td[1]",
            # Strategy 5: Look for label in any th, get sibling td
            f"//th[contains(text(), '{label_text}')]/following-sibling::td[1]",
            # Strategy 6: Generic table cell approach
            f"//td[normalize-space(text())='{label_text}']/following-sibling::td[1]",
        ]
        
        for idx, selector in enumerate(selectors_to_try):
            try:
                element = driver.find_element(By.XPATH, selector)
                value_text = element.text.strip()
                
                # Extract number from formats like: "41 g", "4g", "0 g", "15%"
                # First try to match number followed by 'g'
                match = re.search(r'(\d+\.?\d*)\s*g', value_text, re.IGNORECASE)
                if match:
                    # print(f"  [DEBUG] Found {label_text} using strategy {idx+1}: {match.group(1)}g from text '{value_text}'")
                    return match.group(1)
                
                # If no 'g', try to extract any number
                match = re.search(r'(\d+\.?\d*)', value_text)
                if match:
                    # print(f"  [DEBUG] Found {label_text} using strategy {idx+1}: {match.group(1)} (no unit) from text '{value_text}'")
                    return match.group(1)
            except Exception as e:
                # print(f"  [DEBUG] Strategy {idx+1} failed for {label_text}: {str(e)[:50]}")
                continue
        
        # print(f"  [DEBUG] All strategies failed for {label_text}, returning default: {default}")
        return default
    except Exception as e:
        # print(f"Debug: Exception in get_nutrition_value for '{label_text}': {e}")
        return default

def scrape_trader_joes():
    # Configuration
    max_products_to_scrape = None  # None = scrape all products
    
    # Rate limiting configuration (to avoid being blocked)
    DELAY_BETWEEN_PRODUCTS = (3, 6)  # Random delay between 3-6 seconds
    DELAY_BETWEEN_PAGES = (5, 8)     # Random delay between 5-8 seconds
    
    # Setup Chrome options
    chrome_options = Options()
    chrome_options.add_argument("--headless")  # Run in background
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("--disable-notifications")
    chrome_options.add_argument("--disable-popup-blocking")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")  # Avoid detection
    chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=chrome_options
    )
    wait = WebDriverWait(driver, 30)
    
    try:
        print("\n" + "=" * 70)
        print(" " * 15 + "TRADER JOE'S SCRAPER - PRODUCTION MODE")
        print("=" * 70)
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Target: {'ALL PRODUCTS' if max_products_to_scrape is None else f'{max_products_to_scrape} products'}")
        print(f"Output: {OUTPUT_FILE}")
        print(f"Rate Limiting: {DELAY_BETWEEN_PRODUCTS[0]}-{DELAY_BETWEEN_PRODUCTS[1]}s between products")
        print("=" * 70 + "\n")
        
        print(f"\n[STEP 1] Navigating to {START_URL}")
        driver.get(START_URL)
        print(f"[SUCCESS] Page loaded. Title: {driver.title}")
        time.sleep(2)

        # Handle cookie consent
        print("\n[STEP 2] Checking for cookie consent popup...")
        try:
            cookie_button = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//button[contains(., 'Got It')]"))
            )
            cookie_button.click()
            print("[SUCCESS] Clicked 'Got It' for cookies.")
            time.sleep(2)
        except Exception as e:
            print(f"[INFO] No cookie consent button found (this is normal if already accepted)")

        # Handle newsletter popup
        print("\n[STEP 3] Checking for newsletter popup...")
        try:
            newsletter_close_selectors = [
                (By.CSS_SELECTOR, "button[aria-label='close']"),
                (By.CSS_SELECTOR, "button[aria-label='Close Dialog']"),
                (By.CSS_SELECTOR, "button[data-testid='popup-close-button']")
            ]
            popup_closed = False
            for selector in newsletter_close_selectors:
                try:
                    newsletter_button = WebDriverWait(driver, 5).until(
                        EC.element_to_be_clickable(selector)
                    )
                    newsletter_button.click()
                    print("[SUCCESS] Closed newsletter pop-up.")
                    time.sleep(1)
                    popup_closed = True
                    break
                except:
                    pass
            if not popup_closed:
                print("[INFO] No newsletter popup found")
        except Exception as e:
            pass

        products_data = []
        product_count = 0
        start_time = datetime.now()
        
        print("STARTING PRODUCT SCRAPING...")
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
                    # Wait longer and try multiple selectors
                    time.sleep(3)  # Give page time to load
                    wait.until(
                        EC.presence_of_element_located((By.XPATH, "//a[contains(@href, '/home/products/pdp/')]"))
                    )
                    pass  # Products found
                except Exception as e:
                    print(f"[PAGE {current_page_num}] No products found. Ending scrape.")
                    break
                
                product_link_elements = driver.find_elements(By.XPATH, "//a[contains(@href, '/home/products/pdp/')]")
                
                if not product_link_elements:
                    print(f"[PAGE {current_page_num}] No products found. Ending scrape.")
                    break
                
                print(f"[PAGE {current_page_num}/74] Found {len(product_link_elements)} product links")

                product_urls_on_this_page_view = []
                for link_element in product_link_elements:
                    href = link_element.get_attribute("href")
                    if href and "/home/products/pdp/" in href:
                        full_url = href if href.startswith("http") else BASE_URL + href
                        
                        # Check if the link has a product title
                        try:
                            link_text_element = link_element.find_element(By.XPATH, ".//h3 | .//p[contains(@class, 'title')]")
                            if link_text_element and link_text_element.text.strip():
                                if full_url not in processed_urls_overall:
                                    product_urls_on_this_page_view.append(full_url)
                        except:
                            if full_url not in processed_urls_overall:
                                product_urls_on_this_page_view.append(full_url)
                
                if not product_urls_on_this_page_view:
                    print(f"[PAGE {current_page_num}] No new products. Moving to next page...")
                    current_page_num += 1
                    continue

                print(f"[PAGE {current_page_num}/74] Scraping {len(product_urls_on_this_page_view)} new products...")

                for idx, product_url in enumerate(product_urls_on_this_page_view, 1):
                    if product_url in processed_urls_overall:
                        continue
                    
                    # Check if we've reached the maximum (if set)
                    if max_products_to_scrape and product_count >= max_products_to_scrape:
                        break
                    
                    processed_urls_overall.add(product_url)
                    
                    # Open product page in new window
                    driver.execute_script("window.open('');")
                    driver.switch_to.window(driver.window_handles[-1])
                    
                    try:
                        driver.get(product_url)
                        time.sleep(1)  # Brief pause for page load
                        
                        # Extract product name
                        try:
                            name_element = driver.find_element(By.CSS_SELECTOR, "h1[class*='ProductDetails_main__title']")
                            name = name_element.text.strip()
                        except:
                            name = "N/A"
                        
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
                        
                        # Scroll to load nutrition info
                        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                        time.sleep(1)
                        driver.execute_script("window.scrollTo(0, document.body.scrollHeight/2);")
                        time.sleep(1)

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
                        
                        # Extract nutrition table values
                        # Scroll to nutrition facts section to ensure it's loaded
                        try:
                            nutrition_section = driver.find_element(By.XPATH, "//h2[contains(text(), 'Nutrition Facts')] | //div[contains(@class, 'nutrition')] | //*[contains(text(), 'Nutrition Facts')]")
                            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", nutrition_section)
                            time.sleep(1)
                        except:
                            pass  # Some products may not have nutrition facts
                        
                        # Extract nutrition values
                        total_fat_g = get_nutrition_value(driver, "Total Fat")
                        total_carbs_g = get_nutrition_value(driver, "Total Carbohydrate")
                        protein_g = get_nutrition_value(driver, "Protein")
                        

                        if name != "N/A" and name:
                            product_info = {
                                "name": name,
                                "price": price,
                                "serving_size_g": serving_size_g,
                                "calories": calories,
                                "total_fat_g": total_fat_g,
                                "total_carbs_g": total_carbs_g,
                                "protein_g": protein_g
                            }
                            products_data.append(product_info)
                            writer.writerow(product_info)
                            f.flush()
                            product_count += 1
                            
                            # Progress update every 10 products
                            if product_count % 10 == 0:
                                elapsed = (datetime.now() - start_time).total_seconds()
                                rate = product_count / elapsed * 60  # products per minute
                                print(f"\n>>> Progress: {product_count} products scraped | {rate:.1f} products/min")
                            
                            # Print concise status
                            print(f"  [{product_count}] {name[:50]}")
                            
                            # Check if we've reached the maximum number of products to scrape
                            if max_products_to_scrape and product_count >= max_products_to_scrape:
                                print(f"\n{'='*70}")
                                print(f"REACHED TARGET: {max_products_to_scrape} products scraped!")
                                print(f"{'='*70}")
                                driver.close()
                                driver.switch_to.window(driver.window_handles[0])
                                break

                    except Exception as e:
                        print(f"  [ERROR] {str(e)[:80]}")
                    finally:
                        # Close product window and switch back to main window
                        if len(driver.window_handles) > 1:
                            driver.close()
                            driver.switch_to.window(driver.window_handles[0])

                    # Smart rate limiting - random delay to appear more human
                    delay = random.uniform(*DELAY_BETWEEN_PRODUCTS)
                    time.sleep(delay)
                
                # Check if we've reached the maximum number of products after processing this page
                if max_products_to_scrape and product_count >= max_products_to_scrape:
                    print(f"\nStopping - target reached")
                    break

                # Delay between pages to avoid rate limiting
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
