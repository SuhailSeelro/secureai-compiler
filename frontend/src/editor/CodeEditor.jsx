import { useEffect, useRef } from 'react';
import Editor from '@monaco-editor/react';
import monaco, { MONACO_LANG } from './monacoSetup';
import { Loader2 } from 'lucide-react';

const SEV = { error: monaco.MarkerSeverity.Error, warning: monaco.MarkerSeverity.Warning, info: monaco.MarkerSeverity.Info };

/** Monaco wrapper: controlled value, error markers, goto-line requests and keyboard commands. */
export default function CodeEditor({ path, language, value, onChange, options, theme = 'secureai-dark', markers = [], goto, commands = {} }) {
  const editorRef = useRef(null);
  const cmdRef = useRef(commands);
  cmdRef.current = commands;

  const onMount = (editor) => {
    editorRef.current = editor;
    const { KeyMod: M, KeyCode: K } = monaco;
    editor.addCommand(M.CtrlCmd | K.Enter, () => cmdRef.current.run?.());
    editor.addCommand(M.CtrlCmd | K.KeyS, () => cmdRef.current.save?.());
    editor.addCommand(M.CtrlCmd | M.Shift | K.KeyB, () => cmdRef.current.compile?.());
    editor.addCommand(M.CtrlCmd | M.Shift | K.KeyS, () => cmdRef.current.scan?.());
    editor.addCommand(M.CtrlCmd | M.Shift | K.KeyO, () => cmdRef.current.optimize?.());
    editor.addCommand(M.CtrlCmd | M.Shift | K.KeyA, () => cmdRef.current.analyze?.());
  };

  useEffect(() => {
    const ed = editorRef.current;
    const model = ed?.getModel();
    if (!model) return;
    monaco.editor.setModelMarkers(model, 'secureai', markers.filter((m) => m.line >= 1 && m.line <= model.getLineCount()).map((m) => {
      const col = Math.min(Math.max(m.column || 1, 1), model.getLineMaxColumn(m.line));
      const word = model.getWordAtPosition({ lineNumber: m.line, column: col });
      return { severity: SEV[m.severity] || SEV.error, message: m.message, startLineNumber: m.line, startColumn: word ? word.startColumn : col,
               endLineNumber: m.line, endColumn: word ? word.endColumn : model.getLineMaxColumn(m.line), source: m.source || 'SecureAI' };
    }));
  }, [markers, value, path]);

  useEffect(() => {
    if (goto && editorRef.current) {
      editorRef.current.revealLineInCenter(goto.line);
      editorRef.current.setPosition({ lineNumber: goto.line, column: goto.column || 1 });
      editorRef.current.focus();
    }
  }, [goto]);

  return (
    <Editor
      path={path}
      language={MONACO_LANG[language] || 'plaintext'}
      theme={theme}
      value={value}
      onChange={(v) => onChange(v ?? '')}
      onMount={onMount}
      loading={<div className="center-pad"><Loader2 className="spin" /> Loading editor…</div>}
      options={{
        automaticLayout: true, minimap: { enabled: false }, scrollBeyondLastLine: false, tabSize: 4, insertSpaces: true,
        autoIndent: 'full', matchBrackets: 'always', bracketPairColorization: { enabled: true }, folding: true, showFoldingControls: 'always',
        lineNumbers: 'on', renderWhitespace: 'selection', smoothScrolling: true, cursorSmoothCaretAnimation: 'on', cursorBlinking: 'smooth',
        fontFamily: '"Cascadia Code","JetBrains Mono",Consolas,"SF Mono",monospace', fontLigatures: true, padding: { top: 12 },
        find: { addExtraSpaceOnTop: false }, quickSuggestions: true, wordBasedSuggestions: 'currentDocument',
        ...options,
      }}
    />
  );
}
