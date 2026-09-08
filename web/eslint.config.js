import i18next from "eslint-plugin-i18next";
import tseslint from "typescript-eslint";

// Aucune chaîne visible en dur : tout passe par le catalogue (SPECS §10, CLAUDE.md).
export default tseslint.config(...tseslint.configs.recommended, {
  files: ["src/**/*.{ts,tsx}"],
  ignores: ["src/**/*.test.tsx", "src/test-setup.ts"],
  plugins: { i18next },
  rules: {
    "i18next/no-literal-string": [
      "error",
      { mode: "jsx-text-only", "jsx-attributes": { include: ["placeholder", "title", "aria-label"] } },
    ],
  },
});
