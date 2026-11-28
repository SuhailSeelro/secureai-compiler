import { useMemo } from 'react';

/** Line-level diff (LCS) rendered side by side. Inputs are arrays of lines. */
export function diffLines(a, b) {
  const n = a.length, m = b.length;
  if (n * m > 400000) return [...a.map((t) => ({ t: 'del', text: t })), ...b.map((t) => ({ t: 'add', text: t }))];
  const dp = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const ops = [];
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) { ops.push({ t: 'eq', text: a[i] }); i++; j++; }
    else if (dp[i + 1][j] >= dp[i][j + 1]) ops.push({ t: 'del', text: a[i++] });
    else ops.push({ t: 'add', text: b[j++] });
  }
  while (i < n) ops.push({ t: 'del', text: a[i++] });
  while (j < m) ops.push({ t: 'add', text: b[j++] });
  return ops;
}

export default function DiffView({ before, after, leftTitle = 'Original', rightTitle = 'Optimized' }) {
  const rows = useMemo(() => {
    const ops = diffLines(before, after);
    const out = [];
    for (let k = 0; k < ops.length;) {
      if (ops[k].t === 'eq') { out.push([ops[k].text, 'eq', ops[k].text, 'eq']); k++; continue; }
      const dels = [], adds = [];
      while (k < ops.length && ops[k].t !== 'eq') { (ops[k].t === 'del' ? dels : adds).push(ops[k].text); k++; }
      for (let x = 0; x < Math.max(dels.length, adds.length); x++) out.push([dels[x] ?? '', x < dels.length ? 'del' : 'pad', adds[x] ?? '', x < adds.length ? 'add' : 'pad']);
    }
    return out;
  }, [before, after]);
  return (
    <div className="diff" role="table" aria-label="Before and after comparison">
      <div className="col"><div className="hd">{leftTitle}</div>{rows.map((r, i) => <span key={i} className={`ln ${r[1] === 'eq' ? '' : r[1]}`}>{r[0] || ' '}</span>)}</div>
      <div className="col"><div className="hd">{rightTitle}</div>{rows.map((r, i) => <span key={i} className={`ln ${r[3] === 'eq' ? '' : r[3]}`}>{r[2] || ' '}</span>)}</div>
    </div>
  );
}
