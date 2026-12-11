import apiClient, { cleanParams } from '../api/axiosClient';
import { ENDPOINTS } from '../api/endpoints';

export const articleService = {
  async list(params) {
    const { data } = await apiClient.get(ENDPOINTS.articles.root, { params: cleanParams(params) });
    return data;
  },
  async search(params) {
    const { data } = await apiClient.get(ENDPOINTS.articles.search, { params: cleanParams(params) });
    return data;
  },
  async get(id, params) {
    const { data } = await apiClient.get(ENDPOINTS.articles.byId(id), { params });
    return data;
  },
  async create(payload) {
    const { data } = await apiClient.post(ENDPOINTS.articles.root, payload);
    return data;
  },
  async update(id, payload) {
    const { data } = await apiClient.put(ENDPOINTS.articles.byId(id), payload);
    return data;
  },
  async remove(id) {
    await apiClient.delete(ENDPOINTS.articles.byId(id));
  },
  async versions(id) {
    const { data } = await apiClient.get(ENDPOINTS.articles.versions(id));
    return data;
  },
  async version(id, versionId) {
    const { data } = await apiClient.get(ENDPOINTS.articles.version(id, versionId));
    return data;
  },
  async restore(id, versionId) {
    const { data } = await apiClient.post(ENDPOINTS.articles.restore(id, versionId));
    return data;
  },
  /** Deleted articles (Admin). */
  async trash() {
    const { data } = await apiClient.get(ENDPOINTS.articles.trash);
    return data;
  },
  /** Bring a deleted article back (Admin). */
  async restoreDeleted(id) {
    const { data } = await apiClient.post(ENDPOINTS.articles.restoreDeleted(id));
    return data;
  },
  async compare(id, from, to) {
    const { data } = await apiClient.get(ENDPOINTS.articles.compare(id), { params: cleanParams({ from, to }) });
    return data;
  },
};
