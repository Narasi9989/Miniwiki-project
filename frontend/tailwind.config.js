/** Tailwind CSS configuration.
 *
 * Preflight (Tailwind's CSS reset) is disabled because the existing hand-written design system in
 * `src/styles/*.css` already provides its own base/reset styles for every existing page. Enabling
 * preflight here would change margins/typography on pages that were not touched in this pass.
 * New components (Sidebar, Topbar, Dashboard, Collections, Profile, ...) use Tailwind utility
 * classes; everything else keeps using the existing `.card`, `.btn`, etc. classes unchanged.
 */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  corePlugins: {
    preflight: false,
  },
  // Follow the app's theme toggle (data-theme on <html>), not only the OS preference.
  darkMode: ['selector', '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#eef2ff',
          100: '#e0e7ff',
          200: '#c7d2fe',
          300: '#a5b4fc',
          400: '#818cf8',
          500: '#6366f1',
          600: '#4f46e5',
          700: '#4338ca',
          800: '#3730a3',
          900: '#312e81',
        },
      },
      boxShadow: {
        card: '0 1px 2px 0 rgb(0 0 0 / 0.05), 0 1px 3px 0 rgb(0 0 0 / 0.06)',
      },
    },
  },
  plugins: [],
};
