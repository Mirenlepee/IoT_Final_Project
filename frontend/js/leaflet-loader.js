// Loads the vendored Leaflet (vendor/leaflet/) the first time the map is opened.
//
// Leaflet is a classic script that defines a global `L`, so it cannot be
// imported as a module. Loading it here, and not from index.html, keeps its
// 150 kB off the phone for everyone who only plays.

import { ApiError } from './errors.js';

const FOLDER = new URL('../vendor/leaflet/', import.meta.url);
let loading = null;

/** Resolves with Leaflet's `L`. Rejects with an ApiError(code 'map_unavailable') if it cannot load. */
export function loadLeaflet() {
  if (globalThis.L) return Promise.resolve(globalThis.L);

  loading ??= new Promise((resolve, reject) => {
    const style = document.createElement('link');
    style.rel = 'stylesheet';
    style.href = new URL('leaflet.css', FOLDER).href;

    const script = document.createElement('script');
    script.src = new URL('leaflet.js', FOLDER).href;
    script.onload = () => resolve(globalThis.L);
    script.onerror = () => {
      // Forget the attempt, so opening the map again tries once more.
      loading = null;
      script.remove();
      style.remove();
      reject(new ApiError({ code: 'map_unavailable', message: 'leaflet.js did not load' }));
    };
    document.head.append(style, script);
  });
  return loading;
}
