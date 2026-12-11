import { useEffect, useRef, useState } from 'react';
import { useAIStatus } from '../hooks/useAIStatus';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { categoryService } from '../services/categoryService';
import { tagService } from '../services/tagService';
import { STATUS_META, readingTime } from '../utils/format';
import { permissions } from '../utils/permissions';
import AISuggestModal from './AISuggestModal';
import AIWritingModal, { WRITING_ACTIONS } from './AIWritingModal';
import Icon from './Icon';
import { Spinner } from './Loader';
import MarkdownRenderer from './MarkdownRenderer';
import TagInput from './TagInput';

const EMPTY = { title: '', content: '', category_id: '', tags: [], status: 'DRAFT', change_summary: '' };

const TOOLBAR = [
  { icon: 'heading', label: 'Heading', before: '## ', after: '', block: true },
  { icon: 'bold', label: 'Bold', before: '**', after: '**' },
  { icon: 'italic', label: 'Italic', before: '_', after: '_' },
  { icon: 'code', label: 'Inline code', before: '`', after: '`' },
  { icon: 'link', label: 'Link', before: '[', after: '](https://)' },
  { icon: 'list', label: 'Bullet list', before: '- ', after: '', block: true },
  { icon: 'listOrdered', label: 'Numbered list', before: '1. ', after: '', block: true },
  { icon: 'quote', label: 'Quote', before: '> ', after: '', block: true },
];

const NO_ERRORS = {};

