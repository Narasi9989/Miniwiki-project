import { useEffect, useState } from 'react';
import { getErrorMessage } from '../api/axiosClient';
import { aiService } from '../services/aiService';
import Icon from './Icon';
import { Spinner } from './Loader';
import Modal from './Modal';

const MAX_TAGS = 15;

/**
 * Fetches AI tag/category suggestions for a draft and lets the author choose which to apply.
 * Nothing changes in the form until "Apply selected" is clicked.
 */
export default function AISuggestModal({ open, title, content, currentTags, currentCategoryId, onApply, onClose }) {
  const [state, setState] = useState({ loading: true, error: null, data: null });
  const [selectedTags, setSelectedTags] = useState([]);
  const [useCategory, setUseCategory] = useState(false);

  useEffect(() => {
    if (!open) return undefined;
    let active = true;
    setState({ loading: true, error: null, data: null });
    aiService
      .suggestMetadata(title, content)
      .then((data) => {
        if (!active) return;
        setState({ loading: false, error: null, data });
        setSelectedTags(data.tags.map((t) => t.name).filter((name) => !currentTags.includes(name)));
        setUseCategory(Boolean(data.category) && String(data.category.id) !== String(currentCategoryId || ''));
      })
      .catch((error) => active && setState({ loading: false, error, data: null }));
    return () => {
      active = false;
    };
    // Suggestions are requested once per opening, for the draft as it was at that moment.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const toggleTag = (name) =>
    setSelectedTags((tags) => (tags.includes(name) ? tags.filter((t) => t !== name) : [...tags, name]));

  const { loading, error, data } = state;
  const categoryChanges = data?.category && String(data.category.id) !== String(currentCategoryId || '');
  const nothingToApply = !selectedTags.length && !(useCategory && categoryChanges);

  const apply = () => {
    const merged = [...currentTags, ...selectedTags.filter((t) => !currentTags.includes(t))].slice(0, MAX_TAGS);
    onApply({ tags: merged, categoryId: useCategory && categoryChanges ? String(data.category.id) : undefined });
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Suggested tags & category"
      subtitle="Review the AI suggestions and choose what to apply."
      width={540}
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="button" className="btn btn-primary" onClick={apply} disabled={loading || !data || nothingToApply}>
            <Icon name="check" size={16} /> Apply selected
          </button>
        </>
      }
    >
      {loading && (
        <div className="ai-loading">
          <Spinner size={18} /> Reading your draft…
        </div>
      )}
      {error && (
        <div className="alert alert-danger">
          <Icon name="alert" size={16} /> {getErrorMessage(error, 'Could not get suggestions.')}
        </div>
      )}
      {data && (
        <div className="stack ai-suggest">
          {data.reason && <p className="ai-reason">{data.reason}</p>}

          <div>
            <div className="field-label">Tags</div>
            {data.tags.length === 0 ? (
              <p className="muted-text">No tag suggestions for this draft.</p>
            ) : (
              <div className="tag-row">
                {data.tags.map((tag) => {
                  const already = currentTags.includes(tag.name);
                  const selected = selectedTags.includes(tag.name);
                  return (
                    <button
                      type="button"
                      key={tag.name}
                      className={`chip ${selected ? 'chip-active' : ''} ${already ? 'chip-muted' : ''}`}
                      onClick={() => !already && toggleTag(tag.name)}
                      disabled={already}
                      aria-pressed={selected}
                      title={already ? 'Already on this article' : selected ? 'Click to skip' : 'Click to add'}
                    >
                      {selected && <Icon name="check" size={12} />}#{tag.name}
                      {!tag.existing && <span className="badge badge-soft badge-info">new</span>}
                      {already && <span className="ai-chip-note">added</span>}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div>
            <div className="field-label">Category</div>
            {data.category ? (
              categoryChanges ? (
                <label className="ai-check">
                  <input type="checkbox" checked={useCategory} onChange={(e) => setUseCategory(e.target.checked)} />
                  Set category to <strong>{data.category.name}</strong>
                </label>
              ) : (
                <p className="muted-text">
                  <Icon name="check" size={13} /> Already in <strong>{data.category.name}</strong>.
                </p>
              )
            ) : (
              <p className="muted-text">No existing category is a clear fit.</p>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}
