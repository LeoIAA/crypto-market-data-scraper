from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from bs4 import BeautifulSoup
import time
import csv


# ------------------ helpers ------------------

def clean_number(text):
    """Clean and convert price/market cap strings to numeric values when possible."""
    if not text or text == '--':
        return ""
    text = text.replace('$', '').replace(',', '')
    multiplier = 1
    if text.endswith(('K', 'M', 'B', 'T')):
        suffix = text[-1]
        text = text[:-1]
        multiplier = {'K': 1_000, 'M': 1_000_000, 'B': 1_000_000_000, 'T': 1_000_000_000_000}[suffix]
    try:
        return float(text) * multiplier
    except:
        return text


def extract_crypto_data(soup):
    """Extract cryptocurrency data from the fully loaded table DOM."""
    cryptos = []
    tbody = soup.find('tbody')
    rows = tbody.find_all('tr') if tbody else soup.find_all('tr')

    for row in rows:
        cells = row.find_all('td')
        if len(cells) < 8:
            continue
        try:
            # Rank
            rank_cell = cells[1] if len(cells) > 1 else cells[0]
            rank = rank_cell.get_text(strip=True)

            # Name + Symbol (usually td[2])
            name_cell = cells[2] if len(cells) > 2 else cells[1]
            name_link = name_cell.find('a') or name_cell.find('p')
            name = (name_link.get_text(strip=True) if name_link else name_cell.get_text(strip=True))

            # Symbol
            symbol = ""
            symbol_span = (name_cell.find('p', class_='coin-item-symbol')
                           or name_cell.find('span', class_='crypto-symbol'))
            if not symbol_span:
                spans = name_cell.find_all('span')
                if len(spans) > 1:
                    symbol_span = spans[1]
                elif spans:
                    symbol_span = spans[0]
            if symbol_span:
                symbol = symbol_span.get_text(strip=True)

            # Price & changes
            price_idx = 3 if len(cells) > 3 else 2
            price = clean_number(cells[price_idx].get_text(strip=True))
            change_24h = cells[price_idx + 1].get_text(strip=True) if len(cells) > price_idx + 1 else ""
            change_7d = cells[price_idx + 2].get_text(strip=True) if len(cells) > price_idx + 2 else ""

            # Market cap, volume, supply
            market_cap_idx = price_idx + 3
            market_cap = clean_number(cells[market_cap_idx].get_text(strip=True)) if len(cells) > market_cap_idx else ""
            volume_idx = market_cap_idx + 1
            volume_24h = clean_number(cells[volume_idx].get_text(strip=True)) if len(cells) > volume_idx else ""
            supply_idx = volume_idx + 1
            circulating_supply = ""
            if len(cells) > supply_idx:
                supply_text = cells[supply_idx].get_text(strip=True)
                circulating_supply = clean_number(supply_text.split()[0]) if supply_text else ""

            cryptos.append([
                rank, name, symbol, price, change_24h, change_7d,
                market_cap, volume_24h, circulating_supply
            ])
        except Exception as e:
            print(f"Error processing row: {e}")
            continue

    return cryptos


# ------------------ robust UI helpers ------------------

def dismiss_overlays(driver):
    """Try to close cookie/consent/marketing overlays by common button labels."""
    labels = [
        "Accept All", "Accept all cookies", "Accept", "I Agree", "I agree",
        "Got it", "Allow all", "Continue", "Close", "No thanks", "Dismiss"
    ]
    try:
        driver.execute_script("""
            const labels = arguments[0];
            const isVisible = el => !!el && el.offsetParent !== null && getComputedStyle(el).visibility !== 'hidden';
            const nodes = Array.from(document.querySelectorAll('button, [role="button"], [aria-label], .close'));
            for (const el of nodes) {
                const t = (el.innerText || el.textContent || '').trim();
                const aria = (el.getAttribute && el.getAttribute('aria-label')) ? el.getAttribute('aria-label').trim() : '';
                if (isVisible(el) && (labels.some(l => t.includes(l)) || labels.some(l => aria.includes(l)))) {
                    try { el.click(); return true; } catch(e) {}
                }
            }
            return false;
        """, labels)
    except:
        pass


