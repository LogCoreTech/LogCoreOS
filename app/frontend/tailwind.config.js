import { LAYER_DIR } from './layer.paths.js'

/** @type {import('tailwindcss').Config} */
export default {
  // The private layer's modules use Tailwind classes too (see layer.paths.js).
  content: ['./index.html', './src/**/*.{js,jsx}', `${LAYER_DIR}/**/*.{js,jsx}`],
  // 'selector' = :where(.dark, .dark *): the dark part adds no weight, so a plain
  // colour class on a shared piece (btn-ghost text-red-600) still wins in dark mode.
  darkMode: 'selector',
  theme: {
    extend: {
      // Loqva's Modern look (UI overhaul, 2026-11-30): every neutral is a CSS
      // variable (src/index.css), so light and dark are one block of values and
      // the ~1,800 existing charcoal-* classes take the new palette as they are.
      colors: {
        orange: {
          400: 'rgb(var(--accent-400) / <alpha-value>)',
          500: 'rgb(var(--accent-500) / <alpha-value>)',
          600: 'rgb(var(--accent-600) / <alpha-value>)',
        },
        charcoal: {
          50:  'rgb(var(--n-50) / <alpha-value>)',
          100: 'rgb(var(--n-100) / <alpha-value>)',
          200: 'rgb(var(--n-200) / <alpha-value>)',
          300: 'rgb(var(--n-300) / <alpha-value>)',
          400: 'rgb(var(--n-400) / <alpha-value>)',
          500: 'rgb(var(--n-500) / <alpha-value>)',
          600: 'rgb(var(--n-600) / <alpha-value>)',
          700: 'rgb(var(--n-700) / <alpha-value>)',
          800: 'rgb(var(--n-800) / <alpha-value>)',
          900: 'rgb(var(--n-900) / <alpha-value>)',
          950: 'rgb(var(--n-950) / <alpha-value>)',
        },
        white: 'rgb(var(--n-0) / <alpha-value>)',
        black: 'rgb(var(--n-1000) / <alpha-value>)',
        gray: { 100: 'rgb(var(--fg-dark) / <alpha-value>)' },
        page: 'rgb(var(--page-bg) / <alpha-value>)',
        fg: 'rgb(var(--fg) / <alpha-value>)',
        'on-accent': 'rgb(var(--on-accent) / <alpha-value>)',
      },
      fontFamily: {
        sans: ['"Geist Variable"', 'system-ui', 'sans-serif'],
        display: ['"Fraunces Variable"', 'Georgia', 'serif'],
      },
    },
  },
  plugins: [],
}
