import { colorFor, initials } from '../utils/format';

export default function Avatar({ name = '', size = 32 }) {
  return (
    <span
      className="avatar"
      style={{ width: size, height: size, fontSize: size * 0.38, background: colorFor(name) }}
      title={name}
    >
      {initials(name)}
    </span>
  );
}
