# Omega Squadrons Cloudflare Multiplayer Backend (`omega-squadrons-mp`)

Free ($0/month), GDPR/DSGVO-compliant Cloudflare Workers + EU Durable Objects backend hosting **strictly 2 dedicated 6v6 Starfighter Assault servers**:

1. **`cw-main` — Clone Wars Assault (6v6):** Republic vs. CIS (`coruscant`, `geonosis`, `geonosis_rings`, `kamino`, `naboo`, `lucrehulk_dock`, `umbara`, `mustafar`)
2. **`gcw-main` — Galactic Civil War Assault (6v6):** Rebellion vs. Empire (`scarif`, `death_star`, `hoth`, `hoth_asteroids`, `bespin_sunset`, `bespin_day`, `endor_executor`, `atollon`, `tatooine`, `fondor`)

## Option A: Automatic Deploy via GitHub Actions (Recommended)

In GitHub -> `Luuke42/omegasquadrons` -> **Settings -> Secrets and variables -> Actions**, add two repository secrets:
- `CLOUDFLARE_API_TOKEN` (Cloudflare API Token with *Edit Cloudflare Workers* template)
- `CLOUDFLARE_ACCOUNT_ID` (your Cloudflare Account ID from the Cloudflare Dashboard)

Then go to **Actions -> Deploy Omega Squadrons Cloudflare Multiplayer -> Run workflow** (or push any change under `cloudflare-multiplayer/`). Your worker goes live immediately at:
`https://omega-squadrons-mp.omegasim.workers.dev`

## Option B: Local Deploy (requires Node.js 18+)

```bash
cd cloudflare-multiplayer
npm install
npx wrangler login
npx wrangler deploy
```
