// ESLint for archview's JavaScript (ADR 0028): `npm ci`, then `npm run lint:js`.
// The recommended rules, no rule turned off, and no eslint-disable comments: a finding
// is fixed in the code.

import js from "@eslint/js";
import { defineConfig, globalIgnores } from "eslint/config";
import globals from "globals";

export default defineConfig([
  globalIgnores([
    "src/archview/ui/vendor/",  // third-party, minified
    "tests/fixtures/",          // code archview analyses, not archview's own
    ".claude/", "**/.venv/", "_site/", "dist/",
  ]),
  {
    linterOptions: { noInlineConfig: true, reportUnusedDisableDirectives: "error" },
  },
  js.configs.recommended,
  {
    // The viewer runs in the browser. index.html loads vendor/viz-global.js (Viz) and
    // vendor/highlight.min.js (hljs) before it.
    files: ["src/archview/ui/**/*.js"],
    languageOptions: { globals: { ...globals.browser, Viz: "readonly", hljs: "readonly" } },
  },
  {
    // The hosted viewer's pages run in the browser too.
    files: ["hosted/src/archview_hosted/site/**/*.js"],
    languageOptions: { globals: globals.browser },
  },
  {
    // The viewer's tests, the TypeScript reader, the scripts and this file run in Node.
    files: [
      "tests/ui/**/*.mjs",
      "hosted/tests/site/**/*.mjs",
      "scripts/**/*.mjs",
      "src/archview/extract/**/*.mjs",
      "video/scripts/**/*.mjs",
      "eslint.config.js",
    ],
    languageOptions: { globals: globals.node },
  },
]);
