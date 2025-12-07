/** @type {import('tailwindcss').Config} */
export default {
  content: [
    './index.html',
    './src/**/*.{js,jsx,ts,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        utcBlue: '#153e75',
        utcGold: '#f7c948',
        utcTeal: '#008c99',
      },
    },
  },
  plugins: [],
}



