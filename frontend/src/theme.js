import { useEffect, useState } from "react";

// "light" | "dark" once the visitor has chosen; nothing stored means "follow the system".
const KEY = "market.theme";
const media = window.matchMedia("(prefers-color-scheme: dark)");

const stored = () => {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : null;
  } catch {
    return null;
  }
};
const effective = () => stored() || (media.matches ? "dark" : "light");

export function applyTheme() {
  const v = stored();
  if (v) document.documentElement.dataset.theme = v;
  else delete document.documentElement.dataset.theme;
}

export function useTheme() {
  const [theme, setTheme] = useState(effective);
  useEffect(() => {
    const sync = () => setTheme(effective());
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, []);
  const toggle = () => {
    const next = effective() === "dark" ? "light" : "dark";
    try {
      localStorage.setItem(KEY, next);
    } catch {
      /* private mode: the choice lasts until reload */
      document.documentElement.dataset.theme = next;
    }
    applyTheme();
    setTheme(next);
  };
  return { theme, toggle };
}
