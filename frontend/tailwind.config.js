/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          900: '#0a0a0f',
          800: '#13131a',
          700: '#1c1c25',
          600: '#272733',
          500: '#3a3a48',
          400: '#6f6f80',
          300: '#a8a8b8',
          200: '#d4d4dc',
          100: '#eeeef2',
        },
        accent: {
          500: '#ff3366',
          400: '#ff5c85',
        },
        brand: {
          500: '#7c5cff',
          400: '#9a82ff',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        glow: '0 0 0 1px rgba(124,92,255,0.4), 0 8px 32px -8px rgba(124,92,255,0.3)',
      },
    },
  },
  plugins: [],
};
