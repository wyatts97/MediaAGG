/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0f1115",
        panel: "#171a21",
        line: "#262b36",
        ink: "#e6e8ee",
        muted: "#8a92a6",
        accent: "#7c9cff",
        yt: "#ff4d4d",
        rd: "#ff7a2f",
        bs: "#3d9bff",
        tt: "#25f4ee",
        x: "#d0d4dc",
        ok: "#3ecf6e",
        warn: "#f2b33d",
        bad: "#ef4d4d",
      },
      fontFamily: { sans: ["Inter", "system-ui", "Segoe UI", "sans-serif"] },
    },
  },
  plugins: [],
};
