/** @type {import('tailwindcss').Config} */
const SANS = ['"IBM Plex Sans"', 'system-ui', '-apple-system', '"Segoe UI"', 'sans-serif'];

export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        paper: { DEFAULT: '#F4EFE6', 2: '#FBF8F2', 3: '#EAE3D5' },
        ink: { DEFAULT: '#16140F', 2: '#4A453B', 3: '#6F6858' },
        rule: { DEFAULT: '#D9D1BF', 2: '#BDB4A0' },
        rail: { DEFAULT: '#26231C', t: '#CFC8B8' },
        signal: { DEFAULT: '#CF3410', ink: '#B82D0B', tint: '#F6D9CC', wash: '#FBEAE1' },
        ok: { DEFAULT: '#0F6B5C', tint: '#D5E8E0' },
        warn: { DEFAULT: '#8A5A00', mark: '#E0A21B', tint: '#F6E4B8' },
        // Semantic aliases preserved for test & status compatibility
        'high': '#CF3410',
        'on-high': '#FBF8F2',
        'high-container': '#FBEAE1',
        'on-high-container': '#B82D0B',
        'low': '#8A5A00',
        'on-low': '#FBF8F2',
        'low-container': '#F6E4B8',
        'on-low-container': '#8A5A00',
        'success': '#0F6B5C',
        'on-success': '#FBF8F2',
        'success-container': '#D5E8E0',
        'on-success-container': '#0F6B5C',
        'light-primary': '#CF3410',
        'light-on-primary': '#FBF8F2',
        'light-primary-container': '#F6D9CC',
        'light-on-primary-container': '#16140F',
        'light-error': '#CF3410',
        'light-error-container': '#FBEAE1',
        'light-on-error-container': '#B82D0B',
        'light-background': '#F4EFE6',
        'light-surface': '#FBF8F2',
        'light-surface-container-low': '#F4EFE6',
        'light-surface-container': '#EAE3D5',
        'light-on-surface': '#16140F',
        'light-on-surface-variant': '#4A453B',
        'light-outline': '#6F6858',
        'light-outline-variant': '#D9D1BF',
      },
      // Typography lives here: one sans family for everything, mono only for IDs, filenames and raw audit detail.
      fontFamily: {
        sans: SANS,
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'Consolas', 'monospace'],
        display: SANS,
        headline: SANS,
        title: SANS,
        body: SANS,
        label: SANS,
      },
      fontSize: {
        // field and column labels: sentence case, medium weight, no tracking
        label: ['13px', { lineHeight: '18px', letterSpacing: '0.005em', fontWeight: '500' }],
      },
      boxShadow: {
        hard: '6px 6px 0 #16140F',
        hardsm: '3px 3px 0 #16140F',
        drawer: '-24px 0 48px rgba(22,20,15,.14)',
      },
      borderRadius: {
        DEFAULT: '2px',
        sm: '2px',
        md: '2px',
        lg: '4px',
        full: '9999px',
      },
      transitionTimingFunction: {
        out: 'cubic-bezier(.22,1,.36,1)',
      },
    },
  },
  plugins: [
    // Role classes replace the old serif display styles (size and line height stay with each element).
    ({ addUtilities }) =>
      addUtilities({
        '.type-brand': { fontWeight: '600', letterSpacing: '-0.02em' },
        '.type-page': { fontWeight: '600', letterSpacing: '-0.02em', textWrap: 'balance' },
        '.type-title': { fontWeight: '600', letterSpacing: '-0.015em', textWrap: 'balance' },
        '.type-section': { fontWeight: '600', letterSpacing: '-0.01em', textWrap: 'balance' },
        '.type-figure': { fontWeight: '500', letterSpacing: '-0.02em', fontVariantNumeric: 'tabular-nums' },
        '.type-prose': { fontWeight: '400', letterSpacing: '0', textWrap: 'pretty' },
      }),
  ],
};
