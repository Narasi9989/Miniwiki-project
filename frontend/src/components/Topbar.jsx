import { Link } from 'react-router-dom';
import logo from '../assets/logo.svg';
import Icon from './Icon';

/**
 * Small-screen bar only (Outline has no global header on desktop: each page carries its own actions).
 * Opens the sidebar, links home, and opens quick search.
 */
export default function Topbar({ onMenuClick, onSearch }) {
  return (
    <header className="topbar mobile-bar">
      <button className="icon-btn menu-btn" onClick={onMenuClick} aria-label="Open navigation">
        <Icon name="menu" />
      </button>
      <Link to="/" className="mobile-brand">
        <img src={logo} alt="" width={24} height={24} />
        <span>Mini Wiki</span>
      </Link>
      <button type="button" className="icon-btn" onClick={onSearch} aria-haspopup="dialog" aria-label="Search">
        <Icon name="search" />
      </button>
    </header>
  );
}
