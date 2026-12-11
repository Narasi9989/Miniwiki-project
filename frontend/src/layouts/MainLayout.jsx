import { useCallback, useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import CommandPalette from '../components/CommandPalette';
import Sidebar from '../components/Sidebar';
import Topbar from '../components/Topbar';
import { BookmarksProvider } from '../contexts/BookmarksContext';
import WorkspaceLive from '../live/WorkspaceLive';

const isTyping = (el) => el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName));

export default function MainLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const location = useLocation();
  const openPalette = useCallback(() => setPaletteOpen(true), []);
  const closePalette = useCallback(() => setPaletteOpen(false), []);

  useEffect(() => {
    setSidebarOpen(false);
    // Keep the position when only the query string changes (tabs, filters); jump to an anchor if given.
    if (!location.hash) window.scrollTo({ top: 0 });
  }, [location.pathname, location.hash]);

  // Ctrl/Cmd+K anywhere, or "/" when not typing, opens search.
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      } else if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !isTyping(document.activeElement)) {
        e.preventDefault();
        setPaletteOpen(true);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);

  return (
    <BookmarksProvider>
      <div className="app-shell">
        <a href="#main-content" className="skip-link">
          Skip to content
        </a>
        <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
        <div className="app-main">
          <Topbar onMenuClick={() => setSidebarOpen(true)} onSearch={openPalette} />
          <main className="app-content" id="main-content" tabIndex={-1} key={location.pathname}>
            <Outlet />
          </main>
        </div>
        <CommandPalette open={paletteOpen} onClose={closePalette} />
        <WorkspaceLive />
      </div>
    </BookmarksProvider>
  );
}
