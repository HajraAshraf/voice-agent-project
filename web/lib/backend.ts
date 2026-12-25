/** Where the FastAPI backend runs. The browser never calls it directly: Next.js passes
 * every /api/* request on to it, so the login cookie belongs to this site. */
export const BACKEND_URL = process.env.BACKEND_URL ?? 'http://localhost:8000';
