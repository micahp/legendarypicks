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

export default function Document() {
  return (
    <Html>
      <Head>
        <script dangerouslySetInnerHTML={{ __html: nativeShellBootstrap }} />
      </Head>
      <body>
        <Main />
        <NextScript />
      </body>
    </Html>
  )
}
