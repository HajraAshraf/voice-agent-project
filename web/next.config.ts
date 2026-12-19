import type { NextConfig } from 'next';

// Pin the project root to this folder. Otherwise Next.js can pick a parent folder
// that happens to contain another lockfile.
const nextConfig: NextConfig = {
  outputFileTracingRoot: __dirname,
  turbopack: { root: __dirname },
};

export default nextConfig;
