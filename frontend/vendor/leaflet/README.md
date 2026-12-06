# Leaflet 1.9.4 (vendored)

[Leaflet](https://leafletjs.com) draws the map of play spots (#34). It is copied
here instead of loaded from a CDN because the UI is served by the Raspberry Pi,
which may have no internet ([ADR-4](../../../docs/architecture.md#adr-4-front-end-stack-static-html--vanilla-javascript-no-build-step)).

- **Source:** the `leaflet@1.9.4` package of npm (`dist/leaflet.js`,
  `dist/leaflet.css` and the three images the stylesheet refers to). SHA-1 of the
  package: `23fae724e282fa25745aff82ca4d394748db7d8d`, the one npm publishes.
- **Licence:** BSD-2-Clause, in [`LICENSE`](LICENSE).
- **Changes:** none, except that the last line of `leaflet.js`, the comment
  that points to a source map we do not ship, was removed.
- **To update it:** `npm pack leaflet@<version>` in an empty folder and copy the
  same files over these.

It is loaded only when the map screen is opened (`js/leaflet-loader.js`), so the
game screens do not download it.
