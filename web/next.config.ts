import type { NextConfig } from "next";

const LOCAL_API = "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  output: "standalone",

  // The browser only talks to Next.js, so the session cookie needs no CORS.
  async rewrites() {
    const api = process.env.API_URL ?? LOCAL_API;
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};

export default nextConfig;
