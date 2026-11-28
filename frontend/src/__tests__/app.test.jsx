import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within, cleanup } from '@testing-library/react';
import App from '../App.jsx';
import { ToastProvider } from '../hooks/useToasts.jsx';

const mount = (hash = '#/dashboard') => { window.location.hash = hash; return render(<ToastProvider><App /></ToastProvider>); };
const nav = (name) => fireEvent.click(within(document.querySelector('.sidebar')).getByRole('button', { name }));
const editor = () => screen.getByTestId('editor');
const type = (v) => fireEvent.change(editor(), { target: { value: v } });
const btn = (name) => screen.getByRole('button', { name });
const onPage = async (title) => { await waitFor(() => expect(document.querySelector('.page h1')?.textContent).toBe(title)); return within(document.querySelector('.page')); };
const ready = () => waitFor(() => expect(editor().value.length).toBeGreaterThan(0));

beforeEach(() => { cleanup(); localStorage.clear(); window.location.hash = '#/dashboard'; });

describe('SecureAI Compiler UI against the real backend', () => {
  it('theme toggle switches the whole app (and the editor) between dark and light and remembers it', async () => {
    mount('#/workspace');
    await ready();
    const group = within(document.querySelector('.sidebar')).getByRole('group', { name: 'Colour theme' });
    fireEvent.click(within(group).getByRole('button', { name: 'Light theme' }));
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(JSON.parse(localStorage.getItem('secureai.theme'))).toBe('light');
    await waitFor(() => expect(editor().getAttribute('data-theme')).toBe('secureai-light'));
    expect(within(group).getByRole('button', { name: 'Light theme' }).getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(within(group).getByRole('button', { name: 'Dark theme' }));
    expect(document.documentElement.dataset.theme).toBe('dark');
    await waitFor(() => expect(editor().getAttribute('data-theme')).toBe('secureai-dark'));
  });

  it('settings page offers the theme choice too', async () => {
    mount('#/settings');
    expect(await screen.findByRole('heading', { name: 'Appearance' })).toBeTruthy();
    const page = within(document.querySelector('.page'));
    fireEvent.click(page.getByRole('button', { name: 'Light theme' }));
    expect(document.documentElement.dataset.theme).toBe('light');
    fireEvent.click(page.getByRole('button', { name: 'Dark theme' }));
    expect(document.documentElement.dataset.theme).toBe('dark');
  });

  it('dashboard shows real data and toolchain status', async () => {
    mount();
    expect(await screen.findByText('Saved projects')).toBeTruthy();
    expect(await screen.findByText('Python interpreter')).toBeTruthy();
    expect(screen.getByText(/Execution isolation:/)).toBeTruthy();
    expect(screen.getByText('Code executions')).toBeTruthy();
  });

  it('runs Python in the workspace and shows real output in the terminal', async () => {
    mount('#/workspace');
    await ready();
    expect(editor().value).toContain('fibonacci');
    fireEvent.click(btn('Run'));
    expect(await screen.findByText(/Fibonacci: \[0, 1, 1, 2, 3, 5, 8, 13, 21, 34\]/, {}, { timeout: 15000 })).toBeTruthy();
    expect(await screen.findByText(/■ success · exit code 0/)).toBeTruthy();
  });

  it('shows compile errors in the Problems tab', async () => {
    mount('#/workspace');
    await ready();
    type('x = 1\ndef f(:\n  pass');
    fireEvent.click(btn('Compile'));
    // a compile error switches the bottom panel to Problems automatically
    expect(await screen.findByText(/SyntaxError: invalid syntax/, {}, { timeout: 15000 })).toBeTruthy();
    expect(screen.getByRole('tab', { name: /Problems/ }).textContent).toMatch(/1/);
    fireEvent.click(screen.getByRole('tab', { name: /Terminal/ }));
    expect(await screen.findByText(/■ compile error · exit code 1/)).toBeTruthy();
  });

  it('security scan lists findings with evidence labels', async () => {
    mount('#/workspace');
    await ready();
    type('import os\nos.system(input())');
    fireEvent.click(btn('Scan'));
    expect(await screen.findByText('Insecure OS command execution', {}, { timeout: 15000 })).toBeTruthy();
    expect(screen.getByText('AST + taint')).toBeTruthy();
    expect(screen.getByText(/not confirmed exploits/)).toBeTruthy();
  });

  it('MiniC: pipeline, optimiser preview, confirmed apply and undo', async () => {
    mount('#/workspace');
    await ready();
    fireEvent.change(screen.getByLabelText('Language'), { target: { value: 'minic' } });
    fireEvent.click(await screen.findByRole('button', { name: 'Switch' }));
    await waitFor(() => expect(editor().value).toContain('MiniC'));
    type('int a = 2 * 3;\nint unused = 5;\nprint(a);');

    fireEvent.click(btn('Analyse'));
    expect(await screen.findByText('Lexical Analysis', {}, { timeout: 15000 })).toBeTruthy();
    expect(screen.getByText('Intermediate Representation')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /^Symbols/ }));
    expect(await screen.findByText('unused')).toBeTruthy();

    fireEvent.click(btn('Optimise'));
    fireEvent.click(await screen.findByRole('button', { name: /Preview optimised output/ }));
    expect((await screen.findAllByText(/Constant folding/, {}, { timeout: 15000 })).length).toBeGreaterThan(0);
    expect(editor().value).toContain('int unused');                      // preview never modifies the source
    const applyBtn = () => screen.getByRole('button', { name: /Apply to editor/ });
    await waitFor(() => expect(applyBtn().disabled).toBe(false));         // disabled while the preview is still loading
    fireEvent.click(applyBtn());
    expect(editor().value).toContain('int unused');                      // still unchanged until confirmed
    fireEvent.click(await screen.findByRole('button', { name: 'Apply' }));
    await waitFor(() => expect(editor().value.trim()).toBe('print(6);'));
    fireEvent.click(await screen.findByRole('button', { name: /Undo apply/ }));
    await waitFor(() => expect(editor().value).toContain('int unused'));
  });

  it('runs MiniC end to end', async () => {
    mount('#/workspace');
    await ready();
    fireEvent.change(screen.getByLabelText('Language'), { target: { value: 'minic' } });
    fireEvent.click(await screen.findByRole('button', { name: 'Switch' }));
    await waitFor(() => expect(editor().value).toContain('MiniC'));
    fireEvent.click(btn('Run'));
    expect(await screen.findByText(/sum of 1\.\. 9 = 45/, {}, { timeout: 15000 })).toBeTruthy();
  });

  it('optimiser explains that other languages are unsupported', async () => {
    mount('#/workspace');
    await ready();
    fireEvent.click(btn('Optimise'));
    expect(await screen.findByText(/optimiser works on the MiniC language only/)).toBeTruthy();
  });

  it('AI panel degrades gracefully when Ollama is unavailable', async () => {
    mount('#/workspace');
    await ready();
    fireEvent.click(btn('AI'));
    expect(await screen.findByText(/Ollama is not reachable|no model is selected/i, {}, { timeout: 10000 })).toBeTruthy();
    expect(btn('Explain code')).toBeTruthy();
  });

  it('saves a project, lists it, shows history and deletes it', async () => {
    mount('#/workspace');
    await ready();
    fireEvent.click(btn('Run'));
    await screen.findByText(/■ success/, {}, { timeout: 15000 });
    fireEvent.click(btn('Save'));
    const input = await screen.findByPlaceholderText('e.g. Lexer experiments');
    fireEvent.change(input, { target: { value: 'UI Test Project' } });
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(window.location.hash).toMatch(/#\/workspace\/\d+/), { timeout: 10000 });

    nav('Projects');
    expect(await (await onPage('Projects')).findByText('UI Test Project')).toBeTruthy();
    nav('History');
    expect((await screen.findAllByText('main.py', {}, { timeout: 10000 })).length).toBeGreaterThan(0);

    nav('Projects');
    const page = () => within(document.querySelector('.page'));   // the workspace stays mounted (hidden), so scope to the visible page
    const card = (await (await onPage('Projects')).findByText('UI Test Project')).closest('.card');
    fireEvent.click(within(card).getByRole('button', { name: /Delete/ }));
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Delete' }));
    await waitFor(() => expect(page().queryByText('UI Test Project')).toBeNull(), { timeout: 10000 });
  });

  it('settings pages render real toolchain data and AI connection failure', async () => {
    mount('#/settings');
    expect(await screen.findByRole('heading', { name: 'Editor' })).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Compiler & toolchain' }));
    expect(await screen.findByText('Toolchain detection')).toBeTruthy();
    expect(screen.getByText(/Isolation level:/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'AI assistant' }));
    const ep = await screen.findByPlaceholderText('http://127.0.0.1:11434');
    fireEvent.change(ep, { target: { value: 'http://127.0.0.1:9' } });
    fireEvent.click(screen.getByRole('button', { name: /Test connection/ }));
    expect(await screen.findByText(/Not reachable/, {}, { timeout: 10000 })).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Keyboard shortcuts' }));
    expect(screen.getByText('Ctrl + Enter')).toBeTruthy();
  });

  it('mobile layout exposes one panel at a time', async () => {
    globalThis.__MOBILE__ = true;
    window.matchMedia = (q) => ({ matches: true, media: q, addEventListener() {}, removeEventListener() {} });
    mount('#/workspace');
    await ready();
    expect(screen.getByRole('tab', { name: 'Tools' })).toBeTruthy();
    fireEvent.click(screen.getByRole('tab', { name: 'Terminal' }));
    expect(await screen.findByText(/Run your program with Ctrl\+Enter/)).toBeTruthy();
    fireEvent.click(screen.getByRole('tab', { name: 'Tools' }));
    expect(await screen.findByText('Compiler pipeline')).toBeTruthy();
  });
});
