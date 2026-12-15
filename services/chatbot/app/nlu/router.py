"""Intent routing, deliberately rule-based.

The language model never decides which API is called. A 0.5B model is not reliable enough at tool
calling, and a free-text message must not be able to trigger an action (prompt injection). The rules pick
the intent and extract the identifiers; the model only phrases the answer from the data the tools returned.
"""
import re
import unicodedata
from dataclasses import dataclass, field

PRODUCT_ID = re.compile(r"\bp\d{3,5}\b", re.I)
# Dataset orders are ORD-<digits>; orders placed through the platform are ORD-<12 hex characters>.
ORDER_ID = re.compile(r"\bord[-_ ]?(?:\d+|[0-9a-f]{12})\b", re.I)
NUMBER = re.compile(r"\b\d{1,9}\b")
PRICE_MAX = re.compile(r"(?:moins de|max(?:imum)?|under|below|inferieur(?:e)? a|<=?)\s*(\d+(?:[.,]\d+)?)")
PRICE_MIN = re.compile(r"(?:plus de|min(?:imum)?|over|above|superieur(?:e)? a|>=?)\s*(\d+(?:[.,]\d+)?)")

STAFF_ONLY = {"alerts", "warehouses", "low_stock", "projections", "orders_stats", "order_lookup", "stock"}

STOPWORDS = set("""
le la les un une des de du d l et ou a au aux en dans pour par sur avec sans que qui quoi est sont ai as
je tu il elle on nous vous ils me mon ma mes ton ta tes votre vos notre nos ce cet cette ces y ne pas plus
moins euro euros eur cherche chercher cherchez trouve trouver trouvez veux voudrais voudrai souhaite besoin
produit produits article articles recommande recommandes recommandez conseille conseiller idee idees quel quelle
quels quelles quelque quelques avez avoir donne donnez montre montrez liste lister afficher affiche svp stp
the a an of for to in on with and or is are do you have show me find looking look need want recommend
suggest suggestions suggestion please some any what which under below over above max min
catalogue catalog prix tarif cout combien cher bonjour salut hello hi
""".split())


# The catalogue is in English; shoppers write French. Map the common words (accents already stripped).
FR_EN = {
    "tasse": "mug", "tasses": "mug", "mugs": "mug", "bougie": "candle", "bougies": "candle",
    "coeur": "heart", "coeurs": "heart", "sac": "bag", "sacs": "bag", "boite": "box", "boites": "box",
    "verre": "glass", "verres": "glass", "assiette": "plate", "assiettes": "plates", "bol": "bowl",
    "bols": "bowl", "cadeau": "gift", "cadeaux": "gift", "papier": "paper", "carte": "card",
    "cartes": "card", "noel": "christmas", "rouge": "red", "bleu": "blue", "bleue": "blue",
    "blanc": "white", "blanche": "white", "noir": "black", "noire": "black", "rose": "pink",
    "vert": "green", "verte": "green", "argent": "silver", "bois": "wooden", "metal": "metal",
    "ceramique": "ceramic", "cuisine": "kitchen", "maison": "home", "jardin": "garden",
    "jouet": "toy", "jouets": "toy", "lampe": "light", "lumiere": "light", "cadre": "frame",
    "horloge": "clock", "theiere": "teapot", "the": "tea", "fleur": "flower", "fleurs": "flower",
    "oiseau": "bird", "stylo": "pen", "stylos": "pen", "crayon": "pencil", "serviette": "napkin",
    "serviettes": "napkins", "vintage": "vintage", "anniversaire": "birthday", "fete": "party",
}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c)).replace("’", "'")


def _has(text: str, *words: str) -> bool:
    return any(w in text for w in words)


@dataclass
class Intent:
    name: str
    params: dict = field(default_factory=dict)


def _euros_to_cents(value: str) -> int:
    return round(float(value.replace(",", ".")) * 100)


def parse(message: str, mode: str) -> Intent:
    """mode is 'staff' (authenticated) or 'customer' (public shop assistant)."""
    t = _norm(message)
    oid, pid = ORDER_ID.search(t), PRODUCT_ID.search(t)
    intent = _detect(t, pid, oid)
    if mode != "customer":
        return intent
    if intent.name == "order_lookup":
        # A customer must give both the order number and their customer number.
        rest = ORDER_ID.sub(" ", t)
        numbers = NUMBER.findall(rest)
        return Intent("order_status", {"order_id": intent.params["order_id"],
                                       "customer_id": int(numbers[-1]) if numbers else None})
    if intent.name == "stock":
        return Intent("availability", intent.params)
    if intent.name in STAFF_ONLY:
        return Intent("staff_only")
    return intent


def _order_id(match) -> str:
    return "ORD-" + re.sub(r"^ord[-_ ]?", "", match.group(0), flags=re.I).upper()


def _detect(t: str, pid, oid) -> Intent:
    if oid:
        return Intent("order_lookup", {"order_id": _order_id(oid)})
    if _has(t, "alerte", "alert", "anomalie"):
        return Intent("alerts")
    if _has(t, "entrepot", "warehouse", "remplissage", "saturation", "capacite"):
        return Intent("warehouses")
    if pid:
        p = {"product_id": pid.group(0).upper()}
        if _has(t, "stock", "dispo", "disponible", "available", "inventaire", "reste", "en rayon", "livraison", "quantite", "rupture"):
            return Intent("stock", p)
        return Intent("product", p)
    if _has(t, "rupture prevue", "avant rupture", "projection", "bientot en rupture", "stock-out", "stockout", "va manquer"):
        return Intent("projections")
    if _has(t, "stock bas", "stock faible", "low stock", "reapprovision", "sous le seuil", "en rupture", "stock critique"):
        return Intent("low_stock")
    if _has(t, "chiffre d'affaires", "chiffre d affaires", "revenu", "revenue", "ventes", "combien de commandes",
            "statistique", "stats", "paiements refuses", "payment"):
        return Intent("orders_stats")
    if _has(t, "categorie", "category", "categories", "rayons", "rayon"):
        return Intent("categories")
    if _has(t, "aide", "help", "que peux", "que sais", "what can", "comment ca marche"):
        return Intent("help")
    if re.fullmatch(r"\s*(bonjour|salut|hello|hi|coucou|bonsoir|hey)[ !.]*", t):
        return Intent("greeting")
    words = [w for w in re.findall(r"[a-z][a-z'-]+", t) if w not in STOPWORDS and len(w) > 2]
    p: dict = {"keywords": [FR_EN.get(w, w) for w in words[:4]]}
    mx, mn = PRICE_MAX.search(t), PRICE_MIN.search(t)
    if mx:
        p["max_cents"] = _euros_to_cents(mx.group(1))
    if mn:
        p["min_cents"] = _euros_to_cents(mn.group(1))
    return Intent("search", p)
