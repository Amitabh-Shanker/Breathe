/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        breathe: {
          green: '#2d7a4f',
          light: '#e8f5ee',
        },
      },
    },
  },
  plugins: [],
}
