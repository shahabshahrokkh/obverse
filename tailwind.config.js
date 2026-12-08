/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./templates/**/*.html",
    "./apps/**/templates/**/*.html",
    "./static/js/**/*.js",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Vazirmatn', 'Inter Tight', 'Helvetica Neue', 'Arial', 'sans-serif'],
        display: ['Inter Tight', 'Vazirmatn', 'Helvetica Neue', 'Arial', 'sans-serif'],
      },
      colors: {
        obv: {
          bg: '#e4e4e4',
          surface: '#f2f2f2',
          ink: '#0d0d0d',
          mute: '#8b8b8b',
          blue: '#1747e6',
        },
      },
    },
  },
  plugins: [],
}
