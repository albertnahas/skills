# mob-review

A pull request walkthrough out loud, in your own browser, like a senior reviewer next to you.

It does the whole review first: reads every changed file, checks the other side of the contract, runs the tests and the type check. Then it opens the PR, jumps file by file in an order that tells the story, highlights the before and after lines, and narrates each stop with macOS `say`. Every spoken claim is one it already checked. It never approves, merges or posts without your go-ahead.

`browser-helpers.js` works around GitHub's virtualised diff view: it jumps by the per-file anchor (`diff-` + SHA-256 of the path) and searches snippets only inside that file.

**Requirements:** macOS (`say`), Claude in Chrome, `gh`. Try: "mob review <pr-url>".
