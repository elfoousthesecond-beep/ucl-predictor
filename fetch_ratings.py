import requests
from bs4 import BeautifulSoup

r = requests.get("https://clubelo.com/", timeout=30)
r.raise_for_status()

soup = BeautifulSoup(r.text, "html.parser")

for table in soup.find_all("table"):
    headers = table.get_text(" ", strip=True)
    if "Golo" in headers:
        print(str(table)[:5000])

for script in soup.find_all("script"):
    if script.get("src"):
        print("SCRIPT:", script["src"])
    elif "ranking" in script.get_text().lower():
        print(script.get_text()[:5000])
