import type { NextConfig } from "next";
import withSerwistInit from "@serwist/next";

const withSerwist = withSerwistInit({
  swSrc: "app/sw.ts",
  swDest: "public/sw.js",
  disable: process.env.NODE_ENV === "development",
});

const nextConfig: NextConfig = {
  reactStrictMode: true,
  output: "standalone",
  async rewrites() {
    const defaultBackend =
      process.env.VERCEL === "1"
        ? "https://eldershield-voice.onrender.com"
        : "http://127.0.0.1:8000";
    const backendUrl = (
      process.env.NEXT_PUBLIC_API_URL || defaultBackend
    ).replace(/\/$/, "");
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
};

export default withSerwist(nextConfig);
