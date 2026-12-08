/** Hands a fetched file to the browser as a download with the given name. */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.rel = "noopener";
  document.body.append(link);
  link.click();
  link.remove();
  // Let the browser start reading the file before the URL is released.
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
