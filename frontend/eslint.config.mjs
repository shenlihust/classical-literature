import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTypescript from "eslint-config-next/typescript";
export default defineConfig([
  ...nextVitals,
  ...nextTypescript,
  globalIgnores([
    ".next/**",
    ".next-*/**",
    ".next-preview/**",
    ".next-timeline/**",
    ".next-life/**",
    ".next-journey/**",
    ".next-quotes/**",
    ".next-school*/**",
    "next-env.d.ts",
  ]),
]);
