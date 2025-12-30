import csv
import time
import os
import re
from io import BytesIO
import numpy as np
from PIL import Image

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, TimeoutException # Added TimeoutException
from webdriver_manager.chrome import ChromeDriverManager

try:
    import cv2
    import pytesseract
    # Optional: If Tesseract is not in your PATH
    # pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe' # Windows example
except ImportError:
    print("Please install OpenCV and Pytesseract: pip install opencv-python pytesseract Pillow")
    print("Also ensure the Tesseract OCR engine is installed on your system.")
    exit()

# --- !!! USER ACTION REQUIRED: UPDATE THESE SELECTORS !!! ---
# Inspect the Trader Joe's website and update these.
# Examples are given, but they are LIKELY OUTDATED.

# Selector for the main container holding all product list items (the <ul>)
# Old XPath: "//div[contains(@class, 'ProductGrid_productGrid__')]"
# New based on screenshot: ul with class containing 'ProductList_productList__list'
PRODUCT_CARDS_CONTAINER_SELECTOR = (By.CSS_SELECTOR, "ul[class*='ProductList_productList__list']") # UPDATED

# CSS Selector for the individual product item (the <li> element)
# This will be used to find the root of each product card first.
PRODUCT_LIST_ITEM_SELECTOR = (By.CSS_SELECTOR, "li[class*='Productlist_productList__item__']") # UPDATED

# CSS Selector for the main title/link element WITHIN each product list item (<li>)
# We need to find the <a> tag inside the <li> that holds the name/link.
# Assuming a structure like <li...><a class="...ProductCard_card__title...">...</a></li>
# Keep the old title selector part but make it relative to the list item.
# This selector will be used *after* finding the <li> elements.
PRODUCT_CARD_TITLE_SELECTOR_INSIDE_ITEM = "a[class*='ProductCard_card__title']" # UPDATED - Relative selector

# CSS Selector for the price element relative to the product list item (<li>)
# Old: "span.ProductPrice_productPrice__price__3-50j"
# Assuming price is somewhere inside the <li>
PRICE_SELECTOR_RELATIVE = (By.CSS_SELECTOR, "span[class*='ProductPrice_productPrice__price__']") # Keep placeholder, VERIFY THIS by inspecting inside the <li>

# CSS Selector for the size element relative to the product list item (<li>)
# Old: "span.ProductPrice_productPrice__unit__2jvkA"
# Assuming size is somewhere inside the <li>
SIZE_SELECTOR_RELATIVE = (By.CSS_SELECTOR, "span[class*='ProductPrice_productPrice__unit__']") # Keep placeholder, VERIFY THIS by inspecting inside the <li>

# CSS Selector for the currently selected pagination item (VERIFY THIS by inspecting pagination)
# Old: "li.PaginationItem_paginationItem_selected_3BZC-"
PAGINATION_SELECTED_ITEM_SELECTOR = (By.CSS_SELECTOR, "li[class*='PaginationItem_paginationItem_selected']") # Keep placeholder, VERIFY THIS

# CSS Selector for the "next page" button/link in pagination (VERIFY THIS by inspecting pagination)
PAGINATION_NEXT_PAGE_SELECTOR_TEMPLATE = "li[class*='PaginationItem_paginationItem__']:not([class*='disabled']):not([class*='selected'])[aria-label='Go to page {}']" # Keep placeholder, VERIFY THIS
# --- END OF UPDATED SELECTORS ---

NUTRITION_FACTS_SELECTOR = (By.CSS_SELECTOR, "div[class*='NutritionFacts_nutritionFacts__']") # Seems stable


