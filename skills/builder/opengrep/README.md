# The security rules for the code a build writes (a pinned copy)

`scripts/code_scan.py` reads its rules from `rules/`. It never fetches rules, so the same code gives the same answer.

- **Source:** https://github.com/opengrep/opengrep-rules, commit `f1d2b562b414783763fd02a6ed2736eaed622efa`
- **Part:** the rules of the category "security" for JavaScript, TypeScript, Java, Python, C#, Go, PHP, Kotlin, Ruby, Dockerfile and GitHub Actions; unchanged
- **License:** `LICENSE` (LGPL 2.1 with the Commons Clause: the rules may not be sold). Elixa is a tool our engineers use; it is not sold.

To update: copy the same folders from a newer commit and change the commit above. The results may change with it.
