#!/usr/bin/env python3.11
import csv
import re
import time
from playwright.sync_api import sync_playwright

BASE_URL = "https://www.traderjoes.com"
START_URL = "https://www.traderjoes.com/home/products/category/food-8"
OUTPUT_FILE = "C:/misc/trader_joes_scraper_v2/trader_joes_food.csv"
HEADERS = ["name", "price", "size", "serving_size_g", "calories", "total_fat_g", "total_carbs_g", "protein_g"]

# Helper function to extract nutritional value from the table structure
def get_nutrition_value_from_table(page, label_text, default="0"):
    try:
        # Find the table cell (td) containing the label_text
        label_cell = page.query_selector(f"//table[contains(@class, 'Item_table')]//td[normalize-space(.)='{label_text}']")
        if label_cell:
            # The value is in the next table cell (sibling td)
            value_cell = label_cell.query_selector("xpath=./following-sibling::td[1]")
            if value_cell:
                value_text = value_cell.get_attribute('title') or value_cell.inner_text() # Prefer title attribute if present, as it often has cleaner value
                value_text = value_text.strip()
                match = re.search(r"([\d\.]+)", value_text) # Extracts numbers, including decimals
                return match.group(1) if match else default
        return default
    except Exception as e:
        # print(f"Debug: Exception in get_nutrition_value_from_table for 	'{label_text}	': {e}")
        return default

