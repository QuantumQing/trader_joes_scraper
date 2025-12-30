# Add this to your script to save the current DOM
def save_dom(self, filename="page_source.html"):
    with open(filename, "w", encoding="utf-8") as f:
        f.write(self.driver.page_source)
    print(f"DOM saved to {filename}")