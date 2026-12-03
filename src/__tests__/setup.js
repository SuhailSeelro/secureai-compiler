import { vi } from 'vitest';
import React from 'react';
import { configure } from '@testing-library/react';

configure({ asyncUtilTimeout: 5000 });   // these tests wait on real HTTP calls to the backend

// Monaco needs a real browser; everything else in the app is exercised for real.
vi.mock('../editor/CodeEditor.jsx', () => ({
  default: ({ value, onChange, path, theme }) => React.createElement('textarea', { 'data-testid': 'editor', 'data-path': path, 'data-theme': theme, value, onChange: (e) => onChange(e.target.value) }),
}));
vi.mock('../editor/monacoSetup', () => ({
  THEMES: [['auto', 'Auto'], ['secureai-dark', 'SecureAI Dark'], ['vs', 'Light']], MONACO_LANG: {}, default: {},
}));

const BACKEND = process.env.TEST_BACKEND || 'http://127.0.0.1:8000';
const realFetch = globalThis.fetch;
globalThis.fetch = (input, init) => realFetch(String(input).replace(window.location.origin, BACKEND), init);

window.matchMedia = window.matchMedia || ((q) => ({ matches: globalThis.__MOBILE__ === true, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));
Object.defineProperty(navigator, 'clipboard', { value: { writeText: () => Promise.resolve() }, configurable: true });
window.HTMLElement.prototype.scrollIntoView = () => {};