def scrape_trader_joes():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        
        page.goto(START_URL, wait_until="networkidle")
        print(f"Navigated to {START_URL}")

        try:
            cookie_button = page.query_selector("button:has-text('Got It')")
            if cookie_button and cookie_button.is_visible():
                print("Attempting to click cookie button...")
                cookie_button.click(timeout=5000)
                print("Clicked 'Got It' for cookies.")
                page.wait_for_load_state("networkidle", timeout=10000)
            else:
                print("Cookie button not immediately visible or not found.")
        except Exception as e:
            print(f"Cookie consent button not found or error: {e}")

        try:
            # More specific selector for the newsletter pop-up close button if it exists
            # This often has a specific aria-label or is an icon within a dialog
            newsletter_close_button = page.query_selector("button[aria-label='close']") # Common aria-label
            if not newsletter_close_button:
                 newsletter_close_button = page.query_selector("button[aria-label='Close Dialog']")
            if not newsletter_close_button:
                 newsletter_close_button = page.query_selector("button[data-testid='popup-close-button']") # Example test id           
            if newsletter_close_button and newsletter_close_button.is_visible():
                print("Attempting to close newsletter pop-up...")
                newsletter_close_button.click()
                print("Closed a pop-up.")
                page.wait_for_timeout(2000) # Wait for pop-up to disappear
            else:
                print("Newsletter pop-up close button not found or not visible within timeout.")
        except Exception as e:
            print(f"Pop-up close button not found or error: {e}")

        products_data = []
        product_count = 0
        max_products_to_scrape = 5 # For testing

        with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=HEADERS)
            writer.writeheader()

            current_page_num = 1
            processed_urls_overall = set()

            while True:
                print(f"Scraping page {current_page_num}...")
                try:
                    page.wait_for_selector("//a[contains(@href, '/home/products/pdp/')][.//h3 or .//p[contains(@class, 'title')]]", timeout=30000)
                except Exception:
                    print("Product links with h3 or title class not found, trying broader selector.")
                    page.wait_for_selector("//a[contains(@href, '/home/products/pdp/')]", timeout=30000)
                
                product_link_elements = page.query_selector_all("//a[contains(@href, '/home/products/pdp/')]" )
                
                if not product_link_elements:
                    print("No more product links found on this page.")
                    break

                product_urls_on_this_page_view = []
                for link_element in product_link_elements:
                    href = link_element.get_attribute("href")
                    if href and href.startswith("/home/products/pdp/"):
                        full_url = BASE_URL + href
                        # Check if the link seems to be a genuine product link (e.g., has a product name-like text)
                        # This is a heuristic to avoid non-product pdp links if any
                        link_text_element = link_element.query_selector("h3, p[class*='ProductCard_card__title'], div[class*='ProductCard_card__title'], span[class*='ProductCard_card__title']")
                        if link_text_element and link_text_element.inner_text().strip():
                            if full_url not in processed_urls_overall:
                                product_urls_on_this_page_view.append(full_url)
                        elif not link_text_element: # If no specific title element, take it if it's unique
                            if full_url not in processed_urls_overall:
                                product_urls_on_this_page_view.append(full_url)
                
                if not product_urls_on_this_page_view:
                    print("No new unique product links found in current view. Assuming end of products or no more new items.")
                    break

                print(f"Found {len(product_urls_on_this_page_view)} new unique product URLs to scrape from page {current_page_num}.")

                for product_url in product_urls_on_this_page_view:
                    print(f"Scraping product: {product_url}")
                    processed_urls_overall.add(product_url)
                    product_page = browser.new_page()
                    try:
                        product_page.goto(product_url, wait_until="networkidle")
                        
                        name_element = product_page.query_selector("h1[class*='ProductDetails_main__title']")
                        name = name_element.inner_text().strip() if name_element else "N/A"
                        
                        # Refined price and size extraction
                        # Selector for the parent <p> or <span> containing both price and size
                        price_size_container_selector = "//p[contains(@class, 'ProductPrice_productPrice__price')] | //span[contains(@class, 'ProductPrice_productPrice__price')]"
                        
                        price = "N/A"
                        size = "N/A"

                        price_size_container = product_page.query_selector(price_size_container_selector)
                        if price_size_container:
                            # Try to get text from child spans if they exist, as per observed structure for <p> containers
                            # This is common: <p class="..."><span>$price</span><span>/size</span></p>
                            price_span_el = None
                            size_span_el = None
                            if price_size_container.evaluate("element => element.tagName") == "P":
                                price_span_el = price_size_container.query_selector("span:nth-child(1)")
                                size_span_el = price_size_container.query_selector("span:nth-child(2)")

                            if price_span_el and size_span_el:
                                price_from_span = price_span_el.text_content().strip()
                                size_text_from_span = size_span_el.text_content().strip()
                                
                                if price_from_span and not price_from_span.isspace():
                                    price = price_from_span
                                
                                if size_text_from_span.startswith("/"):
                                    size_candidate = size_text_from_span[1:].strip()
                                    if size_candidate and not size_candidate.isspace():
                                        size = size_candidate
                                elif size_text_from_span and not size_text_from_span.isspace(): # If no slash, but text exists
                                    # This might be the size directly, or part of a different structure
                                    # For now, assume it could be the size if price was already found
                                    if price != "N/A": # Only assign if price is already sensible
                                         size = size_text_from_span
                                
                            else: # Fallback: use text_content of the container and split by "/"
                                full_text = price_size_container.text_content().strip()
                                if "/" in full_text:
                                    parts = full_text.split("/", 1)
                                    price_candidate = parts[0].strip()
                                    if price_candidate and not price_candidate.isspace():
                                        price = price_candidate
                                    
                                    if len(parts) > 1:
                                        size_candidate = parts[1].strip()
                                        if size_candidate and not size_candidate.isspace():
                                            size = size_candidate
                                elif full_text and not full_text.isspace(): # No slash, but text exists, assume it's price
                                    price = full_text
                        
                        # Final cleanup: if anything is empty string, make it N/A
                        if not price or price.isspace(): price = "N/A"
                        if not size or size.isspace(): size = "N/A"

                        product_page.evaluate("window.scrollTo(0, document.body.scrollHeight);")
                        product_page.wait_for_timeout(1500)
                        product_page.evaluate("window.scrollTo(0, document.body.scrollHeight/2);") 
                        product_page.wait_for_timeout(1500)

                        # Serving size extraction based on new structure
                        serving_size_g = "0"
                        serving_size_label_element = product_page.query_selector("//div[contains(@class, 'Item_characteristics__title') and normalize-space(.)='serving size']")
                        if serving_size_label_element:
                            serving_size_value_element = serving_size_label_element.query_selector("xpath=./following-sibling::div[contains(@class, 'Item_characteristics__text')]")
                            if serving_size_value_element:
                                serving_size_text = serving_size_value_element.inner_text().strip()
                                serving_size_g_match = re.search(r'\((\d*\.?\d+)g\)', serving_size_text, re.IGNORECASE)
                                if serving_size_g_match:
                                    serving_size_g = serving_size_g_match.group(1)
                        
                        # Calories extraction based on new structure
                        calories = "0"
                        calories_label_element = product_page.query_selector("//div[contains(@class, 'Item_characteristics__title') and normalize-space(.)='calories per serving']")
                        if calories_label_element:
                            calories_value_element = calories_label_element.query_selector("xpath=./following-sibling::div[contains(@class, 'Item_characteristics__text')]")
                            if calories_value_element:
                                calories_text = calories_value_element.inner_text().strip()
                                calories_match = re.search(r"(\d+)", calories_text)
                                if calories_match:
                                    calories = calories_match.group(1)
                        
                        total_fat_g = get_nutrition_value_from_table(product_page, "Total Fat")
                        total_carbs_g = get_nutrition_value_from_table(product_page, "Total Carbohydrate")
                        protein_g = get_nutrition_value_from_table(product_page, "Protein")

                        if name != "N/A" and name: # Filter out entries with N/A or empty names
                            product_info = {
                                "name": name,
                                "price": price,
                                "size": size,
                                "serving_size_g": serving_size_g,
                                "calories": calories,
                                "total_fat_g": total_fat_g,
                                "total_carbs_g": total_carbs_g,
                                "protein_g": protein_g
                            }
                            products_data.append(product_info)
                            writer.writerow(product_info)
                            print(f"Scraped: {name} - Price: {price}, Size: {size}, Calories: {calories}, Fat: {total_fat_g}g, Carbs: {total_carbs_g}g, Protein: {protein_g}g, Serving: {serving_size_g}g")
                            product_count += 1
                        else:
                            print(f"Skipped product with N/A name at URL: {product_url}")

                    except Exception as e:
                        print(f"Error scraping product {product_url}: {e}")
                    finally:
                        product_page.close()

                try:
                    load_more_button = page.query_selector("button:has-text('Load More')")
                    if load_more_button and load_more_button.is_enabled():
                        print("Clicking 'Load More' button...")
                        load_more_button.click()
                        page.wait_for_timeout(5000)
                        page.wait_for_load_state("networkidle", timeout=60000)
                        current_page_num +=1 
                    else:
                        print("No 'Load More' button found or it's not enabled. Assuming end of products.")
                        break 
                except Exception as e:
                    print(f"Error clicking 'Load More' or no more pages: {e}")
                    break

        browser.close()
        print(f"Scraping complete. {len(products_data)} products written to {OUTPUT_FILE}")
        return products_data

if __name__ == "__main__":
    scraped_data = scrape_trader_joes()
