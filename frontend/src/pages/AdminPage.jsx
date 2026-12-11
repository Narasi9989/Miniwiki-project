import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { FullPageLoader, Spinner } from '../components/Loader';
import PageHeader from '../components/PageHeader';
import RoleBadge from '../components/RoleBadge';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../hooks/useToast';
import { aiService } from '../services/aiService';
import { adminService } from '../services/workspaceServices';
import { formatDateTime, timeAgo } from '../utils/format';

const TOGGLES = [
  {
    key: 'require_review_to_publish',
    label: 'Require an approved review to publish',
    hint: 'Editors must get a reviewer’s approval before an article can be published. Admins can still publish directly.',
  },
  {
    key: 'editors_can_approve',
    label: 'Editors can approve reviews',
    hint: 'When off, only administrators can approve or request changes.',
  },
  {
    key: 'allow_self_review',
    label: 'Allow authors to review their own articles',
    hint: 'Usually off, so every approval comes from a second person.',
  },
  {
    key: 'viewers_can_comment',
    label: 'Viewers can comment',
    hint: 'Let read-only users join discussions on published articles.',
  },
];

function Kpi({ label, value, icon, hint }) {
  return (
    <div className="card kpi">
      <div className="kpi-label">
        <Icon name={icon} size={13} /> {label}
      </div>
      <div className="kpi-value">{value ?? '—'}</div>
      {hint && <div className="kpi-hint">{hint}</div>}
    </div>
  );
}

function SettingsForm({ initial, onSaved }) {
  const toast = useToast();
  const [form, setForm] = useState(initial);
  const [saving, setSaving] = useState(false);
  useEffect(() => setForm(initial), [initial]);
  const dirty = JSON.stringify(form) !== JSON.stringify(initial);

  const save = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const changes = Object.fromEntries(Object.entries(form).filter(([k, v]) => initial[k] !== v));
      onSaved(await adminService.updateSettings(changes));
      toast.success('Workspace settings saved');
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={save} className="flex flex-col gap-4">
      <div className="grid-2">
        <label>
          <span className="field-label">Workspace name</span>
          <input
            className="input"
            value={form.workspace_name}
            minLength={2}
            maxLength={80}
            required
            onChange={(e) => setForm({ ...form, workspace_name: e.target.value })}
          />
        </label>
        <label>
          <span className="field-label">Tagline</span>
          <input
            className="input"
            value={form.workspace_tagline}
            maxLength={160}
            onChange={(e) => setForm({ ...form, workspace_tagline: e.target.value })}
          />
        </label>
      </div>

      <div className="flex flex-col">
        {TOGGLES.map((t) => (
          <div className="issue-row" key={t.key}>
            <div className="min-w-0">
              <div className="font-medium text-[var(--text)]">{t.label}</div>
              <div className="text-xs text-[var(--text-3)]">{t.hint}</div>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={form[t.key]}
              aria-label={t.label}
              className={`switch ${form[t.key] ? 'on' : ''}`}
              onClick={() => setForm({ ...form, [t.key]: !form[t.key] })}
            />
          </div>
        ))}
      </div>

      <div className="grid-2">
        <label>
          <span className="field-label">Mark articles stale after (days)</span>
          <input
            className="input"
            type="number"
            min={7}
            max={730}
            required
            value={form.stale_after_days}
            onChange={(e) => setForm({ ...form, stale_after_days: Number(e.target.value) })}
          />
          <span className="field-hint">Used by the Knowledge Health Center (7–730).</span>
        </label>
        <label>
          <span className="field-label">Health alert threshold (score)</span>
          <input
            className="input"
            type="number"
            min={0}
            max={100}
            required
            value={form.health_alert_threshold}
            onChange={(e) => setForm({ ...form, health_alert_threshold: Number(e.target.value) })}
          />
          <span className="field-hint">Admins are notified when a scan scores below this.</span>
        </label>
      </div>

      <div className="flex justify-end gap-2">
        <button type="button" className="btn btn-ghost" disabled={!dirty || saving} onClick={() => setForm(initial)}>
          Reset
        </button>
        <button type="submit" className="btn btn-primary" disabled={!dirty || saving}>
          {saving ? <Spinner size={14} /> : <Icon name="check" size={15} />} Save settings
        </button>
      </div>
    </form>
  );
}

