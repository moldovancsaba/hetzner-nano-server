# Combined exchange results

This authenticated browser view uses only General Design System components, pinned to the package version in package-lock.json. It reads the factory's server-side snapshot proxy; a machine credential never reaches the browser. Refresh is manual. There is no browser polling or additional notification schedule.

Install with npm ci (the packages are public on npmjs), build with npm run build, and serve the resulting dist directory through the protected factory route /factory/exchange/. Keep /factory/exchange-snapshot behind the existing browser gate. Direct unauthenticated access must fail at that gate. Static responses disallow inline scripts; React and GDS styles use the factory's documented content policy.

The response reader enforces a byte bound while streaming and validates scopes, timestamps, nonnegative metrics, coverage and duplicate clients before displaying anything. A failed refresh retains the last verified snapshot. Source receipt, qualification, operation acceptance, confirmed fields and publication have distinct meanings. Missing evidence is explicit. No raw contacts or source page bodies are rendered.

Run Playwright with playwright.config.ts from the repository root after building. The tests use synthetic responses and cover keyboard skip/focus/refresh, automated accessibility, narrow/forced-color/reduced-motion error handling, dark-mode empty/stale states and malformed-response recovery. A manual screen-reader review remains a release check; automated accessibility is not a substitute.

Deployment requires the existing browser gate, factory snapshot configuration and private dashboard credential. Source production and gap tasks are independently disabled by default. See the canonical integration release manifest for separate business rollout gates.

For a metadata-only deployment, ops/deploy_metadata.py in the integration package installs the built assets directly behind the existing Caddy browser gate and injects a scoped snapshot credential only in its private server-side proxy snippet. This avoids restarting business workers. The helper defaults to a dry run, refuses an active/nonempty business exchange, takes a consistent private backup, validates the proxy and restores prior code/proxy on failure. Its --apply mode requires the private credential file and SSH access. The factory proxy remains available for installations using its configured dashboard route.

The company overview now uses the same GDS application at /factory/; the exchange view remains at /factory/exchange/. Native projects, team, waiting work, recent runs, coverage, model/search allowance, metered spend, support knowledge, client connections and recovery status remain available. Detailed measures use keyboard-operated GDS disclosures. Both views refresh manually and preserve their last validated data on failure. A refreshed button remains focusable while its aria-disabled state prevents overlapping actions.

The exchange view includes bounded per-client delivery history: source offered, durable intake, processing, causal wait, operation acceptance and readback/publication. The broker supplies typed aggregate/history contracts; no destination or machine credential reaches the browser. Failed refreshes use the GDS inline alert. The Playwright tests verify both shells, the two sign-in pages, disclosures, responsive layout, history, malformed/error recovery and zero reported WCAG findings. Manual screen-reader review remains a release evidence item.

`../login.html` and `../login-refused.html`, the access gate's sign-in pages, are generated: `src/Login.tsx` is the page, `src/theme/gateTheme.ts` holds its brand choices, and `npm run build && npm run login` writes both files as static HTML with the GDS rules they use inlined. It also copies the one font file they load, `../inter-latin-wght-normal.woff2` (Inter, Latin), and its licence, `../inter-license.txt`. The pages run no script, as the gate's content policy requires, and always show the light scheme. Do not edit these files by hand.

The dashboards' fonts are in `dist/assets` and come from this server too. The build writes them as files, never as `data:` URLs, which the content policy refuses.

`npm run check` builds, compares the generated pages and font with the source, runs the GDS compliance check (`gds-adoption.json`, no exceptions) and runs Playwright. Set `CHROMIUM_EXECUTABLE` to use an installed Chrome or Chromium.
