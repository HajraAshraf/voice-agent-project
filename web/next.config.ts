import type { NextConfig } from 'next';
import { BACKEND_URL } from './lib/backend';

const nextConfig: NextConfig = {
  // Pin the project root to this folder. Otherwise Next.js can pick a parent folder
  // that happens to contain another lockfile.
  outputFileTracingRoot: __dirname,
  turbopack: { root: __dirname },

  // /api/auth/login → backend /auth/login, and so on. Cookies pass through both ways.
  async rewrites() {
    return [{ source: '/api/:path*', destination: `${BACKEND_URL}/:path*` }];
  },
};

export default nextConfig;
