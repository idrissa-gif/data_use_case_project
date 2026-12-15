"""Deterministic answers. Always available; also the fallback when the model is slow or off-topic."""
STATUS_FR = {"pending": "en attente", "paid": "payée", "preparing": "en préparation",
             "payment_failed": "paiement refusé", "delivered": "livrée", "cancelled": "annulée"}

HELP_CUSTOMER = ("Je peux vous aider à trouver un produit (par ex. « une tasse rouge à moins de 10 euros »), "
                 "vous donner le détail ou la disponibilité d'une référence (P012), lister les catégories, "
                 "ou suivre une commande (« commande ORD-538056, client 17198 »).")
HELP_STAFF = ("Je peux interroger la plateforme selon votre rôle : stock d'une référence (« stock de P012 »), "
              "stocks bas, alertes, remplissage des entrepôts, ruptures prévues, chiffre d'affaires et commandes "
              "des dernières 24 h, détail d'une commande (ORD-…), recherche produit.")


def _product_line(p: dict) -> str:
    return f"{p['name']} ({p['id']}) – {p['price']}"


def render(intent: str, d: dict, mode: str) -> str:
    if intent == "greeting":
        return "Bonjour ! " + (HELP_CUSTOMER if mode == "customer" else HELP_STAFF)
    if intent == "help":
        return HELP_CUSTOMER if mode == "customer" else HELP_STAFF
    if intent == "staff_only":
        return "Cette information est réservée à l'équipe. " + HELP_CUSTOMER
    if intent == "search":
        if not d["products"]:
            return "Je n'ai trouvé aucun produit correspondant. Essayez d'autres mots-clés ou demandez les catégories."
        return "Voici ce que j'ai trouvé : " + " ; ".join(_product_line(p) for p in d["products"]) + "."
    if intent == "product":
        p = d["product"]
        attrs = ", ".join(f"{k} : {v}" for k, v in p["attributes"].items())
        return f"{_product_line(p)}, catégorie {p['category']}." + (f" Caractéristiques : {attrs}." if attrs else "")
    if intent == "categories":
        return "Catégories disponibles : " + ", ".join(d["categories"]) + "."
    if intent == "availability":
        p = d["product"]
        return f"{p['name']} ({p['id']}) est " + ("disponible." if d["in_stock"] else "momentanément en rupture.")
    if intent == "order_status":
        if d.get("needs_customer_id"):
            return f"Pour suivre la commande {d['order_id']}, indiquez aussi votre numéro de client."
        if not d["found"]:
            return f"Je ne trouve pas de commande {d['order_id']} pour ce numéro de client. Vérifiez les deux numéros."
        return (f"Votre commande {d['order_id']} du {d['date']} ({d['lines']} ligne(s), {d['total']}) est "
                f"{STATUS_FR.get(d['status'], d['status'])}.")
    if intent == "stock":
        p = d["product"]
        if not d["warehouses"]:
            return f"Aucun stock enregistré pour {p['name']} ({p['id']})."
        low = [w for w in d["warehouses"] if w["available"] <= w["reorder_level"]]
        return (f"{p['name']} ({p['id']}) : {d['total_available']} unité(s) disponibles dans "
                f"{len(d['warehouses'])} entrepôt(s)." + (f" {len(low)} sous le seuil de réapprovisionnement." if low else ""))
    if intent == "low_stock":
        if not d["lines"]:
            return "Aucune ligne de stock sous son seuil de réapprovisionnement."
        return "Stocks bas : " + " ; ".join(f"{r['product_id']} (entrepôt {r['warehouse_id']}) : {r['available']} pour un seuil de "
                                           f"{r['reorder_level']}" for r in d["lines"]) + "."
    if intent == "alerts":
        total = sum(d["counts"].values())
        if not total:
            return "Aucune alerte sur les dernières 24 h."
        by_kind = ", ".join(f"{k} : {v}" for k, v in d["counts"].items())
        return f"{total} alerte(s) sur 24 h ({by_kind}). Dernières : " + " ; ".join(
            f"{a['kind']} {a['subject']}" for a in d["latest"]) + "."
    if intent == "warehouses":
        return "Remplissage : " + " ; ".join(
            f"{w['name']} ({w['city']}) {w['fill_rate_pct']:.1f} %" + (" – saturation" if w["status"] == "saturation" else "")
            for w in d["warehouses"]) + "."
    if intent == "projections":
        if not d["most_urgent"]:
            return "Aucune rupture prévue pour le moment."
        return "Ruptures les plus proches : " + " ; ".join(
            f"{r['product_id']} (entrepôt {r['warehouse_id']}) dans {float(r['minutes_to_zero']):.0f} min"
            if r["minutes_to_zero"] is not None else f"{r['product_id']} (entrepôt {r['warehouse_id']})"
            for r in d["most_urgent"]) + "."
    if intent == "orders_stats":
        by = ", ".join(f"{STATUS_FR.get(k, k)} : {v}" for k, v in d["by_status"].items())
        return f"Sur {d['hours']} h : {d['orders']} commande(s) pour {d['revenue']}. Répartition globale : {by}."
    if intent == "order_lookup":
        items = ", ".join(f"{i['quantity']} × {i['product_id']}" for i in d["items"][:6])
        return (f"Commande {d['order_id']} (client {d['customer_id']}) du {d['date']} : "
                f"{STATUS_FR.get(d['status'], d['status'])}, {d['total']}. Lignes : {items}.")
    return "Je n'ai pas compris la demande."


def error_text(kind: str, role: str) -> str:
    return {
        "forbidden": f"Votre rôle ({role}) n'a pas accès à cette information.",
        "not_found": "Je n'ai trouvé aucun résultat pour cette référence.",
        "upstream": "Un service de la plateforme ne répond pas pour le moment, réessayez dans un instant.",
    }[kind]
