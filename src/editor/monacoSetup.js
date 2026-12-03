// Monaco is bundled locally (no CDN) so the IDE works offline. Only the languages we need are registered.
import * as monaco from 'monaco-editor/esm/vs/editor/editor.api';
import 'monaco-editor/esm/vs/editor/editor.all';
import 'monaco-editor/esm/vs/basic-languages/python/python.contribution';
import 'monaco-editor/esm/vs/basic-languages/cpp/cpp.contribution';
import 'monaco-editor/esm/vs/basic-languages/java/java.contribution';
import EditorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker';
import { loader } from '@monaco-editor/react';

self.MonacoEnvironment = { getWorker: () => new EditorWorker() };
loader.config({ monaco });

// MiniC: the educational language used by the compiler pipeline.
monaco.languages.register({ id: 'minic', extensions: ['.mc'], aliases: ['MiniC'] });
monaco.languages.setLanguageConfiguration('minic', {
  comments: { lineComment: '//', blockComment: ['/*', '*/'] },
  brackets: [['{', '}'], ['[', ']'], ['(', ')']],
  autoClosingPairs: [{ open: '{', close: '}' }, { open: '(', close: ')' }, { open: '"', close: '"', notIn: ['string'] }],
  surroundingPairs: [{ open: '{', close: '}' }, { open: '(', close: ')' }, { open: '"', close: '"' }],
  folding: { markers: { start: /^\s*\/\/\s*#?region\b/, end: /^\s*\/\/\s*#?endregion\b/ } },
});
monaco.languages.setMonarchTokensProvider('minic', {
  keywords: ['int', 'float', 'bool', 'string', 'if', 'else', 'while', 'for', 'print'],
  tokenizer: {
    root: [
      [/\b(true|false)\b/, 'constant'],
      [/[a-zA-Z_]\w*/, { cases: { '@keywords': 'keyword', '@default': 'identifier' } }],
      [/\d+\.\d+([eE][+-]?\d+)?/, 'number.float'], [/\d+/, 'number'],
      [/"([^"\\]|\\.)*$/, 'string.invalid'], [/"/, 'string', '@string'],
      [/\/\/.*$/, 'comment'], [/\/\*/, 'comment', '@comment'],
      [/[{}()[\]]/, '@brackets'], [/[=!<>+\-*/%&|]+/, 'operator'], [/[;,]/, 'delimiter'],
    ],
    string: [[/[^\\"]+/, 'string'], [/\\./, 'string.escape'], [/"/, 'string', '@pop']],
    comment: [[/[^/*]+/, 'comment'], [/\*\//, 'comment', '@pop'], [/[/*]/, 'comment']],
  },
});

monaco.editor.defineTheme('secureai-dark', {
  base: 'vs-dark', inherit: true,
  rules: [
    { token: 'keyword', foreground: '6C8CFF', fontStyle: 'bold' }, { token: 'string', foreground: '55D6C2' },
    { token: 'number', foreground: 'F2B880' }, { token: 'comment', foreground: '6B7A99', fontStyle: 'italic' },
    { token: 'type', foreground: 'C3A6FF' }, { token: 'operator', foreground: 'B7C3E0' },
  ],
  colors: {
    'editor.background': '#0B1020', 'editor.foreground': '#E8EEFB', 'editorLineNumber.foreground': '#4A5878',
    'editorLineNumber.activeForeground': '#B7C3E0', 'editor.lineHighlightBackground': '#111B2F',
    'editor.selectionBackground': '#6C8CFF44', 'editorCursor.foreground': '#55D6C2', 'editorWidget.background': '#14213A',
    'editorIndentGuide.background1': '#1B2A47', 'editorGutter.background': '#0B1020', 'scrollbarSlider.background': '#6C8CFF22',
  },
});

monaco.editor.defineTheme('secureai-light', {
  base: 'vs', inherit: true,
  rules: [
    { token: 'keyword', foreground: '3A5BDC', fontStyle: 'bold' }, { token: 'string', foreground: '0A7F70' },
    { token: 'number', foreground: 'B2600C' }, { token: 'comment', foreground: '7A86A5', fontStyle: 'italic' },
    { token: 'type', foreground: '7648D4' }, { token: 'operator', foreground: '33405F' },
  ],
  colors: {
    'editor.background': '#FFFFFF', 'editor.foreground': '#141B2E', 'editorLineNumber.foreground': '#9AA5C0',
    'editorLineNumber.activeForeground': '#33405F', 'editor.lineHighlightBackground': '#F3F5FB',
    'editor.selectionBackground': '#3A5BDC33', 'editorCursor.foreground': '#0A7F70', 'editorGutter.background': '#FFFFFF',
    'editorIndentGuide.background1': '#E2E8F5', 'scrollbarSlider.background': '#3A5BDC22',
  },
});

export const THEMES = [['auto', 'Auto (match app theme)'], ['secureai-dark', 'SecureAI Dark'], ['secureai-light', 'SecureAI Light'], ['vs-dark', 'VS Dark'], ['hc-black', 'High Contrast'], ['vs', 'VS Light']];
export const MONACO_LANG = { python: 'python', cpp: 'cpp', java: 'java', minic: 'minic' };
export default monaco;
