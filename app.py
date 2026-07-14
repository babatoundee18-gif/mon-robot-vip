import requests
from bs4 import BeautifulSoup
import urllib.request
import json
import os
import time
import re
from threading import Thread
from flask import Flask

# ================= CONFIGURATION STATIQUE =================
URL_WEBHOOK = "https://discord.com/api/webhooks/1526535625258438857/BdzlRwSCrfXRGRCZzs2eW16CHR8o5WZbkJrhdlssM-0N15aY-t9vyf__AzDar2-9aj7y"
FICHIER_VIP = "produits_vip.json"
TEMPS_ATTENTE_MINUTES = 5  # Fréquence de vérification globale
# ==========================================================

# Initialisation du mini-serveur pour Render
app_web = Flask(__name__)

@app_web.route('/')
def home():
    return "🤖 Le robot VIP est en ligne et opérationnel !", 200

def charger_produits_vip():
    if os.path.exists(FICHIER_VIP):
        with open(FICHIER_VIP, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return []
    return []

def sauvegarder_produits_vip(liste_produits):
    with open(FICHIER_VIP, "w", encoding="utf-8") as f:
        json.dump(liste_produits, f, indent=4, ensure_ascii=False)

def scraper_page(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7"
    }
    try:
        reponse = requests.get(url, headers=headers, timeout=10)
        if reponse.status_code != 200:
            return None
        
        reponse.encoding = 'utf-8'
        soup = BeautifulSoup(reponse.text, 'html.parser')
        
        if "coinafrique" in url:
            titre_element = soup.find("h1", class_=lambda x: x and 'AdTitle_adTitle' in x) or soup.find("h1")
            prix_element = soup.find("p", class_=lambda x: x and 'AdPrice_adPrice' in x)
            if not prix_element:
                prix_element = soup.find(text=re.compile(r'\d+\s*(CFA|FCFA)', re.IGNORECASE))
            
            if titre_element:
                return {
                    "titre": titre_element.text.strip(),
                    "prix": prix_element.text.strip() if prix_element else "Prix non spécifié",
                    "dispo": "Disponible (Annonce en ligne)",
                    "url": url
                }

        elif "jumia" in url:
            titre_element = soup.find("h1", class_="-fs20") or soup.find("h1")
            prix_element = soup.find("span", class_="-b") or soup.find(class_="-prc")
            
            bouton_panier = soup.find("button", class_="-df")
            if bouton_panier or "Ajouter au panier" in reponse.text:
                dispo = "En stock"
            else:
                dispo = "En rupture de stock"
                
            if titre_element and prix_element:
                return {
                    "titre": titre_element.text.strip(),
                    "prix": prix_element.text.strip(),
                    "dispo": dispo,
                    "url": url
                }
                
    except Exception as e:
        print(f"❌ Erreur lors du scraping de {url} : {e}")
    return None

def envoyer_alerte_discord(produit, type_alerte, ancien_prix=None):
    if type_alerte == "🟢 Nouveau Suivi VIP Activé":
        couleur = 3066993
        description_message = f"Un produit a été ajouté à la liste VIP.\n🔗 [Voir le produit]({produit['url']})"
    else:
        couleur = 15158332
        description_message = f"🚨 **Le prix a changé !** Il est passé de **{ancien_prix}** à **{produit['prix']}**.\n🔗 [Voir le produit]({produit['url']})"

    donnees = {
        "embeds": [
            {
                "title": type_alerte,
                "description": description_message,
                "color": couleur,
                "fields": [
                    {"name": "📖 Produit", "value": produit["titre"], "inline": False},
                    {"name": "💰 Prix Actuel", "value": produit["prix"], "inline": True},
                    {"name": "📦 Statut", "value": produit["dispo"], "inline": True}
                ],
                "footer": {"text": "Service de Veille Automatique VIP"}
            }
        ]
    }
    
    payload = json.dumps(donnees).encode('utf-8')
    requete = urllib.request.Request(
        URL_WEBHOOK, data=payload,
        headers={'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0'}
    )
    try:
        with urllib.request.urlopen(requete):
            pass
    except Exception as e:
        print(f"Erreur d'envoi Discord : {e}")

def boucle_surveillance_vip():
    """Boucle de surveillance qui s'exécute en tâche de fond."""
    print(f"\n🚀 [MODE VEILLE VIP] Surveillance active...")
    while True:
        try:
            produits = charger_produits_vip()
            if produits:
                print(f"\n[Vérification] - Scraping de {len(produits)} produit(s)...")
                for index, produit in enumerate(produits):
                    infos_fraiches = scraper_page(produit["url"])
                    if infos_fraiches:
                        if produit["prix"] != infos_fraiches["prix"]:
                            print(f"   🚨 Changement détecté pour : {produit['titre']} !")
                            ancien_prix = produit["prix"]
                            produits[index]["prix"] = infos_fraiches["prix"]
                            produits[index]["dispo"] = infos_fraiches["dispo"]
                            sauvegarder_produits_vip(produits)
                            envoyer_alerte_discord(infos_fraiches, "🚨 Changement de Prix VIP !", ancien_prix)
            time.sleep(TEMPS_ATTENTE_MINUTES * 60)
        except Exception as e:
            print(f"Erreur boucle : {e}")
            time.sleep(60)

# Lancer la surveillance dans un thread séparé
thread_veille = Thread(target=boucle_surveillance_vip, daemon=True)
thread_veille.start()

if __name__ == "__main__":
    # Render fournit le port via une variable d'environnement
    port = int(os.environ.get("PORT", 5000))
    app_web.run(host="0.0.0.0", port=port)