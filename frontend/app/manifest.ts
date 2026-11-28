import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "ElderShield Voice",
    short_name: "ElderShield",
    description: "Voice-first elderly safety and family assistance",
    start_url: "/elder",
    display: "standalone",
    background_color: "#fafaf7",
    theme_color: "#1e3a8a",
    icons: [
      {
        src: "/icon-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/icon-512.png",
        sizes: "512x512",
        type: "image/png",
      },
    ],
  };
}
