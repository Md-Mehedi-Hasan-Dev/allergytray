module.exports = {
  content: ["../templates/**/*.html", "../static/js/**/*.js"],
  theme: {
    extend: {
      colors: {
        brand: { 50: "#eef6f6", 100: "#d5eaea", 500: "#2a8a8a", 700: "#17686a", 800: "#115355", 900: "#0c3d3f" },
      },
      fontFamily: { sans: ["Inter", "Segoe UI", "system-ui", "-apple-system", "Roboto", "Helvetica Neue", "Arial", "sans-serif"] },
    },
  },
  plugins: [],
};
