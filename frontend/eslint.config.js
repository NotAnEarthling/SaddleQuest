// ESLint (Frontend-Linter) — läuft in der CI vor dem Build. Bewusst kleiner
// Regelsatz wie bei ruff im Backend: Regeln, die echte Fehler finden, kein
// Stil-Streit (Formatierung prüft ESLint hier nicht).
//   lokal: npm run lint          automatisch reparieren: npm run lint -- --fix
import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist/", "node_modules/", "public/"] },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    languageOptions: { globals: globals.browser },
    plugins: { "react-hooks": reactHooks },
    rules: {
      // Hooks nur oben in Komponenten/Hooks, nie in if/Schleifen — sonst
      // vertauscht React den Zustand zwischen Renders.
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
    },
  },
);
