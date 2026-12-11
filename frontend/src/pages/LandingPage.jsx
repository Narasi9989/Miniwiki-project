import { Link } from 'react-router-dom';
import logo from '../assets/logo.svg';
import Icon from '../components/Icon';
import { useAuth } from '../hooks/useAuth';

/* Every item here describes a feature that exists in this app. */
const FEATURES = [
  {
    icon: 'layers',
    title: 'Collections',
    text: 'Group pages by team or topic (onboarding, runbooks, policies) so people know where to look.',
  },
  {
    icon: 'search',
    title: 'Search that finds it',
    text: 'Search titles, tags and page text from anywhere with Ctrl K, with filters for category, tags and author.',
  },
  {
    icon: 'users',
    title: 'Live, together',
    text: 'See who is reading or editing a page, get told the moment it changes, and never overwrite someone’s work by accident.',
  },
  {
    icon: 'inbox',
    title: 'Reviews before publishing',
    text: 'Editors write drafts and ask a colleague to review them. Admins can require an approval before anything is published.',
  },
  {
    icon: 'history',
    title: 'Full history',
    text: 'Every save is kept. Compare any two versions and restore an older one in a click.',
  },
  {
    icon: 'sparkles',
    title: 'Ask the wiki',
    text: 'Optional AI answers questions from your own pages and links its sources. With Ollama it runs on your own machine.',
  },
];

export default function LandingPage() {
  const { user } = useAuth();
  const appLink = user ? '/' : '/login';
  const year = new Date().getFullYear();

  const ctas = (
    <div className="landing-ctas">
      <div className="landing-cta">
        <Link to={user ? '/' : '/login?mode=register'} className="landing-btn landing-btn-primary">
          {user ? 'Go to your workspace' : 'Get started'} <span aria-hidden="true">→</span>
        </Link>
        <span className="landing-cta-note">{user ? `Signed in as ${user.name}` : 'Create your account in a minute'}</span>
      </div>
      {!user && (
        <div className="landing-cta">
          <Link to="/login" className="landing-btn landing-btn-secondary">
            Sign in
          </Link>
          <span className="landing-cta-note">Already on the team</span>
        </div>
      )}
    </div>
  );

  return (
    <div className="landing">
      <header className="landing-header">
        <Link to="/welcome" className="landing-logo" aria-label="Mini Wiki home">
          <img src={logo} alt="" width={30} height={30} />
          <span>Mini Wiki</span>
        </Link>
        <nav className="landing-nav" aria-label="Site">
          <a href="#features">Features</a>
          {!user && <Link to="/login">Sign in</Link>}
          <Link to={appLink} className="landing-open">
            Open app
          </Link>
        </nav>
      </header>

      <main>
        <section className="landing-hero">
          <h1>Your team’s knowledge, in one place</h1>
          <p>
            Tired of asking the same questions in chat, or digging through old files to find the latest process? Mini Wiki keeps
            your team’s how-tos, runbooks and policies organised, searchable and up to date.
          </p>
          {ctas}
        </section>

        <section id="features" className="landing-features" aria-labelledby="features-title">
          <h2 id="features-title">Everything a team wiki needs, nothing it doesn’t</h2>
          <ul>
            {FEATURES.map((f) => (
              <li key={f.title} className="landing-feature">
                <span className="landing-feature-icon">
                  <Icon name={f.icon} size={20} />
                </span>
                <h3>{f.title}</h3>
                <p>{f.text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="landing-final" aria-labelledby="final-title">
          <h2 id="final-title">Ready to get everyone on the same page?</h2>
          {ctas}
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-footer-inner">
          <Link to="/welcome" className="landing-logo" aria-label="Mini Wiki home">
            <img src={logo} alt="" width={30} height={30} />
            <span>Mini Wiki</span>
          </Link>
          <div className="landing-footer-col">
            <h3>Product</h3>
            <a href="#features">Features</a>
            <Link to={appLink}>Open app</Link>
          </div>
          <div className="landing-footer-col">
            <h3>Account</h3>
            {user ? (
              <Link to="/profile">Your profile</Link>
            ) : (
              <>
                <Link to="/login">Sign in</Link>
                <Link to="/login?mode=register">Create account</Link>
                <Link to="/forgot-password">Forgot password</Link>
              </>
            )}
          </div>
        </div>
        <div className="landing-copy">© {year} Mini Wiki</div>
      </footer>
    </div>
  );
}
