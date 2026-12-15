import { useTheme } from "../theme";
import Icon from "./icons";

// Day / night switch. Shows the mode you would switch to.
export default function ThemeToggle({ className = "" }) {
  const { theme, toggle } = useTheme();
  const night = theme === "dark";
  const label = night ? "Passer en mode jour" : "Passer en mode nuit";
  return (
    <button type="button" className={`theme-toggle ${className}`} onClick={toggle} title={label} aria-label={label}>
      <Icon name={night ? "sun" : "moon"} size={17} />
    </button>
  );
}