def set_rows_per_page(driver, preferred=('All', '500', '200', '100')):
    """
    Robustly opens the rows menu and picks the first available option.
    Returns the chosen label or None if unchanged.
    """
    # Close overlays a couple of times just in case
    for _ in range(2):
        dismiss_overlays(driver)
        time.sleep(0.3)

    # Find the rows control by scanning for text like "Show rows" / "Rows"
    rows_btn = driver.execute_script("""
        const candidatesText = ['Show rows','Show Rows','Rows','Rows:'];
        const isVisible = el => !!el && el.offsetParent !== null && getComputedStyle(el).visibility !== 'hidden';
        const nodes = Array.from(document.querySelectorAll('button, [role="button"]'));
        const filtered = nodes.filter(n => isVisible(n) && candidatesText.some(t => (n.innerText || n.textContent || '').includes(t)));
        return filtered[0] || null;
    """)

    if not rows_btn:
        # Sometimes the control renders later; scroll to top and retry once
        driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(0.8)
        rows_btn = driver.execute_script("""
            const candidatesText = ['Show rows','Show Rows','Rows','Rows:'];
            const isVisible = el => !!el && el.offsetParent !== null && getComputedStyle(el).visibility !== 'hidden';
            const nodes = Array.from(document.querySelectorAll('button, [role="button"]'));
            const filtered = nodes.filter(n => isVisible(n) && candidatesText.some(t => (n.innerText || n.textContent || '').includes(t)));
            return filtered[0] || null;
        """)

    if not rows_btn:
        print("Rows control not found; proceeding with default.")
        return None

    # Open the menu
    try:
        driver.execute_script("arguments[0].click();", rows_btn)
        time.sleep(0.5)
    except Exception as e:
        print(f"Could not open rows menu: {e}")
        return None

    # Pick best available option by scanning visible items
    for label in preferred:
        try:
            ok = driver.execute_script("""
                const label = arguments[0];
                const isVisible = el => !!el && el.offsetParent !== null && getComputedStyle(el).visibility !== 'hidden';
                const pool = Array.from(document.querySelectorAll(
                    "button, [role='menuitem'], [role='option'], li, div[role='menu'] *"
                ));
                const target = pool.find(n => isVisible(n) && (n.innerText || n.textContent || '').trim() === label);
                if (target) { target.click(); return true; }
                return false;
            """, label)
            if ok:
                print(f"Selected rows per page: {label}")
                return label
        except:
            continue

    print("Could not change rows per page; continuing with default.")
    return None


def count_loaded_rows(driver):
    try:
        return int(driver.execute_script("return document.querySelectorAll('tbody tr').length || 0;"))
    except Exception:
        return 0


def load_all_rows(driver, expected=None, max_wait_s=40):
    """
    Scrolls until no new rows load or expected count reached.
    expected: int or None. If None (e.g., 'All'), we stop when row count stabilizes.
    """
    start = time.time()
    last = -1
    same_iters = 0

    scroll_container = None
    for sel in ["div[class*='tableWrapper']", "div[class*='cmc-table']"]:
        try:
            scroll_container = driver.find_element(By.CSS_SELECTOR, sel)
            break
        except:
            pass

    while True:
        cur = count_loaded_rows(driver)
        if expected and cur >= expected:
            break
        if cur == last:
            same_iters += 1
        else:
            same_iters = 0
        last = cur

        if scroll_container:
            driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight;", scroll_container)
        else:
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(0.7)

        if same_iters >= 3 or (time.time() - start) > max_wait_s:
            break

    time.sleep(0.5)
    print(f"Final loaded rows: {count_loaded_rows(driver)}")


# ------------------ main scraper ------------------

def scrape_coinmarketcap(rows_preference='All'):
    """
    Scrape CoinMarketCap using the 'Show rows' selector (no pagination).
    rows_preference: 'All' | '500' | '200' | '100' (we'll fall back in that order).
    """
    options = webdriver.ChromeOptions()
    # Uncomment to run headless:
    # options.add_argument("--headless=new")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--window-size=1400,900")

    driver = webdriver.Chrome(options=options)
    wait = WebDriverWait(driver, 30)

    all_cryptos = []

    try:
        print("Loading CoinMarketCap...")
        driver.get("https://coinmarketcap.com/")
        time.sleep(1.5)

        # Try to remove overlays early
        dismiss_overlays(driver)

        # Wait for any table to be present (generous timeout)
        wait.until(EC.presence_of_element_located((By.TAG_NAME, "table")))

        # Try to set rows per page, but never crash if it fails
        try:
            chosen = set_rows_per_page(driver, preferred=(rows_preference, '500', '200', '100'))
        except TimeoutException:
            print("Timed out trying to open rows menu; continuing with default.")
            chosen = None
        except Exception as e:
            print(f"Rows menu not available ({e}); continuing with default.")
            chosen = None

        expected_map = {'All': None, '500': 500, '200': 200, '100': 100}
        expected = expected_map.get(chosen or rows_preference)

        load_all_rows(driver, expected=expected, max_wait_s=45 if (chosen in ('All', None)) else 25)

        # Parse current DOM once (single table, all rows loaded)
        soup = BeautifulSoup(driver.page_source, 'html.parser')
        page_cryptos = extract_crypto_data(soup)
        print(f"Extracted {len(page_cryptos)} rows.")
        all_cryptos.extend(page_cryptos)

        return all_cryptos

    finally:
        driver.quit()


# ------------------ I/O ------------------

def save_to_csv(crypto_data, filename="coinmarketcap_data.csv"):
    """Save cryptocurrency data to CSV."""
    if crypto_data:
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow([
                'Rank', 'Name', 'Symbol', 'Price', '24h Change', '7d Change',
                'Market Cap', '24h Volume', 'Circulating Supply'
            ])
            writer.writerows(crypto_data)
        print(f"Saved {len(crypto_data)} cryptocurrencies to {filename}")
    else:
        print("No data to save")


# ------------------ run ------------------

if __name__ == "__main__":
    # Tries All → 500 → 200 → 100 automatically
    crypto_data = scrape_coinmarketcap(rows_preference='All')

    if crypto_data:
        save_to_csv(crypto_data)
        print("\nSample:")
        for row in crypto_data[:5]:
            print(row)
    else:
        print("No cryptocurrency data was scraped")
