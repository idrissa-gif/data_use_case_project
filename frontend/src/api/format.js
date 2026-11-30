const eur = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });
const num = new Intl.NumberFormat("fr-FR");

export const money = (cents) => (cents == null ? "–" : eur.format(cents / 100));
export const count = (n) => (n == null ? "–" : num.format(n));
export const time = (iso) => (iso ? new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : "–");
export const dateTime = (iso) => (iso ? new Date(iso).toLocaleString("fr-FR") : "–");

export const ROLE_LABELS = {
  admin: "Administrateur",
  catalog_manager: "Gestion catalogue",
  analyst: "Analyste",
  logistics: "Logistique",
  service_account: "Compte de service",
};

export const ALERT_LABELS = {
  stock_out_risk: "Risque de rupture",
  payment_failure: "Échecs de paiement",
  order_spike: "Pic de commandes",
  abandoned_cart: "Panier abandonné",
  warehouse_saturation: "Entrepôt saturé",
};

export const STATUS_LABELS = {
  pending: "En attente",
  paid: "Payée",
  preparing: "En préparation",
  payment_failed: "Paiement refusé",
  delivered: "Livrée",
  cancelled: "Annulée",
};
