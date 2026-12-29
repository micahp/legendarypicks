import { Head, Html, Main, NextScript } from 'next/document'

const nativeShellBootstrap = `
  (function () {
    try {
      var key = 'lp-native-shell';
      var requested = new URLSearchParams(window.location.search).get('lpNativeShell') === '1';
      if (requested) window.localStorage.setItem(key, '1');
      var enabled = requested || window.localStorage.getItem(key) === '1';
      if (enabled) document.documentElement.setAttribute('data-lp-shell', 'native');
    } catch (_) {}
  })();
`

// Theme before first paint, so a light-theme visitor never sees a dark flash: the device's
// saved choice (lib/theme.ts), else dark. Only a saved 'system' follows the device setting.
const themeBootstrap = `
  (function () {
    try {
      var saved = window.localStorage.getItem('lp-theme');
      var theme = saved === 'light' || (saved === 'system' && window.matchMedia
        && window.matchMedia('(prefers-color-scheme: light)').matches) ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', theme);
    } catch (_) { document.documentElement.setAttribute('data-theme', 'dark'); }
  })();
`

export default function Document() {
  return (
    <Html>
      <Head>
        <script dangerouslySetInnerHTML={{ __html: nativeShellBootstrap }} />
        <script dangerouslySetInnerHTML={{ __html: themeBootstrap }} />
        <link rel="preload" href="/fonts/inter-latin-var.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
      </Head>
      <body>
        <Main />
        <NextScript />
      </body>
    </Html>
  )
}
