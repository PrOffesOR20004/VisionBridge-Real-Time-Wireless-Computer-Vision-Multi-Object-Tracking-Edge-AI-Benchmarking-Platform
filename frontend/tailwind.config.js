/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        surface: {
          950: '#070b14',
          900: '#0d1321',
          800: '#151e32',
          700: '#1e293b',
        },
      },
    },
  },
  plugins: [],
};
