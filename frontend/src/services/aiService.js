import apiClient from '../api/axiosClient';
import { ENDPOINTS } from '../api/endpoints';

// AI calls (especially local Ollama models) can take much longer than the default 20s client timeout.
const AI_TIMEOUT_MS = 150000;

export const aiService = {
  async status() {
    const { data } = await apiClient.get(ENDPOINTS.ai.status);
    return data;
  },
  /** Admin: is Ollama reachable and are the configured models installed? */
  async diagnostics() {
    const { data } = await apiClient.get(ENDPOINTS.ai.diagnostics, { timeout: 15000 });
    return data;
  },
  async suggestMetadata(title, content) {
    const { data } = await apiClient.post(ENDPOINTS.ai.suggestMetadata, { title, content }, { timeout: AI_TIMEOUT_MS });
    return data;
  },
  async ask(question) {
    const { data } = await apiClient.post(ENDPOINTS.ai.ask, { question }, { timeout: AI_TIMEOUT_MS });
    return data;
  },
  async write(action, text, title) {
    const { data } = await apiClient.post(ENDPOINTS.ai.write, { action, text, title }, { timeout: AI_TIMEOUT_MS });
    return data;
  },
};
