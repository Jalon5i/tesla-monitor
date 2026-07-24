#!/usr/bin/env python3
import requests
import json
import os
from datetime import datetime
from typing import List, Dict, Optional

# ==================== CONFIG ====================
TELEGRAM_BOT_TOKEN = "8358194890:AAG2pgM7VxWhie3CIKrRLOFs4_b7CAlvEFg"
TELEGRAM_CHAT_ID = "7482029142"
CONFIG_FILE = "searches.json"
# ================================================

def load_searches() -> List[Dict]:
    if not os.path.exists(CONFIG_FILE):
        print("Aucun fichier searches.json trouvé")
        return []
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_searches(searches: List[Dict]):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(searches, f, indent=2, ensure_ascii=False)

def send_telegram(message: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Erreur Telegram: {e}")

def get_tesla_inventory(search: Dict) -> Optional[Dict]:
    """Retourne un résumé : count, min_price, locations"""
    try:
        query = {
            "query": {
                "model": search["model"],
                "condition": search["condition"],
                "market": search["country"],
                "language": "fr" if search["country"] == "FR" else "en",
                "arrangeby": "plh",
                "order": "asc"
            },
            "count": 50,
            "offset": 0,
            "outsideSearch": False
        }

        if search.get("trim"):
            query["query"]["options"] = {"TRIM": [search["trim"]]}

        query_str = json.dumps(query, separators=(',', ':'))
        url = f"https://www.tesla.com/inventory/api/v1/inventory-results?query={query_str}"

        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Accept-Language": "fr-FR,fr;q=0.9"
        }

        response = requests.get(url, headers=headers, timeout=20)
        if response.status_code != 200:
            print(f"Erreur API {response.status_code} pour {search['name']}")
            return None

        data = response.json()
        results = data.get("results", [])
        total = data.get("total_matches", len(results))

        prices = []
        locations = set()

        for car in results:
            price = car.get("Price") or car.get("PurchasePrice")
            if price:
                prices.append(price)

            # Localisation
            city = None
            if "City" in car:
                city = car["City"]
            elif "Location" in car and isinstance(car["Location"], dict):
                city = car["Location"].get("City") or car["Location"].get("Name")
            if city:
                locations.add(city)

        min_price = min(prices) if prices else None

        return {
            "count": total,
            "min_price": min_price,
            "locations": list(locations)[:5]  # max 5 villes
        }

    except Exception as e:
        print(f"Exception pour {search['name']}: {e}")
        return None

def main():
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M')}] Démarrage vérification Tesla")
    searches = load_searches()
    if not searches:
        print("Aucune recherche configurée")
        return

    changed = False

    for search in searches:
        if not search.get("active", True):
            continue

        print(f"→ Vérification : {search['name']}")
        info = get_tesla_inventory(search)

        if info is None:
            continue

        count = info["count"]
        min_price = info["min_price"]
        locations = info["locations"]

        previous_count = search.get("last_count", 0)
        previous_min = search.get("last_min_price")

        # Mise à jour
        search["last_count"] = count
        search["last_min_price"] = min_price
        search["last_check"] = datetime.now().strftime("%Y-%m-%d %H:%M")

        alerts = []

        # Nouveau stock
        if count > previous_count and count > 0:
            loc_text = ", ".join(locations) if locations else "localisation inconnue"
            alerts.append(
                f"🚗 <b>Nouveau stock disponible !</b>\n"
                f"<b>{search['name']}</b>\n"
                f"{count} véhicule(s) (avant : {previous_count})\n"
                f"📍 {loc_text}"
            )

        # Baisse de prix
        if min_price and previous_min and min_price < previous_min:
            drop = previous_min - min_price
            alerts.append(
                f"📉 <b>Baisse de prix détectée !</b>\n"
                f"<b>{search['name']}</b>\n"
                f"Nouveau prix bas : <b>{min_price} €</b>\n"
                f"(précédent : {previous_min} € → -{drop} €)"
            )

        # Premier stock trouvé
        if previous_count == 0 and count > 0:
            loc_text = ", ".join(locations) if locations else "localisation inconnue"
            alerts.append(
                f"✅ <b>Stock trouvé !</b>\n"
                f"<b>{search['name']}</b>\n"
                f"{count} véhicule(s)\n"
                f"📍 {loc_text}\n"
                f"Prix le plus bas : {min_price} €" if min_price else ""
            )

        for alert in alerts:
            send_telegram(alert)
            print("  → Alerte envoyée")
            changed = True

        if not alerts:
            print(f"  → {count} véhicules | Prix min : {min_price}")

    if changed:
        save_searches(searches)

    print("Vérification terminée")

if __name__ == "__main__":
    main()
