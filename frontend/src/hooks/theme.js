// App-wide light/dark theme. Modes: 'system' (follow the OS), 'light', 'dark'. Stored in localStorage; applied as
// <html data-theme="light|dark"> before React renders (see the inline script in index.html) so there is no flash.
import { useSyncExternalStore } from 'react';

export const THEME_KEY = 'secureai.theme';
export const EDITOR_KEY = 'secureai.editor2';   // editor preferences; 'theme: auto' follows the app theme
const MODES = ['system', 'light', 'dark'];
const listeners = new Set();
const mq = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(prefers-color-scheme: light)') : null;

function read() {
  try { const v = JSON.parse(localStorage.getItem(THEME_KEY)); return MODES.includes(v) ? v : 'system'; } catch { return 'system'; }
}
let mode = read();

export const resolveTheme = (m = mode) => (m === 'system' ? (mq && mq.matches ? 'light' : 'dark') : m);

function apply() {
  const r = resolveTheme();
  document.documentElement.dataset.theme = r;
  document.documentElement.style.colorScheme = r;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', r === 'light' ? '#F3F5FB' : '#0B1020');
}
const notify = () => listeners.forEach((f) => f());

export function setThemeMode(m) {
  if (!MODES.includes(m)) return;
  mode = m;
  try { localStorage.setItem(THEME_KEY, JSON.stringify(m)); } catch { /* storage disabled: the choice lasts for this session */ }
  apply();
  notify();
}
mq?.addEventListener?.('change', () => { if (mode === 'system') { apply(); notify(); } });
apply();

const subscribe = (f) => { listeners.add(f); return () => listeners.delete(f); };

/** { mode: 'system'|'light'|'dark', resolved: 'light'|'dark', setMode } */
export function useTheme() {
  const snap = useSyncExternalStore(subscribe, () => `${mode}|${resolveTheme()}`);
  const [m, r] = snap.split('|');
  return { mode: m, resolved: r, setMode: setThemeMode };
}

/** Monaco theme for the editor setting ('auto' follows the app theme). */
export const editorThemeFor = (setting, resolved) => (!setting || setting === 'auto' ? (resolved === 'light' ? 'secureai-light' : 'secureai-dark') : setting);
