import csv
import time
import os
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# Updated selector for nutritional facts using the precise JS path provided
NUTRITION_FACTS_SELECTOR = (
    "#spa-root > div:nth-child(4) > div.aem-page.product-detail-page.page.basicpage > "
    "div:nth-child(2) > div.Container_fullContainer__aBTs5.fullContainer > div > div:nth-child(2) > main > div > "
    "div > div:nth-child(2) > div.Container_defaultContainer__yz3tT.defaultContainer > div > "
    "div.aem-GridColumn.aem-GridColumn--default--7.aem-GridColumn--offset--default--1.aem-GridColumn--default--none."
    "aem-GridColumn--mobile--12.aem-GridColumn--offset--mobile--0.aem-GridColumn--mobile--none > "
    "div.NutritionFacts_wrapper__1EoqF > div.Section_section__oNcdC.NutritionFacts_section__aBA3Z > "
    "div.NutritionFacts_nutritionFacts__1Nvz0 > div"
)

class TraderJoesScraper:
    def __init__(self, output_dir, headless=True, max_products=None, max_pages=None, zoom_level="100%"):
        self.base_url = "https://www.traderjoes.com/home/products/category/food-8"
        self.output_dir = output_dir
        self.products = []
        self.headless = headless
        self.max_products = max_products
        self.max_pages = max_pages
        self.zoom_level = zoom_level
        self.setup_driver()
        
    def setup_driver(self):
        """Set up the Chrome web driver with appropriate options."""
        chrome_options = Options()
        if self.headless:
            chrome_options.add_argument("--headless")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--disable-notifications")
        chrome_options.add_argument("--disable-popup-blocking")
        self.driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=chrome_options
        )
        self.wait = WebDriverWait(self.driver, 30)
        
    def close_overlays(self):
        """Attempt to close pop-ups like Klaviyo and cookie consent overlays."""
        try:
            klav_button = WebDriverWait(self.driver, 110).until(
                EC.presence_of_element_located((By.XPATH, "//button[@aria-label='Close dialog' and contains(@class, 'klaviyo-close-form')]"))
            )
            self.driver.execute_script("arguments[0].click();", klav_button)
            print("Closed Klaviyo overlay")
        except Exception as e:
            print("No Klaviyo overlay found:", e)
        try:
            cookie_button = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//button[contains(., 'Got It')]"))
            )
            cookie_button.click()
            print("Closed cookie consent overlay")
        except Exception as e:
            print("No cookie consent overlay found:", e)
    
    def scrape_products(self):
        """Scrape listing pages to extract product URLs, then visit each product detail page."""
        import traceback
        try:
            page = 1
            more_pages = True
            # List to hold product listings
            product_listings = []
            while more_pages and (self.max_pages is None or page <= self.max_pages):
                print(f"Scraping listing page {page}...")
                if page == 1:
                    self.driver.get(self.base_url)
                    self.driver.execute_script(f"document.body.style.zoom='{self.zoom_level}';")
                    self.close_overlays()
                else:
                    self.driver.get(f"{self.base_url}?filters=%7B%22page%22%3A{page}%7D")
                    self.driver.execute_script(f"document.body.style.zoom='{self.zoom_level}';")
                # Wait and extract product cards
                product_cards = self.wait.until(
                    EC.presence_of_all_elements_located((By.CSS_SELECTOR, "a.ProductCard_card__title__301JH"))
                )
                print(f"Found {len(product_cards)} products on listing page {page}")
                for card in product_cards:
                    try:
                        name = card.text.strip()
                        parent = card.find_element(By.XPATH, "..")
                        try:
                            price = parent.find_element(By.CSS_SELECTOR, "span.ProductPrice_productPrice__price__3-50j").text.strip()
                            size = parent.find_element(By.CSS_SELECTOR, "span.ProductPrice_productPrice__unit__2jvkA").text.strip()
                        except:
                            price, size = "", ""
                        url = card.get_attribute("href")
                        if url:
                            product_listings.append({
                                "name": name,
                                "price": price,
                                "size": size,
                                "url": url
                            })
                    except Exception as e:
                        print(f"Error extracting listing data: {str(e)}")
                # Pagination section
                try:
                    current_page_li = None
                    elements = self.driver.find_elements(By.CSS_SELECTOR, "li.PaginationItem_paginationItem_selected_3BZC-")
                    if elements:
                        current_page_li = elements[0]
                    else:
                        elements = self.driver.find_elements(By.CSS_SELECTOR, 
                            "ul.Pagination_pagination__list__3dGs > li.PaginationItem_paginationItem_2f87h[aria-label*='page'][class*='selected']")
                        if elements:
                            current_page_li = elements[0]
                except Exception as e:
                    print(f"Error finding current listing page element: {str(e)}")
                    current_page_li = None
                if current_page_li:
                    try:
                        current_page_num = int(current_page_li.get_attribute("aria-label").split()[-1])
                        if self.max_pages and current_page_num >= self.max_pages:
                            more_pages = False
                        else:
                            next_page_num = current_page_num + 1
                            next_page_li = self.driver.find_element(By.CSS_SELECTOR, 
                                f"li.PaginationItem_paginationItem_2f87h[aria-label='Go to page {next_page_num}']")
                            next_page_li.click()
                            page += 1
                            self.wait.until(EC.staleness_of(product_cards[0]))
                    except Exception as e:
                        print(f"Error navigating to next listing page: {str(e)}")
                        more_pages = False
                else:
                    more_pages = False
                print(f"Extracted {len(product_listings)} product listings.")
            # Process each product detail page
            for prod in product_listings:
                try:
                    print(f"Processing detail for {prod['name']}")
                    self.driver.get(prod["url"])
                    self.driver.execute_script(f"document.body.style.zoom='{self.zoom_level}';")
                    self.close_overlays()
                    time.sleep(5)  # Wait for dynamic content to load
                    # Use JavaScript to directly retrieve nutritional info from the specific element
                    js_script = (
                        "var el = document.querySelector(arguments[0]);"
                        "return el ? el.innerText : '';"
                    )
                    element_text = self.driver.execute_script(js_script, NUTRITION_FACTS_SELECTOR)
                    nutritional_data = self.parse_nutritional_text(element_text)
                    prod.update(nutritional_data)
                    self.products.append(prod)
                    print(f"Scraped detail for {prod['name']}")
                except Exception as e:
                    if "Attempting to use a delegate that only supports static-sized tensors" in str(e):
                        print(f"TensorFlow delegate error ignored for {prod['name']}: {e}")
                    else:
                        print(f"Error processing detail for {prod.get('name','Unknown')}: {e}")
                    continue
            print(f"Scraped a total of {len(self.products)} products.")
            self.save_to_csv()
        except Exception as e:
            print(f"Error during scraping: {str(e)}")
            import traceback
            traceback.print_exc()
        finally:
            self.driver.quit()
    
    def parse_nutritional_text(self, text):
        """
        Parse the innerText of the nutritional info element.
        Expected lines could include:
           serving size
           calories per serving
           Then a table with labels and amounts.
        This function should split the text into lines and extract likely numeric values.
        """
        data = {
            "serving_size_g": "0",
            "calories": "0",
            "total_fat_g": "0",
            "total_carbs_g": "0",
            "protein_g": "0"
        }
        if not text:
            return data
        # Split by newline and process lines
        lines = text.splitlines()
        for line in lines:
            lline = line.lower()
            if "serving size" in lline and "tbsp" in lline:
                # Attempt to extract grams value enclosed in parentheses, e.g., "1 Tbsp.(19g)"
                start = lline.find("(")
                end = lline.find("g)")
                if start != -1 and end != -1:
                    grams = lline[start+1:end]
                    data["serving_size_g"] = grams.strip()
            elif "calories" in lline:
                parts = lline.split()
                for part in parts:
                    if part.isdigit():
                        data["calories"] = part
                        break
            elif "total fat" in lline:
                parts = lline.split()
                for part in parts:
                    if part.replace('.', '', 1).isdigit():
                        data["total_fat_g"] = part
                        break
            elif "total carbohydrate" in lline:
                parts = lline.split()
                for part in parts:
                    if part.replace('.', '', 1).isdigit():
                        data["total_carbs_g"] = part
                        break
            elif "protein" in lline:
                parts = lline.split()
                for part in parts:
                    if part.replace('.', '', 1).isdigit():
                        data["protein_g"] = part
                        break
        return data
    
    def save_to_csv(self):
        """Save scraped product data to CSV file."""
        if not self.products:
            print("No products to save.")
            return
        os.makedirs(self.output_dir, exist_ok=True)
        file_path = os.path.join(self.output_dir, "trader_joes_products.csv")
        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [
                "name", "price", "size", "serving_size_g",
                "calories", "total_fat_g", "total_carbs_g", "protein_g"
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(self.products)
        print(f"Data saved to {file_path}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Trader Joe's Product Scraper")
    parser.add_argument("--output_dir", type=str, default=r"C:\misc\trader_joes_scraper_v2", help="Output directory for CSV file")
    parser.add_argument("--max_pages", type=int, default=1, help="Maximum number of pages to scrape")
    parser.add_argument("--max_products", type=int, default=5, help="Maximum number of products to scrape")
    parser.add_argument("--headless", type=bool, default=True, help="Run Chrome in headless mode")
    args = parser.parse_args()
    scraper = TraderJoesScraper(
        output_dir=args.output_dir,
        headless=False,
        max_products=args.max_products,
        max_pages=args.max_pages
    )
    scraper.scrape_products()
