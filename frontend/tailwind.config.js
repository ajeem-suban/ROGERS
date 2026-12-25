/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        command: ['"Barlow Condensed"', '"Plus Jakarta Sans"', 'sans-serif'],
        sans: ['"Plus Jakarta Sans"', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      colors: {
        brand: {
          blue: '#2563eb',
          'blue-deep': '#0b1426',
          red: '#dc2626',
          white: '#f8fafc',
        },
        identity: {
          accent: 'var(--rogers-accent)',
          hover: 'var(--rogers-accent-hover)',
          soft: 'var(--rogers-accent-soft)',
          border: 'var(--rogers-accent-border)',
          text: 'var(--rogers-accent-text)',
          secondary: 'var(--rogers-accent-secondary)',
        },
      }
    },
  },
  plugins: [],
}
