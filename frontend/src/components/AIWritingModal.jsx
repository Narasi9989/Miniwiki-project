import { useEffect, useState } from 'react';
import { getErrorMessage } from '../api/axiosClient';
import { aiService } from '../services/aiService';
import Icon from './Icon';
import { Spinner } from './Loader';
import MarkdownRenderer from './MarkdownRenderer';
import Modal from './Modal';

export const WRITING_ACTIONS = {
  summarize: { label: 'Summarize', hint: 'A short summary of the text', icon: 'list' },
  improve: { label: 'Improve clarity', hint: 'Clearer wording, same meaning', icon: 'sparkles' },
  draft: { label: 'Draft from outline', hint: 'Expand an outline into an article', icon: 'file' },
};

/**
 * Shows the AI proposal for a writing action. The author can edit it, then replace the source text,
 * insert it after the source text, or discard it.
 */
export default function AIWritingModal({ request, title, onApply, onClose }) {
  const [state, setState] = useState({ loading: true, error: null });
  const [proposal, setProposal] = useState('');
  const [view, setView] = useState('preview');

  useEffect(() => {
    if (!request) return undefined;
    let active = true;
    setState({ loading: true, error: null });
    setProposal('');
    setView('preview');
    aiService
      .write(request.action, request.text, title)
      .then((data) => {
        if (!active) return;
        setProposal(data.text);
        setState({ loading: false, error: null });
      })
      .catch((error) => active && setState({ loading: false, error }));
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [request]);

  if (!request) return null;
  const meta = WRITING_ACTIONS[request.action];
  const scope = request.isSelection ? 'selection' : 'content';
  const ready = !state.loading && !state.error && proposal.trim();

  return (
    <Modal
      open
      onClose={onClose}
      title={meta.label}
      subtitle={`AI proposal based on your ${scope}. Review and edit it before applying.`}
      width={760}
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Discard
          </button>
          <button type="button" className="btn btn-secondary" disabled={!ready} onClick={() => onApply('insert', proposal)}>
            <Icon name="plus" size={15} /> Insert after {scope}
          </button>
          <button type="button" className="btn btn-primary" disabled={!ready} onClick={() => onApply('replace', proposal)}>
            <Icon name="check" size={15} /> Replace {scope}
          </button>
        </>
      }
    >
      {state.loading && (
        <div className="ai-loading">
          <Spinner size={18} /> Writing…
        </div>
      )}
      {state.error && (
        <div className="alert alert-danger">
          <Icon name="alert" size={16} /> {getErrorMessage(state.error, 'The AI request failed.')}
        </div>
      )}
      {!state.loading && !state.error && (
        <div className="ai-proposal">
          <div className="segmented">
            {['preview', 'edit'].map((v) => (
              <button type="button" key={v} className={view === v ? 'active' : ''} onClick={() => setView(v)}>
                {v === 'preview' ? 'Preview' : 'Edit'}
              </button>
            ))}
          </div>
          {view === 'edit' ? (
            <textarea
              className="input ai-proposal-text"
              value={proposal}
              onChange={(e) => setProposal(e.target.value)}
              aria-label="Proposed text"
            />
          ) : (
            <div className="ai-proposal-preview">
              <MarkdownRenderer content={proposal} />
            </div>
          )}
          <p className="field-hint">
            <Icon name="info" size={12} /> AI can make mistakes. Check facts before publishing.
          </p>
        </div>
      )}
    </Modal>
  );
}
