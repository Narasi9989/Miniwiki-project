export function Spinner({ size = 18 }) {
  return <span className="spinner" style={{ width: size, height: size }} aria-label="Loading" />;
}

export function FullPageLoader({ label = 'Loading your workspace…' }) {
  return (
    <div className="full-loader">
      <div className="full-loader-logo">
        <Spinner size={34} />
      </div>
      <p>{label}</p>
    </div>
  );
}

export function Skeleton({ width = '100%', height = 14, radius = 8, style = {} }) {
  return <span className="skeleton" style={{ width, height, borderRadius: radius, ...style }} />;
}

export function CardSkeleton({ count = 6 }) {
  return Array.from({ length: count }).map((_, i) => (
    <div className="card article-card" key={i}>
      <Skeleton width="40%" height={12} />
      <Skeleton width="85%" height={18} style={{ marginTop: 14 }} />
      <Skeleton height={12} style={{ marginTop: 14 }} />
      <Skeleton width="70%" height={12} style={{ marginTop: 8 }} />
      <Skeleton width="50%" height={12} style={{ marginTop: 22 }} />
    </div>
  ));
}
