/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          blue: '#2563eb',
          'blue-deep': '#0b1426',
          red: '#dc2626',
          white: '#f8fafc',
        }
      }
    },
  },
  plugins: [],
}
