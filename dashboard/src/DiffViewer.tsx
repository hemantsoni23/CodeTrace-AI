import type { DiffFile } from './api';

export function DiffViewer({ file, idPrefix = 'hunk', highlight, preserveFragment = false }: {
  file: DiffFile; idPrefix?: string; highlight?: { start: number; end: number }; preserveFragment?: boolean;
}) {
  const before = file.before.split('\n');
  const after = file.after.split('\n');
  const removed = new Set(file.removed_lines);
  const added = new Set(file.added_lines);

  return <section className="diff-view" aria-label={`Diff for ${file.path}`}>
    <div className="diff-title"><div><h3>{file.path}</h3>
      {file.old_path && file.old_path !== file.path && <p className="muted">Previously {file.old_path}</p>}</div>
      <span className="counts"><span>+{file.additions}</span> <span>−{file.deletions}</span></span></div>
    {file.skip_reason ? <p className="notice">{file.skip_reason}</p> : <>
      <div className="hunk-links" aria-label="Changed ranges">
        {file.hunks.map((hunk, index) => <a key={index} href={`#${idPrefix}-${index}`} onClick={preserveFragment ? event => {
          event.preventDefault();
          const target = document.getElementById(`${idPrefix}-${index}`);
          target?.scrollIntoView(); target?.focus({ preventScroll: true });
        } : undefined}>
          Old {hunk.old_start},{hunk.old_count} / New {hunk.new_start},{hunk.new_count}</a>)}
      </div>
      {file.hunks.map((hunk, index) => <section id={`${idPrefix}-${index}`} key={index} className="hunk" tabIndex={-1}
        aria-label={`Changed range ${index + 1}`}>
        <div className="hunk-label">@@ −{hunk.old_start},{hunk.old_count} +{hunk.new_start},{hunk.new_count} @@</div>
        <div className="diff-columns">
          <div><h4>Before</h4><pre tabIndex={0} aria-label={`Before range ${index + 1}`}><code>
            {before.slice(Math.max(0, hunk.old_start - 1), Math.max(0, hunk.old_start - 1) + hunk.old_count)
              .map((line, offset) => <span className={`code-line ${removed.has(hunk.old_start + offset) ? 'removed' : ''}`} key={offset}>
                <span className="line-number">{hunk.old_start + offset}</span><span className="line-marker">{removed.has(hunk.old_start + offset) ? '−' : ' '}</span>{line}{'\n'}</span>)}
          </code></pre></div>
          <div><h4>After</h4><pre tabIndex={0} aria-label={`After range ${index + 1}`}><code>
            {after.slice(Math.max(0, hunk.new_start - 1), Math.max(0, hunk.new_start - 1) + hunk.new_count)
              .map((line, offset) => <span className={`code-line ${added.has(hunk.new_start + offset) ? 'added' : ''} ${highlight && hunk.new_start + offset >= highlight.start && hunk.new_start + offset <= highlight.end ? 'evidence-line' : ''}`} key={offset}>
                <span className="line-number">{hunk.new_start + offset}</span><span className="line-marker">{added.has(hunk.new_start + offset) ? '+' : ' '}</span>{line}{'\n'}</span>)}
          </code></pre></div>
        </div>
      </section>)}
      {!file.hunks.length && <p className="empty">No textual hunks in this snapshot.</p>}
      <details className="raw-diff"><summary>Unified diff</summary><pre tabIndex={0}>{file.diff || 'No textual diff.'}</pre></details>
    </>}
  </section>;
}
