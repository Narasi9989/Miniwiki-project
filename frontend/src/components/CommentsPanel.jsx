import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { getErrorMessage } from '../api/axiosClient';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { commentService, directoryService } from '../services/workspaceServices';
import { formatDateTime, timeAgo } from '../utils/format';
import { permissions } from '../utils/permissions';
import Avatar from './Avatar';
import Icon from './Icon';
import { Spinner } from './Loader';
import RoleBadge from './RoleBadge';

const MENTION = /(^|[^\w.])@([a-z0-9][a-z0-9._-]*[a-z0-9]|[a-z0-9])/gi;

/** Highlight @handles that belong to real users. */
function CommentText({ body, handles }) {
  const parts = [];
  let last = 0;
  body.replace(MENTION, (match, lead, handle, offset) => {
    const start = offset + lead.length;
    if (!handles.has(handle.toLowerCase())) return match;
    parts.push(body.slice(last, start));
    parts.push(
      <span className="mention" key={start}>
        @{handle}
      </span>,
    );
    last = start + handle.length + 1;
    return match;
  });
  parts.push(body.slice(last));
  return <div className="comment-text">{parts.map((p, i) => <Fragment key={i}>{p}</Fragment>)}</div>;
}

/** Textarea with an @mention picker (type @ then a name; arrows + Enter to pick). */
function MentionInput({ value, onChange, onSubmit, placeholder, autoFocus, people }) {
  const ref = useRef(null);
  const [query, setQuery] = useState(null);
  const [active, setActive] = useState(0);

  const matches = useMemo(() => {
    if (query === null) return [];
    const q = query.toLowerCase();
    return people.filter((p) => p.handle.includes(q) || p.name.toLowerCase().includes(q)).slice(0, 6);
  }, [people, query]);

  const detect = (text, caret) => {
    const match = /(^|\s)@([\w.-]*)$/.exec(text.slice(0, caret));
    setQuery(match ? match[2] : null);
    setActive(0);
  };

  const pick = (person) => {
    const el = ref.current;
    const caret = el.selectionStart;
    const before = value.slice(0, caret).replace(/@([\w.-]*)$/, `@${person.handle} `);
    const next = before + value.slice(caret);
    onChange(next);
    setQuery(null);
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(before.length, before.length);
    });
  };

  const onKeyDown = (e) => {
    if (matches.length) {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setActive((a) => (a + 1) % matches.length);
        return;
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault();
        setActive((a) => (a - 1 + matches.length) % matches.length);
        return;
      }
      if (e.key === 'Enter' || e.key === 'Tab') {
        e.preventDefault();
        pick(matches[active]);
        return;
      }
      if (e.key === 'Escape') {
        setQuery(null);
        return;
      }
    }
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) onSubmit();
  };

  return (
    <div className="mention-box">
      {matches.length > 0 && (
        <div className="mention-menu" role="listbox">
          {matches.map((p, i) => (
            <button
              type="button"
              key={p.id}
              className={`mention-option ${i === active ? 'active' : ''}`}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(p);
              }}
            >
              <Avatar name={p.name} size={22} />
              <span>
                {p.name} <small>@{p.handle}</small>
              </span>
            </button>
          ))}
        </div>
      )}
      <textarea
        ref={ref}
        className="input textarea-sm"
        rows={3}
        value={value}
        placeholder={placeholder}
        autoFocus={autoFocus}
        maxLength={5000}
        onChange={(e) => {
          onChange(e.target.value);
          detect(e.target.value, e.target.selectionStart);
        }}
        onKeyDown={onKeyDown}
        onBlur={() => setTimeout(() => setQuery(null), 120)}
      />
    </div>
  );
}

function Composer({ people, onPost, placeholder, autoFocus, onCancel }) {
  const [body, setBody] = useState('');
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    if (!body.trim() || busy) return;
    setBusy(true);
    try {
      await onPost(body.trim());
      setBody('');
      onCancel?.();
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="stack" style={{ gap: 8 }}>
      <MentionInput value={body} onChange={setBody} onSubmit={submit} placeholder={placeholder} autoFocus={autoFocus} people={people} />
      <div className="flex items-center justify-between gap-2">
        <span className="field-hint">
          <Icon name="at" size={12} /> Type @ to mention a teammate · Ctrl+Enter to post
        </span>
        <div className="flex gap-2">
          {onCancel && (
            <button className="btn btn-ghost btn-sm" onClick={onCancel}>
              Cancel
            </button>
          )}
          <button className="btn btn-primary btn-sm" onClick={submit} disabled={!body.trim() || busy}>
            {busy ? <Spinner size={13} /> : <Icon name="send" size={13} />} Post
          </button>
        </div>
      </div>
    </div>
  );
}

