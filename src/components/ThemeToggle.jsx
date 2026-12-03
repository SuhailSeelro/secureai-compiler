import { Sun, Moon, Monitor } from 'lucide-react';
import { useTheme } from '../hooks/theme.js';

const OPTIONS = [['system', 'System', Monitor], ['light', 'Light', Sun], ['dark', 'Dark', Moon]];

/** Three-way segmented control: System / Light / Dark. */
export default function ThemeToggle({ labels = false }) {
  const { mode, setMode } = useTheme();
  return (
    <div className="seg" role="group" aria-label="Colour theme">
      {OPTIONS.map(([id, label, Icon]) => (
        <button key={id} type="button" className={mode === id ? 'on' : ''} aria-pressed={mode === id} title={`${label} theme`} aria-label={`${label} theme`} onClick={() => setMode(id)}>
          <Icon size={15} />{labels && <span>{label}</span>}
        </button>
      ))}
    </div>
  );
}
