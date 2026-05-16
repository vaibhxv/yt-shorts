import Editor, { useMonaco } from '@monaco-editor/react';
import { useEffect } from 'react';

interface Props {
  value: string;
  onChange: (value: string) => void;
  schema?: object | null;
  height?: number;
}

const SCHEMA_URI = 'inmemory://schema/script.json';
const MODEL_URI = 'inmemory://model/script.json';

export function JsonEditor({ value, onChange, schema, height = 420 }: Props) {
  const monaco = useMonaco();

  useEffect(() => {
    if (!monaco || !schema) return;
    monaco.languages.json.jsonDefaults.setDiagnosticsOptions({
      validate: true,
      allowComments: false,
      enableSchemaRequest: false,
      schemas: [
        {
          uri: SCHEMA_URI,
          fileMatch: [MODEL_URI],
          schema,
        },
      ],
    });
  }, [monaco, schema]);

  return (
    <div className="rounded-xl overflow-hidden border border-ink-700">
      <Editor
        path={MODEL_URI}
        defaultLanguage="json"
        height={height}
        theme="vs-dark"
        value={value}
        onChange={(v) => onChange(v ?? '')}
        options={{
          minimap: { enabled: false },
          fontFamily: 'JetBrains Mono, ui-monospace, monospace',
          fontSize: 13,
          tabSize: 2,
          smoothScrolling: true,
          formatOnPaste: true,
          formatOnType: true,
          scrollBeyondLastLine: false,
          renderWhitespace: 'selection',
          lineNumbers: 'on',
        }}
      />
    </div>
  );
}