export default function AdminPage() {
  const { data: overview, error } = useAsync(() => adminService.overview(), []);
  const { data: settings, setData: setSettings } = useAsync(() => adminService.settings(), []);
  const { data: matrix } = useAsync(() => adminService.permissions(), []);

  if (error) return <EmptyState icon="alert" title="Couldn't load the admin panel" description={getErrorMessage(error)} />;
  if (!overview) return <FullPageLoader label="Loading admin panel…" />;

  const groups = matrix
    ? matrix.permissions.reduce((acc, p) => {
        (acc[p.group] ||= []).push(p);
        return acc;
      }, {})
    : {};

  return (
    <div className="page">
      <PageHeader
        eyebrow="Administration"
        title="Admin Panel"
        subtitle="Workspace settings, roles and permissions, and system status."
        actions={
          <Link className="btn btn-secondary" to="/users">
            <Icon name="users" size={15} /> Manage users
          </Link>
        }
      />

      <div className="kpi-grid">
        <Kpi
          label="Users"
          value={overview.users_total}
          icon="users"
          hint={Object.entries(overview.users_by_role)
            .map(([r, n]) => `${n} ${r.toLowerCase()}`)
            .join(' · ')}
        />
        <Kpi label="Articles" value={overview.articles_total} icon="file" />
        <Kpi label="Pending reviews" value={overview.reviews_pending} icon="inbox" />
        <Kpi label="Comments" value={overview.comments_total} icon="message" />
        <Kpi label="Activity (7 days)" value={overview.activity_last_7_days} icon="activity" />
        <Kpi
          label="Health score"
          value={overview.last_health_score}
          icon="heartPulse"
          hint={overview.last_health_scan_at ? `scanned ${timeAgo(overview.last_health_scan_at)}` : 'never scanned'}
        />
      </div>

      <div className="dashboard-grid mt-4">
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>
                <Icon name="settings" size={15} /> Workspace settings
              </h3>
              <p>These settings change how publishing, reviews and health checks behave.</p>
            </div>
          </div>
          {settings ? <SettingsForm initial={settings} onSaved={setSettings} /> : <Spinner />}
        </section>

        <div className="dashboard-side">
          <section className="card panel">
            <div className="panel-header">
              <div>
                <h3>
                  <Icon name="info" size={15} /> System
                </h3>
              </div>
            </div>
            <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
              <dt className="muted-text">AI assistant</dt>
              <dd className="m-0">
                {overview.ai_enabled ? (
                  <span className="badge badge-success">
                    <Icon name="check" size={11} /> On · {overview.ai_provider}
                  </span>
                ) : (
                  <span className="badge badge-muted">Off</span>
                )}
              </dd>
              <dt className="muted-text">Semantic search</dt>
              <dd className="m-0">{overview.semantic_search}</dd>
              <dt className="muted-text">Database</dt>
              <dd className="m-0">{overview.database}</dd>
              <dt className="muted-text">Schema version</dt>
              <dd className="m-0">{overview.schema_version || '—'}</dd>
              <dt className="muted-text">Unread notifications</dt>
              <dd className="m-0">{overview.notifications_unread}</dd>
              <dt className="muted-text">Last health scan</dt>
              <dd className="m-0">{overview.last_health_scan_at ? formatDateTime(overview.last_health_scan_at) : '—'}</dd>
            </dl>
          </section>
          {matrix && (
            <section className="card panel">
              <div className="panel-header">
                <div>
                  <h3>
                    <Icon name="users" size={15} /> Roles
                  </h3>
                </div>
              </div>
              <ul className="m-0 flex list-none flex-col gap-3 p-0">
                {matrix.roles.map((r) => (
                  <li key={r.role}>
                    <div className="flex items-center justify-between gap-2">
                      <RoleBadge role={r.role} />
                      <span className="muted-text text-xs">
                        {r.user_count} user{r.user_count === 1 ? '' : 's'}
                      </span>
                    </div>
                    <p className="m-0 mt-1 text-xs text-[var(--text-2)]">{r.description}</p>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>

      <AIConnectionPanel />

      {matrix && (
        <section className="card panel mt-4">
          <div className="panel-header">
            <div>
              <h3>Permission matrix</h3>
              <p>
                What each role can do. Rows marked <Icon name="settings" size={11} /> follow the workspace settings above;
                change a person’s role on the Users page.
              </p>
            </div>
          </div>
          <div className="table-scroll">
            <table className="chart-table">
              <thead>
                <tr>
                  <th>Permission</th>
                  {matrix.roles.map((r) => (
                    <th key={r.role}>{r.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {Object.entries(groups).map(([group, rows]) => [
                  <tr key={group}>
                    <td colSpan={matrix.roles.length + 1} className="pt-4 text-xs font-bold uppercase tracking-wide text-[var(--text-3)]">
                      {group}
                    </td>
                  </tr>,
                  ...rows.map((p) => (
                    <tr key={p.key}>
                      <td>
                        <span className="text-[var(--text)]">{p.label}</span>
                        {p.configurable && (
                          <span title="Controlled by a workspace setting" className="ml-1 text-[var(--text-3)]">
                            <Icon name="settings" size={11} />
                          </span>
                        )}
                        {p.note && <div className="text-xs text-[var(--text-3)]">{p.note}</div>}
                      </td>
                      {matrix.roles.map((r) => (
                        <td key={r.role}>
                          {p.roles.includes(r.role) ? (
                            <span className="text-[var(--success)]" aria-label="Allowed">
                              <Icon name="check" size={15} />
                            </span>
                          ) : (
                            <span className="text-[var(--text-3)]" aria-label="Not allowed">
                              —
                            </span>
                          )}
                        </td>
                      ))}
                    </tr>
                  )),
                ])}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}

const CHECK_ROWS = [
  ['reachable', 'Ollama server reachable'],
  ['model_installed', 'Chat model installed'],
  ['embed_model_installed', 'Embedding model installed (optional, improves search)'],
];

/** Checks the local Ollama connection on demand: server reachable, models installed. */
function AIConnectionPanel() {
  const [result, setResult] = useState(null);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState(null);

  const check = async () => {
    setChecking(true);
    setError(null);
    try {
      setResult(await aiService.diagnostics());
    } catch (err) {
      setError(getErrorMessage(err, 'Could not run the connection check.'));
    } finally {
      setChecking(false);
    }
  };

  return (
    <section className="card panel mt-4" aria-labelledby="ai-conn-title">
      <div className="panel-header">
        <div>
          <h3 id="ai-conn-title">AI connection</h3>
          <p>Checks the local AI model the assistant uses. Wiki content stays on this computer with Ollama.</p>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={check} disabled={checking}>
          {checking ? <Spinner size={14} /> : <Icon name="refresh" size={15} />} {result ? 'Check again' : 'Check connection'}
        </button>
      </div>
      {error && (
        <div className="alert alert-danger" role="alert">
          <Icon name="alert" size={16} /> {error}
        </div>
      )}
      {!result && !error && <p className="text-sm text-[var(--text-3)]">Not checked yet.</p>}
      {result && (
        <div className="ai-check">
          <div className={`alert ${result.ok ? 'alert-success' : 'alert-warning'}`} role="status">
            <Icon name={result.ok ? 'check' : 'alert'} size={16} /> {result.message}
          </div>
          <dl className="ai-check-grid">
            <dt>Provider</dt>
            <dd>{result.provider}{result.enabled ? '' : ' (AI_ENABLED is off)'}</dd>
            {result.base_url && (
              <>
                <dt>Server</dt>
                <dd><code>{result.base_url}</code></dd>
              </>
            )}
            <dt>Model</dt>
            <dd><code>{result.model}</code></dd>
            {result.provider === 'ollama' &&
              CHECK_ROWS.map(([key, label]) => (
                <div key={key} className="contents">
                  <dt>{label}</dt>
                  <dd>
                    {result[key] === null ? '—' : result[key] ? (
                      <span className="text-[var(--success)]"><Icon name="check" size={14} /> Yes</span>
                    ) : (
                      <span className="text-[var(--danger)]"><Icon name="x" size={14} /> No</span>
                    )}
                  </dd>
                </div>
              ))}
            {result.installed_models?.length > 0 && (
              <>
                <dt>Installed models</dt>
                <dd>{result.installed_models.join(', ')}</dd>
              </>
            )}
          </dl>
        </div>
      )}
    </section>
  );
}
