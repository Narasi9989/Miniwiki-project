import { useEffect, useState } from 'react';
import { aiService } from '../services/aiService';

// AI availability is a server setting, so it is fetched once and shared by every component.
let cached = null;
let pending = null;

function loadStatus() {
  if (!pending) {
    pending = aiService
      .status()
      .then((data) => {
        cached = Boolean(data?.enabled);
        return cached;
      })
      .catch(() => {
        pending = null; // treat failures as "disabled" and retry on the next mount
        return false;
      });
  }
  return pending;
}

/**
 * True when the backend reports AI features as enabled, false when not, and null while still loading
 * (treat null as "hidden"). Only call it from signed-in pages: the status endpoint needs a token.
 */
export function useAIStatus() {
  const [enabled, setEnabled] = useState(cached);

  useEffect(() => {
    if (cached !== null) return undefined;
    let active = true;
    loadStatus().then((value) => active && setEnabled(value));
    return () => {
      active = false;
    };
  }, []);

  return enabled;
}
