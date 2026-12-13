function getBaseUrl(): string {
  const env = (import.meta as { env?: { BASE_URL?: string } }).env;
  return env?.BASE_URL ?? '/';
}

function isProdEnv(): boolean {
  const env = (import.meta as { env?: { PROD?: boolean } }).env;
  return Boolean(env?.PROD);
}

export function injectPwaMetaTags(): void {
  if (typeof document === 'undefined' || !document.head) return;

  const base = getBaseUrl();

  if (!document.querySelector('link[rel="manifest"]')) {
    const manifestLink = document.createElement('link');
    manifestLink.rel = 'manifest';
    manifestLink.href = `${base}manifest.webmanifest`;
    document.head.appendChild(manifestLink);
  }

  if (!document.querySelector('link[rel="apple-touch-icon"]')) {
    const appleIcon = document.createElement('link');
    appleIcon.rel = 'apple-touch-icon';
    appleIcon.href = `${base}icons/app-icon-192.png`;
    document.head.appendChild(appleIcon);
  }

  if (!document.querySelector('link[rel="icon"]')) {
    const iconLink = document.createElement('link');
    iconLink.rel = 'icon';
    iconLink.type = 'image/png';
    iconLink.href = `${base}icons/app-icon-192.png`;
    document.head.appendChild(iconLink);
  }

  if (!document.querySelector('meta[name="theme-color"]')) {
    const themeMeta = document.createElement('meta');
    themeMeta.name = 'theme-color';
    themeMeta.content = '#0b0908';
    document.head.appendChild(themeMeta);
  }
}

export async function registerServiceWorker(): Promise<boolean> {
  if (typeof window === 'undefined' || typeof navigator === 'undefined') {
    return false;
  }
  if (!isProdEnv()) {
    return false;
  }
  if (!('serviceWorker' in navigator)) {
    return false;
  }

  try {
    const base = getBaseUrl();
    await navigator.serviceWorker.register(`${base}sw.js`, { scope: base });
    return true;
  } catch {
    return false;
  }
}

export function initPwaSupport(): void {
  try {
    injectPwaMetaTags();
    void registerServiceWorker();
  } catch {
    // Headless / restricted environment safe fallback
  }
}
