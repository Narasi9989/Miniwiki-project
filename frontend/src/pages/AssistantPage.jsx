import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { FullPageLoader, Spinner } from '../components/Loader';
import MarkdownRenderer from '../components/MarkdownRenderer';
import PageHeader from '../components/PageHeader';
import { useAIStatus } from '../hooks/useAIStatus';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { analyticsService, assistantService, templateService } from '../services/workspaceServices';
import { timeAgo } from '../utils/format';
import { permissions } from '../utils/permissions';

const EXAMPLES = [
  'How do I request VPN access?',
  'What is the leave policy?',
  'How do we deploy to production?',
  'Show DevOps runbooks',
  'How many HR articles are available?',
];

const GROUNDING = {
  database: 'Answered directly from the database (exact figures, not AI-generated).',
  application: 'Answered from built-in knowledge about how this wiki works.',
  articles: 'AI-generated from wiki articles. Check the sources before acting on it.',
};

function SourceList({ title, items, icon = 'file' }) {
  if (!items?.length) return null;
  return (
    <div className="mt-4">
      <div className="field-label">{title}</div>
      <div className="grid-2">
        {items.map((s) => (
          <Link key={s.id} to={`/articles/${s.id}`} className="source-card">
            <span className="flex items-center gap-2 font-medium text-[var(--text)]">
              <Icon name={icon} size={14} /> {s.title}
            </span>
            <small>
              {[s.category?.name, s.author?.name].filter(Boolean).join(' · ')}
            </small>
            {s.excerpt && <small>{s.excerpt}</small>}
          </Link>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ Ask */
function AskTab({ initialQuestion, onConsumed }) {
  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState(null);
  const [history, setHistory] = useState([]);
  const [showRetrieved, setShowRetrieved] = useState({});

  const ask = async (text) => {
    const q = text.trim();
    if (q.length < 3 || asking) return;
    setAsking(true);
    setError(null);
    try {
      const result = await assistantService.ask(q);
      setHistory((h) => [{ id: Date.now(), question: q, ...result }, ...h]);
      setQuestion('');
    } catch (err) {
      setError(getErrorMessage(err, 'Could not get an answer. Please try again.'));
    } finally {
      setAsking(false);
    }
  };

  // A question handed over from the search palette (?q=) is asked once on arrival.
  const handedOver = useRef(false);
  useEffect(() => {
    if (!initialQuestion || handedOver.current) return;
    handedOver.current = true;
    ask(initialQuestion);
    onConsumed?.();
  }, [initialQuestion]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <>
      <form
        className="card ask-form"
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
      >
        <div className="ask-input-row">
          <Icon name="sparkles" size={18} className="ask-input-icon" />
          <input
            className="input"
            placeholder="Ask anything about your team's knowledge…"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            maxLength={500}
            autoFocus
            aria-label="Your question"
          />
          <button type="submit" className="btn btn-primary" disabled={asking || question.trim().length < 3}>
            {asking ? <Spinner size={15} /> : <Icon name="send" size={15} />} Ask
          </button>
        </div>
        {!history.length && !asking && (
          <div className="ask-examples">
            <span>Try:</span>
            {EXAMPLES.map((example) => (
              <button type="button" key={example} className="chip" onClick={() => ask(example)}>
                {example}
              </button>
            ))}
          </div>
        )}
      </form>

      {error && (
        <div className="alert alert-danger">
          <Icon name="alert" size={16} /> {error}
        </div>
      )}
      {asking && (
        <div className="card ask-answer ai-loading">
          <Spinner size={18} /> Retrieving relevant articles and writing an answer…
        </div>
      )}

      {history.map((item) => (
        <article className="card ask-answer" key={item.id}>
          <div className="ask-question">
            <Icon name="user" size={15} /> {item.question}
          </div>
          {item.answered ? (
            <MarkdownRenderer content={item.answer} />
          ) : (
            <div className="alert alert-muted ask-unanswered">
              <Icon name="info" size={16} /> {item.answer}
            </div>
          )}
          {item.explanation && (
            <div className="alert alert-muted mt-3">
              <Icon name="lightbulb" size={16} />
              <span>
                <strong>Why this answer: </strong>
                {item.explanation}
              </span>
            </div>
          )}
          <SourceList title="Sources cited" items={item.sources} />
          <SourceList title="Related reading" items={item.related} icon="layers" />
          {item.retrieved?.length > 0 && (
            <div className="mt-3">
              <button
                className="link-btn text-xs"
                onClick={() => setShowRetrieved((s) => ({ ...s, [item.id]: !s[item.id] }))}
                aria-expanded={Boolean(showRetrieved[item.id])}
              >
                <Icon name="search" size={12} /> {showRetrieved[item.id] ? 'Hide' : 'Show'} the {item.retrieved.length} articles
                retrieved for context
              </button>
              {showRetrieved[item.id] && <SourceList title="Retrieved context (RAG)" items={item.retrieved} icon="search" />}
            </div>
          )}
          <p className="field-hint">
            <Icon name="info" size={12} /> {GROUNDING[item.grounded_by] || GROUNDING.articles}
          </p>
        </article>
      ))}
    </>
  );
}

/* ---------------------------------------------------------------- Draft */
function DraftTab({ initialTopic }) {
  const navigate = useNavigate();
  const { data: templates } = useAsync(() => templateService.list(), []);
  const [topic, setTopic] = useState(initialTopic || '');
  const [templateKey, setTemplateKey] = useState('');
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [draft, setDraft] = useState(null);

  const generate = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setDraft(await assistantService.draft(topic.trim(), templateKey, notes.trim()));
    } catch (err) {
      setError(getErrorMessage(err, 'Could not generate a draft.'));
    } finally {
      setBusy(false);
    }
  };

  const openInEditor = () =>
    navigate('/articles/new', {
      state: { draft: { title: draft.title, content: draft.content, tags: draft.tags }, draftSource: 'AI Assistant' },
    });

  return (
    <div className="dashboard-grid">
      <section className="card panel">
        <form onSubmit={generate} className="flex flex-col gap-4">
          <label>
            <span className="field-label">What should the article cover?</span>
            <input
              className="input"
              value={topic}
              minLength={3}
              maxLength={300}
              required
              placeholder="e.g. Rotating database credentials"
              onChange={(e) => setTopic(e.target.value)}
            />
          </label>
          <div>
            <span className="field-label">Template</span>
            <div className="grid-3">
              <button type="button" className={`card template-card ${templateKey === '' ? 'active' : ''}`} onClick={() => setTemplateKey('')}>
                <strong>
                  <Icon name="file" size={14} /> Free-form
                </strong>
                <p>Let the assistant choose a structure.</p>
              </button>
              {templates?.map((t) => (
                <button
                  type="button"
                  key={t.key}
                  className={`card template-card ${templateKey === t.key ? 'active' : ''}`}
                  onClick={() => setTemplateKey(t.key)}
                >
                  <strong>
                    <Icon name={t.icon} size={14} /> {t.name}
                  </strong>
                  <p>{t.description}</p>
                </button>
              ))}
            </div>
          </div>
          <label>
            <span className="field-label">Notes (optional)</span>
            <textarea
              className="input textarea"
              rows={4}
              maxLength={5000}
              value={notes}
              placeholder="Facts, commands or links the draft should include…"
              onChange={(e) => setNotes(e.target.value)}
            />
          </label>
          {error && (
            <div className="alert alert-danger">
              <Icon name="alert" size={16} /> {error}
            </div>
          )}
          <div className="flex justify-end">
            <button className="btn btn-primary" type="submit" disabled={busy || topic.trim().length < 3}>
              {busy ? <Spinner size={14} /> : <Icon name="wand" size={15} />} Generate draft
            </button>
          </div>
        </form>
      </section>
      <section className="card panel">
        <div className="panel-header">
          <div>
            <h3>Preview</h3>
            <p>Drafts are never published automatically: you review and save them in the editor.</p>
          </div>
          {draft && (
            <button className="btn btn-primary btn-sm" onClick={openInEditor}>
              <Icon name="edit" size={14} /> Open in editor
            </button>
          )}
        </div>
        {busy && (
          <div className="ai-loading">
            <Spinner size={16} /> Writing a draft…
          </div>
        )}
        {!busy && !draft && <p className="muted-text text-sm">Your draft will appear here.</p>}
        {draft && !busy && (
          <>
            <h2 className="mt-0">{draft.title}</h2>
            <div className="mb-3 flex flex-wrap gap-1">
              {draft.tags.map((t) => (
                <span key={t} className="chip chip-sm">
                  #{t}
                </span>
              ))}
            </div>
            <MarkdownRenderer content={draft.content} />
          </>
        )}
      </section>
    </div>
  );
}

/* ----------------------------------------------------------------- Gaps */
function GapsTab({ onDraft }) {
  const { data: gaps, error } = useAsync(() => analyticsService.gaps(), []);
  const [ideas, setIdeas] = useState(null);
  const [busy, setBusy] = useState(false);
  const [aiError, setAiError] = useState(null);

  const suggest = async () => {
    setBusy(true);
    setAiError(null);
    try {
      setIdeas((await assistantService.gapSuggestions()).suggestions);
    } catch (err) {
      setAiError(getErrorMessage(err, 'Could not get recommendations.'));
    } finally {
      setBusy(false);
    }
  };

  if (error) return <EmptyState icon="alert" title="Couldn't load knowledge gaps" description={getErrorMessage(error)} />;
  if (!gaps) return <Spinner />;

  const QueryList = ({ items, empty }) =>
    items.length === 0 ? (
      <p className="muted-text text-sm">{empty}</p>
    ) : (
      items.map((q) => (
        <div className="issue-row" key={q.query}>
          <div className="min-w-0">
            <span className="font-medium text-[var(--text)]">“{q.query}”</span>
            <div className="text-xs text-[var(--text-3)]">
              {q.count}× · last {timeAgo(q.last_seen)}
            </div>
          </div>
          <button className="btn btn-ghost btn-xs" onClick={() => onDraft(q.query)}>
            <Icon name="wand" size={12} /> Draft it
          </button>
        </div>
      ))
    );

  return (
    <>
      <div className="grid-2">
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>
                <Icon name="search" size={15} /> Searches with no results
              </h3>
              <p>People looked for these and found nothing.</p>
            </div>
          </div>
          <QueryList items={gaps.failed_searches} empty="Every recent search found something." />
        </section>
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>
                <Icon name="sparkles" size={15} /> Questions the assistant couldn’t answer
              </h3>
            </div>
          </div>
          <QueryList items={gaps.unanswered_questions} empty="No unanswered questions recently." />
        </section>
      </div>

      <div className="grid-2 mt-4">
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>
                <Icon name="folder" size={15} /> Thin categories
              </h3>
              <p>Categories with few published articles</p>
            </div>
          </div>
          {gaps.thin_categories.length === 0 && <p className="muted-text text-sm">Every category is well covered.</p>}
          {gaps.thin_categories.map((c) => (
            <div className="issue-row" key={c.category_id}>
              <Link to={`/articles?category_id=${c.category_id}`}>{c.name}</Link>
              <span className="muted-text text-xs">
                {c.published} published of {c.total}
              </span>
            </div>
          ))}
          {gaps.untagged_articles > 0 && (
            <p className="field-hint">
              <Icon name="tag" size={12} /> {gaps.untagged_articles} articles have no tags.{' '}
              <Link to="/health?tab=missing_tags">Fix in Knowledge Health</Link>
            </p>
          )}
        </section>
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>
                <Icon name="lightbulb" size={15} /> AI recommendations
              </h3>
              <p>Articles worth writing, based on the gaps above.</p>
            </div>
            <button className="btn btn-secondary btn-sm" onClick={suggest} disabled={busy}>
              {busy ? <Spinner size={14} /> : <Icon name="sparkles" size={14} />} {ideas ? 'Refresh' : 'Recommend'}
            </button>
          </div>
          {aiError && (
            <div className="alert alert-danger">
              <Icon name="alert" size={16} /> {aiError}
            </div>
          )}
          {!ideas && !busy && <p className="muted-text text-sm">Ask the assistant which missing articles would help most.</p>}
          {ideas?.length === 0 && <p className="muted-text text-sm">No recommendations right now.</p>}
          {ideas?.map((s) => (
            <div className="issue-row items-start" key={s.title}>
              <div className="min-w-0">
                <div className="font-medium text-[var(--text)]">{s.title}</div>
                <div className="text-xs text-[var(--text-3)]">
                  {s.category?.name && `${s.category.name} · `}
                  {s.reason}
                </div>
                {s.outline.length > 0 && (
                  <ul className="m-0 mt-1 pl-4 text-xs text-[var(--text-2)]">
                    {s.outline.map((o) => (
                      <li key={o}>{o}</li>
                    ))}
                  </ul>
                )}
              </div>
              <button className="btn btn-ghost btn-xs shrink-0" onClick={() => onDraft(s.title)}>
                <Icon name="wand" size={12} /> Draft it
              </button>
            </div>
          ))}
        </section>
      </div>
    </>
  );
}

/* ----------------------------------------------------------------- Page */
export default function AssistantPage() {
  const { user } = useAuth();
  const aiEnabled = useAIStatus();
  const [params, setParams] = useSearchParams();
  const contributor = permissions.createArticle(user.role);
  const tab = contributor ? params.get('tab') || 'ask' : 'ask';
  const [draftTopic, setDraftTopic] = useState('');

  const tabs = [
    { key: 'ask', label: 'Ask the Wiki', icon: 'sparkles' },
    ...(contributor
      ? [
          { key: 'draft', label: 'Draft an article', icon: 'wand' },
          { key: 'gaps', label: 'Missing knowledge', icon: 'lightbulb' },
        ]
      : []),
  ];
  const go = (key) => setParams(key === 'ask' ? {} : { tab: key }, { replace: true });

  if (aiEnabled === null) return <FullPageLoader label="Loading…" />;

  return (
    <div className="page">
      <PageHeader
        eyebrow="AI"
        title="AI Assistant"
        subtitle="Answers grounded in your wiki, with sources and explanations, plus drafting help and missing-knowledge recommendations."
      />
      {tabs.length > 1 && (
        <div className="tabs" role="tablist">
          {tabs.map((t) => (
            <button key={t.key} role="tab" aria-selected={tab === t.key} className={`tab ${tab === t.key ? 'active' : ''}`} onClick={() => go(t.key)}>
              <Icon name={t.icon} size={14} /> {t.label}
            </button>
          ))}
        </div>
      )}

      {!aiEnabled && tab !== 'gaps' ? (
        <EmptyState
          icon="sparkles"
          title="AI features are turned off"
          description="The AI Assistant is not available on this server. Search still works, and contributors can review knowledge gaps."
          action={
            <Link to="/search" className="btn btn-primary">
              <Icon name="search" size={16} /> Go to search
            </Link>
          }
        />
      ) : (
        <>
          {tab === 'ask' && (
            <AskTab initialQuestion={params.get('q')} onConsumed={() => setParams({}, { replace: true })} />
          )}
          {tab === 'draft' && <DraftTab key={draftTopic} initialTopic={draftTopic} />}
          {tab === 'gaps' && (
            <GapsTab
              onDraft={(topic) => {
                setDraftTopic(topic);
                go('draft');
              }}
            />
          )}
        </>
      )}
    </div>
  );
}
