import type { NextConfig } from "next";

const config: NextConfig = {
  distDir:
    process.env.PREVIEW_BUILD_DIR ||
    (process.env.ISOLATED_PREVIEW === "1" ? ".next-preview" : ".next"),
  poweredByHeader: false,
  logging: {
    incomingRequests: { ignore: [/\/api\/auth\//] },
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "same-origin" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};
export default config;
