// API clients for the enterprise modules: workflow, collaboration, search, health, analytics, admin.
import apiClient, { cleanParams } from '../api/axiosClient';
import { ENDPOINTS } from '../api/endpoints';

const AI_TIMEOUT_MS = 150000;
const get = async (url, params) => (await apiClient.get(url, { params: params && cleanParams(params) })).data;
const post = async (url, body, config) => (await apiClient.post(url, body, config)).data;

export const reviewService = {
  queue: (scope = 'assigned', status) => get(ENDPOINTS.reviews.root, { scope, status }),
  history: (articleId) => get(ENDPOINTS.reviews.forArticle(articleId)),
  request: (articleId, reviewerIds, message) =>
    post(ENDPOINTS.reviews.forArticle(articleId), { reviewer_ids: reviewerIds, message: message || null }),
  approve: (id, note) => post(ENDPOINTS.reviews.approve(id), { note: note || null }),
  requestChanges: (id, note) => post(ENDPOINTS.reviews.requestChanges(id), { note }),
  cancel: (id) => post(ENDPOINTS.reviews.cancel(id)),
};

export const commentService = {
  list: (articleId) => get(ENDPOINTS.comments.forArticle(articleId)),
  create: (articleId, body, parentId) =>
    post(ENDPOINTS.comments.forArticle(articleId), { body, parent_id: parentId || null }),
  update: async (id, payload) => (await apiClient.patch(ENDPOINTS.comments.byId(id), payload)).data,
  remove: (id) => apiClient.delete(ENDPOINTS.comments.byId(id)),
};

let directoryCache = null;
export const directoryService = {
  users: () => {
    directoryCache ||= get(ENDPOINTS.directory.users).catch((err) => {
      directoryCache = null;
      throw err;
    });
    return directoryCache;
  },
};

export const notificationService = {
  list: (params) => get(ENDPOINTS.notifications.root, params),
  unreadCount: () => get(ENDPOINTS.notifications.unreadCount),
  markRead: (id) => post(ENDPOINTS.notifications.read(id)),
  markUnread: (id) => post(ENDPOINTS.notifications.unread(id)),
  markAllRead: () => post(ENDPOINTS.notifications.readAll),
  remove: (id) => apiClient.delete(ENDPOINTS.notifications.byId(id)),
};

export const activityService = {
  list: (params) => get(ENDPOINTS.activity.root, params),
  forArticle: (articleId, params) => get(ENDPOINTS.activity.forArticle(articleId), params),
};

export const bookmarkService = {
  overview: () => get(ENDPOINTS.bookmarks.root),
  ids: () => get(ENDPOINTS.bookmarks.ids),
  recent: (limit = 8) => get(ENDPOINTS.bookmarks.recent, { limit }),
  save: (articleId) => apiClient.put(ENDPOINTS.bookmarks.article(articleId)),
  unsave: (articleId) => apiClient.delete(ENDPOINTS.bookmarks.article(articleId)),
  favorite: (collectionId) => apiClient.put(ENDPOINTS.bookmarks.collection(collectionId)),
  unfavorite: (collectionId) => apiClient.delete(ENDPOINTS.bookmarks.collection(collectionId)),
  reportOutdated: (articleId, reason) => post(ENDPOINTS.bookmarks.reportOutdated(articleId), { reason }),
};

export const searchService = {
  // `tags` is an array; axios repeats it as tags=a&tags=b with paramsSerializer below.
  search: async (params) =>
    (
      await apiClient.get(ENDPOINTS.search.root, {
        params: cleanParams(params),
        paramsSerializer: { indexes: null },
      })
    ).data,
  suggestions: (q) => get(ENDPOINTS.search.suggestions, { q }),
  related: (articleId, limit = 5) => get(ENDPOINTS.search.related(articleId), { limit }),
};

export const healthService = {
  report: (live = false) => get(ENDPOINTS.health.report, { live: live || undefined }),
  scan: () => post(ENDPOINTS.health.scan),
  history: () => get(ENDPOINTS.health.history),
};

export const analyticsService = {
  overview: (days = 30) => get(ENDPOINTS.analytics.overview, { days }),
  gaps: () => get(ENDPOINTS.analytics.gaps),
};

export const templateService = {
  list: () => get(ENDPOINTS.templates.root),
  get: (key) => get(ENDPOINTS.templates.byKey(key)),
};

export const adminService = {
  workspace: () => get(ENDPOINTS.admin.workspace),
  settings: () => get(ENDPOINTS.admin.settings),
  updateSettings: async (payload) => (await apiClient.put(ENDPOINTS.admin.settings, payload)).data,
  permissions: () => get(ENDPOINTS.admin.permissions),
  overview: () => get(ENDPOINTS.admin.overview),
};

export const assistantService = {
  ask: (question) => post(ENDPOINTS.ai.assistantAsk, { question }, { timeout: AI_TIMEOUT_MS }),
  summarize: (articleId) => post(ENDPOINTS.ai.summarize(articleId), null, { timeout: AI_TIMEOUT_MS }),
  draft: (topic, templateKey, notes) =>
    post(
      ENDPOINTS.ai.draft,
      { topic, template_key: templateKey || null, notes: notes || null },
      { timeout: AI_TIMEOUT_MS },
    ),
  gapSuggestions: () => post(ENDPOINTS.ai.knowledgeGaps, null, { timeout: AI_TIMEOUT_MS }),
};
