import { useMemo, useState } from 'react';
import Icon from './Icon';

const normalize = (value) => value.trim().toLowerCase().replace(/\s+/g, ' ');

export default function TagInput({ value = [], onChange, suggestions = [], max = 15, error }) {
  const [input, setInput] = useState('');
  const [focused, setFocused] = useState(false);

  const addTag = (raw) => {
    const tag = normalize(raw);
    if (!tag || value.includes(tag) || value.length >= max) return;
    onChange([...value, tag]);
    setInput('');
  };

  const removeTag = (tag) => onChange(value.filter((t) => t !== tag));

  const onKeyDown = (e) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      addTag(input);
    } else if (e.key === 'Backspace' && !input && value.length) {
      removeTag(value[value.length - 1]);
    }
  };

  const filtered = useMemo(() => {
    const term = normalize(input);
    return suggestions
      .filter((s) => !value.includes(s) && (!term || s.includes(term)))
      .slice(0, 8);
  }, [input, suggestions, value]);

  return (
    <div className="tag-input-wrap">
      <div className={`tag-input ${error ? 'has-error' : ''} ${focused ? 'focused' : ''}`}>
        {value.map((tag) => (
          <span className="chip" key={tag}>
            #{tag}
            <button type="button" onClick={() => removeTag(tag)} aria-label={`Remove ${tag}`}>
              <Icon name="x" size={12} />
            </button>
          </span>
        ))}
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onKeyDown}
          onFocus={() => setFocused(true)}
          onBlur={() => {
            setTimeout(() => setFocused(false), 150);
            if (input.trim()) addTag(input);
          }}
          placeholder={value.length ? '' : 'Type a tag and press Enter'}
          disabled={value.length >= max}
        />
      </div>
      {focused && filtered.length > 0 && (
        <div className="tag-suggestions">
          {filtered.map((s) => (
            <button type="button" key={s} onMouseDown={(e) => e.preventDefault()} onClick={() => addTag(s)}>
              #{s}
            </button>
          ))}
        </div>
      )}
      <div className="field-hint">
        {value.length}/{max} tags · Press Enter or comma to add
      </div>
    </div>
  );
}
