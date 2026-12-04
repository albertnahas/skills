// mob-review browser helpers.
// Paste this whole file into mcp__claude-in-chrome__javascript_tool ONCE per tour, on a
// GitHub pull request /files page. Then drive each stop with a single __mob(...) call.
//
//   await __mob('path/to/file.ts', ['const foo =', 'return bar'])
//
// Jumps to that file in the diff, highlights every row containing one of the snippets,
// scrolls the first one into view, and reports anything it could not find.
//
// Why it works this way: GitHub's changes view is virtualised, so scrolling to a text
// match or a file header does nothing. Every file diff is wrapped in an element whose id
// is 'diff-' + sha256(repo-relative path), so that anchor is the only reliable way in.
// And snippets MUST be searched inside that file's container, otherwise a common string
// like 'values: [' matches a test file thirty files earlier.

window.__mobAnchor = async (path) => {
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(path));
  return 'diff-' + [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('');
};

window.__mobStyle = () => {
  if (document.getElementById('mob-style')) return;
  const s = document.createElement('style');
  s.id = 'mob-style';
  s.textContent = `
    tr.mob-hl > td { background: rgba(255,145,0,.20) !important;
      box-shadow: inset 0 1px 0 #ff9100, inset 0 -1px 0 #ff9100 !important; }
    tr.mob-hl > td:first-child { box-shadow: inset 4px 0 0 #ff9100,
      inset 0 1px 0 #ff9100, inset 0 -1px 0 #ff9100 !important; }
    @keyframes mobflash { 0%,100% { background: rgba(255,145,0,.20) }
      50% { background: rgba(255,145,0,.58) } }
    tr.mob-flash > td { animation: mobflash .55s ease-in-out 3; }`;
  document.head.appendChild(s);
};

window.__mobClear = () =>
  document.querySelectorAll('tr.mob-hl').forEach((e) => e.classList.remove('mob-hl', 'mob-flash'));

// Jump to a file in the diff and highlight the lines that matter.
// path     - repo-relative path, exactly as it appears in the diff
// snippets - string or array of strings; each matches the FIRST row containing it
window.__mob = async (path, snippets = []) => {
  const id = await window.__mobAnchor(path);
  location.hash = '#x'; // force a re-jump even when already on this hash
  location.hash = '#' + id;

  const scope = document.getElementById(id);
  if (!scope) return { error: 'file not in this diff (check the path spelling)', path };

  window.__mobStyle();
  window.__mobClear();

  const rows = [...scope.querySelectorAll('tr.diff-line-row')];
  const list = [].concat(snippets);
  const found = [];
  for (const sn of list) {
    const row = rows.find((e) => (e.textContent || '').includes(sn));
    if (row) {
      row.classList.add('mob-hl', 'mob-flash');
      found.push(sn);
    }
  }

  const first = document.querySelector('tr.mob-hl');
  if (first) first.scrollIntoView({ block: 'center' });

  return {
    file: path.split('/').pop(),
    rowsInFile: rows.length,
    highlighted: found.length,
    missed: list.filter((s) => !found.includes(s)),
  };
};
