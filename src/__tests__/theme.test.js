import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import { setThemeMode, resolveTheme, editorThemeFor } from '../hooks/theme.js';

const css = fs.readFileSync(path.resolve(process.cwd(), 'src/styles/app.css'), 'utf8');
const block = (re) => css.match(re)[1];
const root = block(/:root \{([\s\S]*?)\n\}/);
const light = block(/\[data-theme="light"\] \{([\s\S]*?)\n\}/);
const names = (b) => [...b.matchAll(/(--[a-z0-9-]+):/g)].map((m) => m[1]);
const NON_COLOR = ['--r1', '--r2', '--r3', '--font', '--mono', '--grad'];

describe('theme stylesheet', () => {
  it('every colour variable defined for dark is also overridden for light', () => {
    const missing = names(root).filter((n) => !NON_COLOR.includes(n) && !names(light).includes(n));
    expect(missing).toEqual([]);
  });
  it('every variable used anywhere is defined', () => {
    const used = new Set([...css.matchAll(/var\((--[a-z0-9-]+)\)/g)].map((m) => m[1]));
    const defined = new Set(names(root));
    expect([...used].filter((u) => !defined.has(u))).toEqual([]);
  });
  it('no raw colour literals remain outside the palette blocks except the gradient label colour', () => {
    const rest = css.replace(/:root \{[\s\S]*?\n\}/, '').replace(/\[data-theme="light"\] \{[\s\S]*?\n\}/, '');
    expect([...new Set(rest.match(/#[0-9A-Fa-f]{3,8}\b/g) || [])]).toEqual(['#08101F']);
  });
});

describe('theme store', () => {
  it('applies and persists the mode, and resolves "system"', () => {
    setThemeMode('light');
    expect(document.documentElement.dataset.theme).toBe('light');
    setThemeMode('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(JSON.parse(localStorage.getItem('secureai.theme'))).toBe('dark');
    setThemeMode('system');
    expect(['light', 'dark']).toContain(resolveTheme());
    setThemeMode('bogus');                                   // invalid values are ignored
    expect(JSON.parse(localStorage.getItem('secureai.theme'))).toBe('system');
    setThemeMode('dark');
  });
  it('maps the editor setting to a Monaco theme', () => {
    expect(editorThemeFor('auto', 'light')).toBe('secureai-light');
    expect(editorThemeFor('auto', 'dark')).toBe('secureai-dark');
    expect(editorThemeFor('vs-dark', 'light')).toBe('vs-dark');
    expect(editorThemeFor(undefined, 'dark')).toBe('secureai-dark');
  });
});
