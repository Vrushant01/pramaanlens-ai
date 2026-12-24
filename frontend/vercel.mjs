// Vercel project root: frontend/. Never put account credentials in this URL.
const origin = process.env.PRAMAAN_API_ORIGIN;
const label = '[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?';
const railway = new RegExp(`^https://${label}\\.up\\.railway\\.app$`);
if (!origin || !railway.test(origin) || new URL(origin).origin !== origin) {
  throw new Error('Set PRAMAAN_API_ORIGIN to your HTTPS Railway origin without a path or trailing slash.');
}

export const config = {
  framework: 'vite',
  installCommand: 'npm ci',
  buildCommand: 'npm run build',
  outputDirectory: 'dist',
  rewrites: [{ source: '/api/:path*', destination: `${origin}/api/:path*` }],
  headers: [{
    source: '/api/:path*',
    headers: [
      { key: 'x-vercel-enable-rewrite-caching', value: '0' },
      { key: 'Cache-Control', value: 'private, no-store' },
    ],
  }],
};
