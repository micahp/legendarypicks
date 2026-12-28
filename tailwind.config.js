/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./pages/**/*.{js,ts,jsx,tsx}",
    "./components/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      colors: {
        ink: {
          950: '#0a0a0a',
          900: '#0f0f11',
          800: '#18181b',
          700: '#27272a',
        },
        // Theme-aware colors for the pages that follow the light/dark toggle (styles/globals.css).
        lp: {
          bg: 'rgb(var(--c-bg) / <alpha-value>)',
          card: 'rgb(var(--c-card) / <alpha-value>)',
          sunk: 'rgb(var(--c-sunk) / <alpha-value>)',
          line: 'rgb(var(--c-line) / <alpha-value>)',
          text: 'rgb(var(--c-text) / <alpha-value>)',
          muted: 'rgb(var(--c-muted) / <alpha-value>)',
          brand: 'rgb(var(--c-brand) / <alpha-value>)',
          accent: 'rgb(var(--c-accent) / <alpha-value>)',
          live: 'rgb(var(--c-live) / <alpha-value>)',
          'on-accent': 'rgb(var(--c-on-accent) / <alpha-value>)',
          pos: 'rgb(var(--c-pos) / <alpha-value>)',
          neg: 'rgb(var(--c-neg) / <alpha-value>)',
        },
        brand: {
          emerald: '#22c55e',
          neon: '#84ff00',
          punch: '#ff3d71',
        },
      },
      boxShadow: {
        card: '0 8px 24px rgba(0,0,0,0.35)',
      },
    },
  },
  plugins: [],
} 