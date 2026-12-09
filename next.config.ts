import type { NextConfig } from "next";

// DEPLOY_TARGET=aws builds a static export (the `out/` folder) that the
// FastAPI container serves from AWS Lambda. Without it, Next.js builds
// normally for Vercel, where the Python API runs as a Vercel function.
const isAws = process.env.DEPLOY_TARGET === "aws";

const nextConfig: NextConfig = {
  ...(isAws && {
    output: "export", // Export static HTML/JS files
    images: {
      unoptimized: true, // Required for static export
    },
  }),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  reactStrictMode: true,
};

export default nextConfig;