export default function CommentsPanel({ articleId, onCountChange }) {
  const { user } = useAuth();
  const toast = useToast();
  const { data: threads, loading, error, reload } = useAsync(() => commentService.list(articleId), [articleId]);
  const [people, setPeople] = useState([]);
  const [replyTo, setReplyTo] = useState(null);
  const [editing, setEditing] = useState(null);
  const [showResolved, setShowResolved] = useState(true);

  useEffect(() => {
    directoryService.users().then(setPeople).catch(() => {});
  }, []);

  useEffect(() => {
    if (!threads) return;
    onCountChange?.(threads.reduce((n, t) => n + 1 + t.replies.length, 0));
    const hash = window.location.hash;
    if (hash.startsWith('#comment-')) document.getElementById(hash.slice(1))?.scrollIntoView({ block: 'center' });
  }, [threads, onCountChange]);

  const handles = useMemo(() => new Set(people.map((p) => p.handle)), [people]);
  const canModerate = permissions.seeAllStatuses(user.role);

  const run = async (fn, success) => {
    try {
      await fn();
      if (success) toast.success(success);
      reload();
    } catch (err) {
      toast.error(getErrorMessage(err));
      throw err;
    }
  };

  const renderComment = (c, isReply = false) => (
    <div className={`comment ${c.is_resolved ? 'resolved' : ''}`} id={`comment-${c.id}`} key={c.id}>
      <Avatar name={c.author.name} size={isReply ? 26 : 32} />
      <div className="comment-body">
        <div className="comment-meta">
          <strong>{c.author.name}</strong>
          <RoleBadge role={c.author.role} />
          <span title={formatDateTime(c.created_at)}>{timeAgo(c.created_at)}</span>
          {c.updated_at !== c.created_at && <span>(edited)</span>}
          {c.is_resolved && (
            <span className="badge badge-success">
              <Icon name="check" size={11} /> Resolved
            </span>
          )}
        </div>
        {editing === c.id ? (
          <EditBox
            initial={c.body}
            people={people}
            onCancel={() => setEditing(null)}
            onSave={(body) => run(() => commentService.update(c.id, { body }), 'Comment updated').then(() => setEditing(null))}
          />
        ) : (
          <CommentText body={c.body} handles={handles} />
        )}
        <div className="comment-actions">
          {!isReply && (
            <button className="link-btn text-xs" onClick={() => setReplyTo(replyTo === c.id ? null : c.id)}>
              <Icon name="message" size={12} /> Reply
            </button>
          )}
          {!isReply && (c.author.id === user.id || canModerate) && (
            <button
              className="link-btn text-xs"
              onClick={() => run(() => commentService.update(c.id, { is_resolved: !c.is_resolved }))}
            >
              <Icon name="check" size={12} /> {c.is_resolved ? 'Reopen' : 'Resolve'}
            </button>
          )}
          {c.author.id === user.id && (
            <button className="link-btn text-xs" onClick={() => setEditing(c.id)}>
              <Icon name="edit" size={12} /> Edit
            </button>
          )}
          {(c.author.id === user.id || permissions.manageUsers(user.role)) && (
            <button className="link-btn text-xs" onClick={() => run(() => commentService.remove(c.id), 'Comment deleted')}>
              <Icon name="trash" size={12} /> Delete
            </button>
          )}
        </div>
        {!isReply && (c.replies.length > 0 || replyTo === c.id) && (
          <div className="comment-replies">
            {c.replies.map((r) => renderComment(r, true))}
            {replyTo === c.id && (
              <div className="pt-2">
                <Composer
                  people={people}
                  autoFocus
                  placeholder={`Reply to ${c.author.name}…`}
                  onCancel={() => setReplyTo(null)}
                  onPost={(body) => run(() => commentService.create(articleId, body, c.id))}
                />
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );

  const resolvedCount = threads?.filter((t) => t.is_resolved).length || 0;
  const visible = threads?.filter((t) => showResolved || !t.is_resolved) || [];

  return (
    <div>
      <Composer
        people={people}
        placeholder="Ask a question, suggest an improvement or @mention a teammate…"
        onPost={(body) => run(() => commentService.create(articleId, body), 'Comment posted')}
      />
      {error && <div className="alert alert-danger mt-3">{getErrorMessage(error)}</div>}
      {loading && !threads && (
        <div className="flex justify-center p-6">
          <Spinner />
        </div>
      )}
      {resolvedCount > 0 && (
        <div className="mt-3 flex justify-end">
          <button className="link-btn text-xs" onClick={() => setShowResolved((s) => !s)}>
            {showResolved ? `Hide ${resolvedCount} resolved` : `Show ${resolvedCount} resolved`}
          </button>
        </div>
      )}
      <div className="mt-2">
        {threads?.length === 0 && <p className="muted-text text-sm">No comments yet. Start the discussion.</p>}
        {visible.map((c) => renderComment(c))}
      </div>
    </div>
  );
}

function EditBox({ initial, people, onSave, onCancel }) {
  const [body, setBody] = useState(initial);
  return (
    <div className="stack mt-2" style={{ gap: 8 }}>
      <MentionInput value={body} onChange={setBody} onSubmit={() => onSave(body)} people={people} autoFocus />
      <div className="flex justify-end gap-2">
        <button className="btn btn-ghost btn-sm" onClick={onCancel}>
          Cancel
        </button>
        <button className="btn btn-primary btn-sm" onClick={() => onSave(body)} disabled={!body.trim()}>
          Save
        </button>
      </div>
    </div>
  );
}
