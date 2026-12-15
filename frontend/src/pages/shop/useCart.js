import { useCallback, useEffect, useState } from "react";

const KEY = "market.shop.cart.v1";
const MAX_QTY = 20;

function read() {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || "[]");
    return Array.isArray(v) ? v.filter((l) => l && l.id && l.qty > 0) : [];
  } catch {
    return [];
  }
}

export function useCart() {
  const [lines, setLines] = useState(read);
  useEffect(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify(lines));
    } catch {
      /* ignore */
    }
  }, [lines]);

  const add = useCallback((p) => {
    setLines((ls) => {
      const found = ls.find((l) => l.id === p.product_id);
      if (found) return ls.map((l) => (l.id === p.product_id ? { ...l, qty: Math.min(MAX_QTY, l.qty + 1) } : l));
      return [...ls, { id: p.product_id, name: p.name, price: p.price_cents, image: p.image_url, qty: 1 }];
    });
  }, []);
  const setQty = useCallback((id, qty) => {
    setLines((ls) => (qty <= 0 ? ls.filter((l) => l.id !== id) : ls.map((l) => (l.id === id ? { ...l, qty: Math.min(MAX_QTY, qty) } : l))));
  }, []);
  const clear = useCallback(() => setLines([]), []);

  return {
    lines,
    add,
    setQty,
    clear,
    count: lines.reduce((n, l) => n + l.qty, 0),
    total: lines.reduce((n, l) => n + l.qty * l.price, 0),
  };
}
