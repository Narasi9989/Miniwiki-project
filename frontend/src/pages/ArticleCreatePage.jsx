import { useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { getErrorMessage, getFieldErrors } from '../api/axiosClient';
import ArticleForm from '../components/ArticleForm';
import Icon from '../components/Icon';
import { Spinner } from '../components/Loader';
import PageHeader from '../components/PageHeader';
import { useAIStatus } from '../hooks/useAIStatus';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../hooks/useToast';
import { articleService } from '../services/articleService';
import { categoryService } from '../services/categoryService';
import { collectionService } from '../services/collectionService';
import { templateService } from '../services/workspaceServices';
import { emitCollectionsChanged } from '../utils/events';

export default function ArticleCreatePage() {
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();
  const aiEnabled = useAIStatus();
  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const { data: templates } = useAsync(() => templateService.list(), []);
  const { data: categories } = useAsync(() => categoryService.list(), []);
  // Opened from a collection ("New article here"): the new article is added to it after saving.
  const [searchParams] = useSearchParams();
  const collectionId = Number(searchParams.get('collection')) || null;
  const { data: targetCollection } = useAsync(
    () => (collectionId ? collectionService.get(collectionId).catch(() => null) : Promise.resolve(null)),
    [collectionId],
  );

  const imported = location.state?.importedContent
    ? { title: location.state.importedTitle || '', content: location.state.importedContent }
    : location.state?.draft;
  // `initial` + `formKey` remount the form whenever a template is applied.
  const [initial, setInitial] = useState(imported);
  const [formKey, setFormKey] = useState(0);
  const [activeTemplate, setActiveTemplate] = useState(null);
  const [loadingTemplate, setLoadingTemplate] = useState(null);
  const [showTemplates, setShowTemplates] = useState(!imported);

  const applyTemplate = async (summary) => {
    if (initial?.content?.trim() && !window.confirm('Replace the current content with this template?')) return;
    setLoadingTemplate(summary.key);
    try {
      const t = await templateService.get(summary.key);
      const category = categories?.find((c) => c.name.toLowerCase() === t.category_hint.toLowerCase());
      setInitial({ title: '', content: t.content, tags: t.tags, category_id: category ? String(category.id) : '' });
      setActiveTemplate(t);
      setFormKey((k) => k + 1);
      setShowTemplates(false);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setLoadingTemplate(null);
    }
  };

  const handleSubmit = async (payload) => {
    setSubmitting(true);
    try {
      const article = await articleService.create(payload);
      if (targetCollection) {
        try {
          await collectionService.addArticle(targetCollection.id, article.id);
          emitCollectionsChanged(targetCollection.id);
          toast.success(`“${article.title}” created in ${targetCollection.name}`);
        } catch (err) {
          // The article is saved either way; only the grouping failed.
          toast.error(`Article saved, but it couldn’t be added to ${targetCollection.name}: ${getErrorMessage(err)}`);
        }
      } else {
        toast.success(`“${article.title}” created`);
      }
      navigate(`/articles/${article.id}`);
    } catch (err) {
      setFieldErrors(getFieldErrors(err));
      toast.error(getErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="page">
      <div className="breadcrumb">
        {targetCollection ? (
          <Link to={`/collections/${targetCollection.id}`}>
            <Icon name="arrowLeft" size={14} /> {targetCollection.name}
          </Link>
        ) : (
          <Link to="/articles">
            <Icon name="arrowLeft" size={14} /> Articles
          </Link>
        )}
      </div>
      <PageHeader
        title="Create article"
        subtitle="Share knowledge with your organisation. Start from a template or let the AI Assistant draft it."
        actions={
          <div className="flex gap-2">
            <button className="btn btn-secondary" onClick={() => setShowTemplates((s) => !s)} aria-expanded={showTemplates}>
              <Icon name="layers" size={15} /> {showTemplates ? 'Hide templates' : 'Templates'}
            </button>
            {aiEnabled && (
              <Link className="btn btn-secondary" to="/ask?tab=draft">
                <Icon name="wand" size={15} /> Draft with AI
              </Link>
            )}
          </div>
        }
      />

      {targetCollection && (
        <div className="alert alert-muted">
          <Icon name="layers" size={16} /> This article will be added to the <strong>{targetCollection.name}</strong>{' '}
          collection when you save it.
        </div>
      )}
      {location.state?.importedContent && (
        <div className="alert alert-muted">
          <Icon name="info" size={16} /> Imported from <strong>{location.state.importedTitle}</strong>. Review the
          content below before saving.
        </div>
      )}
      {location.state?.draft && (
        <div className="alert alert-muted">
          <Icon name="sparkles" size={16} /> Drafted by the {location.state.draftSource || 'AI Assistant'}. Check every
          fact before publishing.
        </div>
      )}

      {showTemplates && templates && (
        <section className="card panel mb-4">
          <div className="panel-header">
            <div>
              <h3>Start from a template</h3>
              <p>Templates give every article the same structure, so readers know where to look.</p>
            </div>
          </div>
          <div className="grid-3">
            {templates.map((t) => (
              <button
                key={t.key}
                type="button"
                className={`card template-card ${activeTemplate?.key === t.key ? 'active' : ''}`}
                onClick={() => applyTemplate(t)}
                disabled={Boolean(loadingTemplate)}
              >
                <strong className="flex items-center gap-2">
                  {loadingTemplate === t.key ? <Spinner size={13} /> : <Icon name={t.icon} size={14} />} {t.name}
                </strong>
                <p>{t.description}</p>
                {t.tags.length > 0 && (
                  <span className="flex flex-wrap gap-1">
                    {t.tags.map((tag) => (
                      <span key={tag} className="chip chip-sm">
                        #{tag}
                      </span>
                    ))}
                  </span>
                )}
              </button>
            ))}
          </div>
        </section>
      )}

      {activeTemplate && (
        <div className="alert alert-muted">
          <Icon name="layers" size={16} /> Using the <strong>{activeTemplate.name}</strong> template. Title idea:{' '}
          <em>{activeTemplate.title_placeholder}</em>
        </div>
      )}

      <ArticleForm
        key={formKey}
        mode="create"
        initial={initial}
        submitting={submitting}
        fieldErrors={fieldErrors}
        onSubmit={handleSubmit}
        onCancel={() => navigate(targetCollection ? `/collections/${targetCollection.id}` : '/articles')}
      />
    </div>
  );
}
