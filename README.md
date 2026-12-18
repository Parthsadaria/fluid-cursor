# Fluid Cursor

Website and public Windows release distribution for **Fluid Cursor** (`https://fluid-cursor.vercel.app/`).

## Structure

- `website/` — Static landing page, interactive WebGL/Canvas demos, SEO assets (`robots.txt`, `sitemap.xml`, `og-image.png`, `favicon.svg`), and downloadable Windows release bundle (`website/downloads/FluidCursor-v1.0.0-win64.zip`).
- `vercel.json` — Vercel static hosting configuration (`outputDirectory: "website"`).
- **Releases** — Tagged binary archives (`FluidCursor-v1.0.0-win64.zip` + SHA-256 `checksums.txt`) published under GitHub Releases.