export default function ArticleForm({
  initial,
  mode = 'create',
  submitting,
  fieldErrors = NO_ERRORS,
  onSubmit,
  onCancel,
}) {
  const { user } = useAuth();
  const [form, setForm] = useState(() => ({ ...EMPTY, ...initial }));
  const formRef = useRef(null);
  const initialSnapshot = useRef(JSON.stringify({ ...EMPTY, ...initial }));
  const dirty = JSON.stringify(form) !== initialSnapshot.current;
  const [errors, setErrors] = useState({});
  const [view, setView] = useState('write');
  const [categories, setCategories] = useState([]);
  const [tagSuggestions, setTagSuggestions] = useState([]);
  const textareaRef = useRef(null);
  const toast = useToast();
  const aiAvailable = useAIStatus();
  const aiEnabled = aiAvailable && permissions.useAIEditorTools(user?.role);
  const [aiMenuOpen, setAiMenuOpen] = useState(false);
  const [writingRequest, setWritingRequest] = useState(null);
  const [suggestOpen, setSuggestOpen] = useState(false);
  const aiMenuRef = useRef(null);

  // Warn before closing or reloading the tab with unsaved edits.
  useEffect(() => {
    if (!dirty || submitting) return undefined;
    const warn = (e) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty, submitting]);

  // Ctrl/Cmd+S saves, from anywhere in the editor page.
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        if (!submitting) formRef.current?.requestSubmit();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [submitting]);

  const cancel = () => {
    if (dirty && !window.confirm('Discard your unsaved changes?')) return;
    onCancel?.();
  };

  useEffect(() => {
    if (!aiMenuOpen) return undefined;
    const close = (e) => !aiMenuRef.current?.contains(e.target) && setAiMenuOpen(false);
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [aiMenuOpen]);

  useEffect(() => {
    categoryService.list().then(setCategories).catch(() => setCategories([]));
    tagService.list(undefined, 200).then((tags) => setTagSuggestions(tags.map((t) => t.name))).catch(() => {});
  }, []);

  useEffect(() => setErrors((prev) => ({ ...prev, ...fieldErrors })), [fieldErrors]);

  const statuses = [...permissions.allowedStatuses(user?.role)];
  if (initial?.status && !statuses.includes(initial.status)) statuses.push(initial.status);

  const update = (key, value) => {
    setForm((f) => ({ ...f, [key]: value }));
    if (errors[key]) setErrors((e) => ({ ...e, [key]: undefined }));
  };

  const applyFormat = ({ before, after, block }) => {
    const el = textareaRef.current;
    if (!el) return;
    const { selectionStart: start, selectionEnd: end, value } = el;
    const selected = value.slice(start, end) || (block ? '' : 'text');
    const prefix = block && start > 0 && value[start - 1] !== '\n' ? `\n${before}` : before;
    const next = value.slice(0, start) + prefix + selected + after + value.slice(end);
    update('content', next);
    requestAnimationFrame(() => {
      el.focus();
      const cursor = start + prefix.length;
      el.setSelectionRange(cursor, cursor + selected.length);
    });
  };

  // Writing help works on the selected text, or on the whole content when nothing is selected.
  const startWriting = (action) => {
    setAiMenuOpen(false);
    const el = textareaRef.current;
    const hasSelection = view !== 'preview' && el && el.selectionEnd > el.selectionStart;
    const start = hasSelection ? el.selectionStart : 0;
    const end = hasSelection ? el.selectionEnd : form.content.length;
    const text = form.content.slice(start, end);
    if (!text.trim()) {
      toast.info(action === 'draft' ? 'Write an outline in the editor first.' : 'Write or select some text first.');
      return;
    }
    setWritingRequest({ action, text, start, end, isSelection: Boolean(hasSelection) });
  };

  const applyWriting = (mode, proposal) => {
    const { start, end } = writingRequest;
    const content = form.content;
    const next =
      mode === 'replace'
        ? content.slice(0, start) + proposal + content.slice(end)
        : `${content.slice(0, end).replace(/\s*$/, '')}

${proposal}${content.slice(end)}`;
    update('content', next);
    setWritingRequest(null);
  };

  const applySuggestions = ({ tags, categoryId }) => {
    update('tags', tags);
    if (categoryId) update('category_id', categoryId);
    setSuggestOpen(false);
    toast.success('Suggestions applied');
  };

  const validate = () => {
    const next = {};
    if (form.title.trim().length < 3) next.title = 'Title must be at least 3 characters';
    if (form.title.trim().length > 200) next.title = 'Title must be at most 200 characters';
    if (!form.content.trim()) next.content = 'Content cannot be empty';
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!validate()) return;
    const payload = {
      title: form.title.trim(),
      content: form.content,
      category_id: form.category_id ? Number(form.category_id) : null,
      tags: form.tags,
      status: form.status,
    };
    if (mode === 'edit') payload.change_summary = form.change_summary?.trim() || null;
    onSubmit(payload);
  };

  const words = form.content.trim() ? form.content.trim().split(/\s+/).length : 0;

  return (
    <form className="article-form" onSubmit={handleSubmit} noValidate ref={formRef} aria-label={mode === 'edit' ? 'Edit article' : 'New article'}>
      <div className="form-main">
        <div className="card form-card">
          <input
            className={`title-input ${errors.title ? 'has-error' : ''}`}
            placeholder="Article title"
            value={form.title}
            onChange={(e) => update('title', e.target.value)}
            maxLength={200}
            autoFocus={mode === 'create'}
          />
          {errors.title && <div className="field-error">{errors.title}</div>}

          <div className="editor">
            <div className="editor-toolbar">
              <div className="editor-tools">
                {TOOLBAR.map((tool) => (
                  <button
                    type="button"
                    key={tool.label}
                    className="tool-btn"
                    title={tool.label}
                    onClick={() => applyFormat(tool)}
                    disabled={view === 'preview'}
                  >
                    <Icon name={tool.icon} size={15} />
                  </button>
                ))}
                {aiEnabled && (
                  <div className="ai-menu-wrap" ref={aiMenuRef}>
                    <button
                      type="button"
                      className="tool-btn ai-tool-btn"
                      title="Writing help (AI)"
                      aria-haspopup="menu"
                      aria-expanded={aiMenuOpen}
                      onClick={() => setAiMenuOpen((o) => !o)}
                    >
                      <Icon name="sparkles" size={15} /> <span>AI</span>
                    </button>
                    {aiMenuOpen && (
                      <div className="ai-menu" role="menu">
                        {Object.entries(WRITING_ACTIONS).map(([action, meta]) => (
                          <button type="button" role="menuitem" key={action} onClick={() => startWriting(action)}>
                            <Icon name={meta.icon} size={15} />
                            <span>
                              <strong>{meta.label}</strong>
                              <small>{meta.hint}</small>
                            </span>
                          </button>
                        ))}
                        <div className="ai-menu-note">Uses your selection, or the whole content.</div>
                      </div>
                    )}
                  </div>
                )}
              </div>
              <div className="segmented">
                {['write', 'split', 'preview'].map((v) => (
                  <button type="button" key={v} className={view === v ? 'active' : ''} onClick={() => setView(v)}>
                    {v[0].toUpperCase() + v.slice(1)}
                  </button>
                ))}
              </div>
            </div>
            <div className={`editor-panes view-${view}`}>
              {view !== 'preview' && (
                <textarea
                  ref={textareaRef}
                  className={`editor-textarea ${errors.content ? 'has-error' : ''}`}
                  value={form.content}
                  onChange={(e) => update('content', e.target.value)}
                  placeholder={'Write your article using Markdown…\n\n## Overview\nDescribe the topic.\n\n- Use lists\n- **Bold** and _italic_ text'}
                  spellCheck
                />
              )}
              {view !== 'write' && (
                <div className="editor-preview">
                  {form.content.trim() ? (
                    <MarkdownRenderer content={form.content} />
                  ) : (
                    <p className="muted-text">Nothing to preview yet.</p>
                  )}
                </div>
              )}
            </div>
            <div className="editor-footer">
              <span>Markdown supported</span>
              <span>
                {words} words · {readingTime(form.content)} min read
              </span>
            </div>
          </div>
          {errors.content && <div className="field-error">{errors.content}</div>}
        </div>
      </div>

      <aside className="form-side">
        <div className="card form-card">
          <h4 className="side-title">Publishing</h4>
          <label className="field-label">Status</label>
          <div className="status-picker">
            {statuses.map((s) => (
              <button
                type="button"
                key={s}
                className={`status-option tone-${STATUS_META[s].tone} ${form.status === s ? 'active' : ''}`}
                onClick={() => update('status', s)}
              >
                <Icon name={STATUS_META[s].icon} size={15} />
                {STATUS_META[s].label}
              </button>
            ))}
          </div>
          {errors.status && <div className="field-error">{errors.status}</div>}

          <label className="field-label" htmlFor="category">
            Category
          </label>
          <select
            id="category"
            className="select"
            value={form.category_id ?? ''}
            onChange={(e) => update('category_id', e.target.value)}
          >
            <option value="">Uncategorized</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          {errors.category_id && <div className="field-error">{errors.category_id}</div>}

          <label className="field-label">Tags</label>
          <TagInput
            value={form.tags}
            onChange={(tags) => update('tags', tags)}
            suggestions={tagSuggestions}
            error={errors.tags}
          />
          {errors.tags && <div className="field-error">{errors.tags}</div>}
          {aiEnabled && (
            <button
              type="button"
              className="btn btn-secondary btn-sm btn-block ai-suggest-btn"
              onClick={() => setSuggestOpen(true)}
              disabled={!form.content.trim()}
              title={form.content.trim() ? 'Suggest tags and a category from the content' : 'Write some content first'}
            >
              <Icon name="sparkles" size={14} /> Suggest tags & category
            </button>
          )}

          {mode === 'edit' && (
            <>
              <label className="field-label" htmlFor="summary">
                Change summary
              </label>
              <textarea
                id="summary"
                className="input textarea-sm"
                rows={3}
                maxLength={500}
                value={form.change_summary || ''}
                onChange={(e) => update('change_summary', e.target.value)}
                placeholder={
                  aiEnabled
                    ? 'Briefly describe what changed, or leave empty for an AI summary'
                    : 'Briefly describe what changed (optional)'
                }
              />
              <div className="field-hint">
                <Icon name="history" size={12} /> The previous content will be saved as a new version.
                {aiEnabled && ' If you leave the summary empty, AI writes one from your changes.'}
              </div>
            </>
          )}
        </div>

        <div className="form-save-state" role="status" aria-live="polite">
          {dirty ? (
            <>
              <span className="unsaved-dot" aria-hidden="true" /> Unsaved changes
            </>
          ) : (
            <>
              <Icon name="check" size={13} /> No changes yet
            </>
          )}
          <span className="ml-auto">
            <kbd>Ctrl</kbd>+<kbd>S</kbd> to save
          </span>
        </div>
        <div className="form-actions">
          <button type="button" className="btn btn-ghost" onClick={cancel} disabled={submitting}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? <Spinner size={15} /> : <Icon name="save" size={16} />}
            {mode === 'edit' ? 'Save changes' : 'Create article'}
          </button>
        </div>
      </aside>

      {aiEnabled && (
        <>
          <AIWritingModal
            request={writingRequest}
            title={form.title}
            onApply={applyWriting}
            onClose={() => setWritingRequest(null)}
          />
          <AISuggestModal
            open={suggestOpen}
            title={form.title}
            content={form.content}
            currentTags={form.tags}
            currentCategoryId={form.category_id}
            onApply={applySuggestions}
            onClose={() => setSuggestOpen(false)}
          />
        </>
      )}
    </form>
  );
}
