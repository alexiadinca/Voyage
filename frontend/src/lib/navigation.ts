/**
 * Opens `path` with a full page load, replacing the current history entry. Unlike the Next.js
 * router, this discards everything held in memory, including the pages and form state that
 * Next.js preserves between client-side navigations.
 */
export function loadPage(path: string): void {
  window.location.replace(path);
}
