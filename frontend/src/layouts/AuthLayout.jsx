import logo from '../assets/logo.svg';
import Icon from '../components/Icon';
import { useTheme } from '../hooks/useTheme';

const FEATURES = [
  { icon: 'book', title: 'Centralised knowledge', text: 'Policies, runbooks and guides in one searchable place.' },
  { icon: 'history', title: 'Full version history', text: 'Every edit is tracked and can be compared or restored.' },
  { icon: 'shield', title: 'Role based access', text: 'Admins, editors and viewers each see what they need.' },
];

export default function AuthLayout({ children }) {
  const { theme, toggleTheme } = useTheme();
  return (
    <div className="auth-shell">
      <section className="auth-hero">
        <div className="auth-hero-inner">
          <div className="auth-brand">
            <img src={logo} alt="" width={44} height={44} />
            <div>
              <div className="brand-name">Mini Wiki</div>
              <div className="brand-sub">Internal Knowledge Base</div>
            </div>
          </div>
          <h1>
            Your team&apos;s knowledge,
            <br />
            <span>organised and always current.</span>
          </h1>
          <ul className="auth-features">
            {FEATURES.map((f) => (
              <li key={f.title}>
                <span className="auth-feature-icon">
                  <Icon name={f.icon} size={18} />
                </span>
                <div>
                  <strong>{f.title}</strong>
                  <p>{f.text}</p>
                </div>
              </li>
            ))}
          </ul>
          <div className="auth-hero-footer">© {new Date().getFullYear()} Mini Wiki · Internal use only</div>
        </div>
        <div className="auth-orb orb-1" />
        <div className="auth-orb orb-2" />
      </section>
      <section className="auth-panel">
        <button className="icon-btn auth-theme" onClick={toggleTheme} aria-label="Toggle theme">
          <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
        </button>
        {children}
      </section>
    </div>
  );
}
