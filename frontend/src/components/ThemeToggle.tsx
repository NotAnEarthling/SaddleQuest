// Der Hell/Dunkel-Schalter aus den Entwuerfen.
//
// Im Design steht er auf jedem Screen einzeln; hier gibt es ihn einmal in der
// Schale und er schaltet global (hooks/useTheme.tsx).

import { useTheme } from "../hooks/useTheme";

export default function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { theme, toggle } = useTheme();
  const dark = theme === "dark";
  const label = dark ? "☀️ Helles Design" : "🌙 Dunkles Design";

  return (
    <button
      type="button"
      className="sq-theme-toggle"
      onClick={toggle}
      aria-pressed={dark}
      title={label}
    >
      {compact ? (dark ? "☀️" : "🌙") : label}
    </button>
  );
}