class TraderJoesScraper:
    def __init__(self, output_dir, headless=False, max_products=None, max_pages=None, zoom_level="100%"): # Default headless to False
        self.base_url = "https://www.traderjoes.com/home/products/category/food-8"
        self.output_dir = output_dir
        self.products = []
        self.headless = headless
        self.max_products = max_products
        self.max_pages = max_pages
        self.zoom_level = zoom_level # OCR works best at 100% or larger if text is small.
        self.setup_driver()

    def setup_driver(self):
        chrome_options = Options()
        if self.headless:
            chrome_options.add_argument("--headless")
        else: # Added for explicit non-headless troubleshooting
            print("Running in NON-HEADLESS mode. Browser window should be visible.")

        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--disable-notifications")
        chrome_options.add_argument("--disable-popup-blocking")
        chrome_options.add_argument("--start-maximized") # Helps with visibility
        chrome_options.add_argument('--log-level=1') # Reduce some console noise from Chrome
        self.driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=chrome_options
        )
        self.wait = WebDriverWait(self.driver, 20) # Increased default wait time

    def close_overlays(self):
        # Implement if overlays (like cookie banners) appear and block elements
        try:
            # Example: Cookie consent banner - UPDATE SELECTOR IF NEEDED
            cookie_button_selectors = [
                (By.XPATH, "//button[contains(text(), 'Accept Cookies') or contains(text(), 'Allow All') or contains(text(), 'Got it')]"),
                (By.CSS_SELECTOR, "button[id*='cookie'][class*='accept']"), # Add more specific selectors if you find them
            ]
            for selector in cookie_button_selectors:
                try:
                    overlay_button = WebDriverWait(self.driver, 5).until(EC.element_to_be_clickable(selector))
                    overlay_button.click()
                    print("Closed an overlay/cookie banner.")
                    time.sleep(1) # Wait for overlay to disappear
                    break # Exit loop if one button is found and clicked
                except TimeoutException:
                    pass # This specific overlay button not found
        except Exception as e:
            print(f"Error trying to close overlay: {e}")
        pass

    def scrape_products(self):
        """Scrape listing pages to extract product URLs, then visit each product detail page."""
        try:
            page = 1
            more_pages = True
            all_product_listings = [] # List to hold all dictionaries of product info
            products_scraped_count = 0

            while more_pages and (self.max_pages is None or page <= self.max_pages) and \
                  (self.max_products is None or products_scraped_count < self.max_products):

                current_url = f"{self.base_url}?filters=%7B%22page%22%3A{page}%7D" if page > 1 else self.base_url
                print(f"Navigating to listing page {page}: {current_url}")
                self.driver.get(current_url)

                print("Attempting to close overlays...")
                self.close_overlays() # Call close_overlays after page load

                product_list_items = [] # Will hold the <li> elements for the current page
                try:
                    # 1. Wait for the main product list container (the <ul>)
                    print(f"Waiting for product list container using: {PRODUCT_CARDS_CONTAINER_SELECTOR}")
                    product_container = WebDriverWait(self.driver, 20).until(
                        EC.presence_of_element_located(PRODUCT_CARDS_CONTAINER_SELECTOR)
                    )
                    print("Product list container found.") # Added confirmation

                    # *** NEW: Explicitly wait for the FIRST list item to appear WITHIN the container ***
                    # This ensures items have started loading before we try to grab them all.
                    # We use the PRODUCT_LIST_ITEM_SELECTOR directly here.
                    print(f"Waiting for the *first* list item (e.g., <li>) to appear within the container, using: {PRODUCT_LIST_ITEM_SELECTOR}")
                    # Ensure the context for this wait is the product_container itself
                    WebDriverWait(product_container, 15).until( 
                       EC.presence_of_element_located(PRODUCT_LIST_ITEM_SELECTOR) # Waits for any <li> matching selector *within* product_container
                    )
                    print("First list item confirmed present within container. Proceeding to find all items.")
                    # *** END NEW WAIT ***

                    # 2. Find all individual product list items (the <li> elements) within the container
                    # Now that we know at least one exists, find them all relative to the container
                    print(f"Searching for all product list items (<li>) using: {PRODUCT_LIST_ITEM_SELECTOR} relative to container.")
                    product_list_items = product_container.find_elements(*PRODUCT_LIST_ITEM_SELECTOR)


                except TimeoutException as e: # Catch specific timeout errors
                    print(f"\nTimeout Exception details during product list item search: {e}\n") # Print the exception details more clearly
                    print(f"Timeout occurred. This likely means either the container or the first list item within it did not appear within the time limit.")
                    print(f"Container selector used: {PRODUCT_CARDS_CONTAINER_SELECTOR}")
                    print(f"List item selector used: {PRODUCT_LIST_ITEM_SELECTOR}")

                    # Add extra debugging: Check if container exists but items don't
                    try:
                        # Check if the container still exists on the page at this point
                        container_check_elements = self.driver.find_elements(*PRODUCT_CARDS_CONTAINER_SELECTOR)
                        if container_check_elements:
                            container_element_to_debug = container_check_elements[0]
                            print("DEBUG: Container element WAS found, but the first list item inside did NOT appear in time.")
                            # You could try getting the innerHTML of the container to see what's inside it at this point
                            # print("DEBUG: Container inner HTML (first 500 chars):")
                            # print(container_element_to_debug.get_attribute('innerHTML')[:500])
                            # Consider saving a screenshot focused on the container
                            # self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", container_element_to_debug)
                            # time.sleep(0.5)
                            # self.driver.save_screenshot(f"debug_page_{page}_container_found_no_items_timeout.png")
                            # print("Saved screenshot: debug_page_{page}_container_found_no_items_timeout.png")
                        else:
                             print("DEBUG: Container element itself was NOT found (or disappeared before this check). The container selector might be failing or too broad.")
                             # self.driver.save_screenshot(f"debug_page_{page}_no_container_at_timeout.png")
                    except Exception as inner_e:
                         print(f"Error during timeout debug check: {inner_e}")

                except Exception as e:
                    # Catch other errors during the finding process
                    print(f"An unexpected error occurred finding product list items on page {page}: {e}")
                    import traceback
                    traceback.print_exc() # Print full traceback for unexpected errors


                if not product_list_items:
                    print(f"No product list items (<li>) found on page {page}. Check selectors or end of results.")
                    if page == 1:
                         print("CRITICAL: No products found on the first page. Please verify selectors again.")
                    more_pages = False # Stop pagination if no items found
                    break # Exit the while loop for pages

                print(f"Found {len(product_list_items)} product list items (<li>) on listing page {page}")

                # Use the first item as a reference for pagination staleness check
                reference_item_for_staleness = product_list_items[0] if product_list_items else None

                # 3. Loop through each product list item (<li>) found
                for list_item_element in product_list_items:
                    # Check if we've reached the max product limit *before* processing
                    if self.max_products is not None and products_scraped_count >= self.max_products:
                        print(f"Reached max_products limit of {self.max_products}. Stopping collection.")
                        more_pages = False # Ensure we stop paginating
                        break # Exit the for loop processing items on this page

                    # The <li> element itself is the root container for this product's info
                    card_root = list_item_element

                    # Initialize variables for this product
                    name, url, price, item_size = "N/A", "", "N/A", "N/A"

                    try:
                        # 4. Find the title link (<a>) INSIDE the current list item (card_root)
                        # Use the relative selector defined earlier
                        card_title_element = card_root.find_element(By.CSS_SELECTOR, PRODUCT_CARD_TITLE_SELECTOR_INSIDE_ITEM)

                        # Extract name and URL from the title element
                        name = card_title_element.text.strip()
                        if not name: name = card_title_element.get_attribute('textContent').strip() # Fallback if .text fails
                        if not name: name = card_title_element.get_attribute('aria-label').strip() # Another fallback

                        url = card_title_element.get_attribute("href")
                        if not url: url = "" # Ensure URL is not None

                        # 5. Find price and size relative to the card_root (the <li>)
                        # Use the relative selectors defined earlier
                        try:
                            price = card_root.find_element(*PRICE_SELECTOR_RELATIVE).text.strip()
                        except NoSuchElementException:
                            pass # Price might genuinely be missing
                        try:
                            item_size = card_root.find_element(*SIZE_SELECTOR_RELATIVE).text.strip().replace('/', '').strip() # Clean size
                        except NoSuchElementException:
                            pass # Size might genuinely be missing

                        # 6. Store the extracted data if we have a valid name and URL
                        if url and name and name != "N/A":
                            product_data = {
                                "name": name,
                                "price": price,
                                "size": item_size,
                                "url": url
                            }
                            all_product_listings.append(product_data)
                            products_scraped_count += 1 # Increment count only for successfully added products
                            print(f"  Collected: {name} - {price} / {item_size} ({products_scraped_count}/{self.max_products or 'unlimited'})")
                        else:
                            pass

                    except NoSuchElementException:
                         print(f"  - Critical Error: Could not find title link inside <li> using selector '{PRODUCT_CARD_TITLE_SELECTOR_INSIDE_ITEM}'. Check this selector. Skipping item.")
                    except Exception as e:
                        print(f"  - Error extracting data from a list item (<li>): {str(e)}")

                # After processing all items on page, check if we need to break due to max_products limit
                if not more_pages:
                    break # Exit the while loop (pagination)

                # --- Pagination Logic ---
                if self.max_pages and page >= self.max_pages:
                    print(f"Reached max_pages limit of {self.max_pages}.")
                    more_pages = False
                    break 

                try:
                    print(f"Checking pagination. Current page processed: {page}.")
                    current_page_element = self.driver.find_element(*PAGINATION_SELECTED_ITEM_SELECTOR)
                    current_page_text = current_page_element.text.strip()
                    current_page_num_from_text = int(re.search(r'\d+', current_page_text).group()) if re.search(r'\d+', current_page_text) else page
                    print(f"Current selected page text: '{current_page_text}', parsed as: {current_page_num_from_text}")

                    next_page_num_to_click = current_page_num_from_text + 1
                    next_page_selector_str = PAGINATION_NEXT_PAGE_SELECTOR_TEMPLATE.format(next_page_num_to_click)
                    print(f"Looking for next page link using selector: {next_page_selector_str}")
                    next_page_link = self.driver.find_element(By.CSS_SELECTOR, next_page_selector_str)

                    print(f"Found next page link for page {next_page_num_to_click}. Clicking...")
                    self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", next_page_link) 
                    time.sleep(0.5) 
                    next_page_link.click() 
                    page += 1 

                    if reference_item_for_staleness:
                        print("Waiting for page content to refresh...")
                        WebDriverWait(self.driver, 15).until(EC.staleness_of(reference_item_for_staleness))
                    else:
                        print("No reference item for staleness, performing timed wait...")
                        time.sleep(5) 
                    print("Navigated to next page successfully.")

                except (NoSuchElementException, TimeoutException):
                    print(f"Could not find next page link or selected page item after page {page}. Assuming end of pagination.")
                    more_pages = False 
                except Exception as e:
                    print(f"Unexpected pagination error after page {page}: {str(e)}")
                    more_pages = False 

            # --- End of Pagination Loop ---
            print(f"\nFinished collecting product listings. Extracted {len(all_product_listings)} listings in total.")
            if not all_product_listings:
                print("No product listings were successfully extracted. Cannot proceed to details.")
                return 

            # --- Process Product Detail Pages ---
            print("\nStarting processing of product detail pages...")
            for i, prod_info in enumerate(all_product_listings):
                print(f"Processing detail {i+1}/{len(all_product_listings)} for: {prod_info['name']}")
                try:
                    self.driver.get(prod_info["url"])
                    self.close_overlays()
                    try:
                        WebDriverWait(self.driver, 15).until(
                            EC.presence_of_element_located(NUTRITION_FACTS_SELECTOR)
                        )
                        print("  - Nutrition facts section found.")
                    except TimeoutException:
                        print(f"  - Nutrition facts section not found for {prod_info['name']} after waiting. Will use defaults.")
                    
                    nutritional_data = self.extract_nutritional_info() 
                    prod_info.update(nutritional_data)
                    self.products.append(prod_info) 
                    print(f"  - Successfully scraped detail for {prod_info['name']}")
                    time.sleep(0.3) 
                except Exception as e:
                    print(f"  - Error processing detail page for {prod_info.get('name','Unknown Product')} at {prod_info.get('url', 'N/A')}: {str(e)}")
                    default_nutrition = {"serving_size_g": "0", "calories": "0", "total_fat_g": "0", "total_carbs_g": "0", "protein_g": "0"}
                    prod_info.update(default_nutrition)
                    self.products.append(prod_info)

            self.save_to_csv()
        except Exception as e:
            print(f"\nA critical error occurred during the scraping process: {str(e)}")
            import traceback
            traceback.print_exc()
        finally:
            print("Scraping process finished or encountered an error. Quitting WebDriver.")
            if hasattr(self, 'driver') and self.driver:
                self.driver.quit()
    

    def _clean_ocr_value(self, value_str):
        if not value_str: return "0"
        try:
            cleaned = re.sub(r'[^\d.]', '', value_str) 
            if not cleaned: return "0"
            # Handle potential "O" or "o" mistaken for "0" by OCR if simple cleaning fails
            if cleaned.lower() == 'o': return "0"
            return str(int(float(cleaned))) 
        except ValueError:
            # Try to catch cases where OCR might put a space like "1 0g" -> "10"
            cleaned_no_space = value_str.replace(' ', '')
            cleaned_no_space = re.sub(r'[^\d.]', '', cleaned_no_space)
            if cleaned_no_space:
                try:
                    return str(int(float(cleaned_no_space)))
                except ValueError:
                    pass
            return "0"

    def _process_nutrition_image_with_ocr(self, image_bytes):
        nutrition_data = {
            "serving_size_g": "0", "calories": "0",
            "total_fat_g": "0", "total_carbs_g": "0", "protein_g": "0"
        }
        try:
            pil_image = Image.open(BytesIO(image_bytes))
            cv_image = np.array(pil_image)
            gray_image = cv2.cvtColor(cv_image, cv2.COLOR_BGR2GRAY)
            
            # Upscale for better OCR if text is small, experiment with fx, fy values
            # gray_image = cv2.resize(gray_image, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
            
            # Thresholding can help clean up the image
            # _, thresh_image = cv2.threshold(gray_image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            # text = pytesseract.image_to_string(thresh_image, config='--psm 6') # Use thresh_image if applying
            
            text = pytesseract.image_to_string(gray_image, config='--psm 6') # Using psm 6: Assume a single uniform block of text.
            
            # print("-" * 20 + "\nOCR Extracted Text:\n" + text + "\n" + "-" * 20) # For debugging

            ss_match = re.search(r'(?:Serv Size|Serving Size).*\(([\d.]+)\s*g\)', text, re.IGNORECASE | re.DOTALL)
            if not ss_match:
                ss_match = re.search(r'\((\d+)\s*g\)', text, re.IGNORECASE) # Simpler fallback
            if ss_match:
                nutrition_data["serving_size_g"] = self._clean_ocr_value(ss_match.group(1))

            cal_match = re.search(r'Calories\s*(\d+)', text, re.IGNORECASE | re.DOTALL)
            if cal_match:
                nutrition_data["calories"] = self._clean_ocr_value(cal_match.group(1))

            tf_match = re.search(r'Total Fat\s*([\d.]+)\s*g', text, re.IGNORECASE | re.DOTALL)
            if tf_match:
                nutrition_data["total_fat_g"] = self._clean_ocr_value(tf_match.group(1))
            
            tc_match = re.search(r'(?:Total\s*)?Carb(?:ohydrate)?\s*([\d.]+)\s*g', text, re.IGNORECASE | re.DOTALL)
            if tc_match:
                nutrition_data["total_carbs_g"] = self._clean_ocr_value(tc_match.group(1))
            
            p_match = re.search(r'Protein\s*([\d.]+)\s*g', text, re.IGNORECASE | re.DOTALL)
            if p_match:
                nutrition_data["protein_g"] = self._clean_ocr_value(p_match.group(1))

            # print("Parsed Nutrition Data by OCR:", nutrition_data)

        except pytesseract.TesseractNotFoundError:
            print("Tesseract OCR is not installed or not found in your PATH. Cannot process image.")
        except Exception as e:
            print(f"Error processing nutrition image with OCR: {e}")
        
        return nutrition_data

    def extract_nutritional_info(self):
        nutrition_data = {
            "serving_size_g": "0", "calories": "0",
            "total_fat_g": "0", "total_carbs_g": "0", "protein_g": "0"
        }
        try:
            # This is where your NUTRITION_FACTS_SELECTOR is used:
            nf_element = self.driver.find_element(*NUTRITION_FACTS_SELECTOR)
            
            # Scroll element into view
            self.driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'center'});", nf_element)
            time.sleep(0.5) # Brief pause for scrolling and rendering

            # Take a screenshot of THIS specific element
            image_bytes = nf_element.screenshot_as_png
            
            # Optional: Save screenshot for debugging OCR if needed
            # with open("debug_nutrition_screenshot.png", "wb") as f:
            #     f.write(image_bytes)
            # print("Saved debug_nutrition_screenshot.png for OCR check")

            # Process the screenshot of the found element with OCR
            parsed_data = self._process_nutrition_image_with_ocr(image_bytes)
            nutrition_data.update(parsed_data)
            
        except NoSuchElementException:
            print(f"Nutrition facts element (using selector: {NUTRITION_FACTS_SELECTOR}) not found on page. Using defaults.")
        except Exception as e:
            print(f"Error capturing screenshot or during OCR process for nutrition facts: {e}. Using defaults.")
        
        return nutrition_data
    
    def save_to_csv(self):
        if not self.products:
            print("No products to save.")
            return
        os.makedirs(self.output_dir, exist_ok=True)
        file_path = os.path.join(self.output_dir, "trader_joes_products_ocr.csv")
        fieldnames = [
            "name", "price", "size", "url", 
            "serving_size_g", "calories", "total_fat_g", "total_carbs_g", "protein_g"
        ]
        print(f"Saving {len(self.products)} products to {file_path}")
        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(self.products)
        print(f"Data saved successfully to {file_path}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Trader Joe's Product Scraper with OCR")
    parser.add_argument("--output_dir", type=str, default=r"trader_joes_data", help="Output directory for CSV file")
    parser.add_argument("--max_pages", type=int, default=1, help="Maximum number of listing pages to scrape")
    
    # Corrected max_products argument and headless default
    parser.add_argument("--max_products", type=int, default=5, help="Maximum number of products to scrape in total")
    parser.add_argument("--headless", action=argparse.BooleanOptionalAction, default=False, help="Run Chrome in headless mode. Use --headless to enable, --no-headless to disable (default).")

    args = parser.parse_args()

    scraper = TraderJoesScraper(
        output_dir=args.output_dir,
        headless=args.headless, 
        max_products=args.max_products,
        max_pages=args.max_pages,
        zoom_level="100%" # Start with 100% zoom for OCR, adjust if layout breaks.
    )
    scraper.scrape_products()