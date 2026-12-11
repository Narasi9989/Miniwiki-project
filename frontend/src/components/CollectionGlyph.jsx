/** Filled book glyph used for collections (Outline style), tinted with the collection colour. */
export default function CollectionGlyph({ color = 'currentColor', size = 17, className = '' }) {
  return (
    <svg className={`collection-glyph ${className}`} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <path fill={color} d="M6.5 2H19a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H6.5A2.5 2.5 0 0 0 4 20.5v-16A2.5 2.5 0 0 1 6.5 2Z" />
      <path fill={color} opacity=".55" d="M6.5 19H20v2a1 1 0 0 1-1 1H6.5a1.5 1.5 0 0 1 0-3Z" />
    </svg>
  );
}
