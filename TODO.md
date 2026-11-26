  • Not run locally: node / npm aren't installed on this host, so js/tests/*.test.js and python/tests/check_parity.py were reviewed manually
  and wired into ./lint and .github/workflows/ci.yml rather than executed here.
  • To finish up:
      1. Review and commit the rearranged files (needed before check-manifest and tablish run cleanly on the main git index).
      2. Optionally install dev tools in your railroad env (pip install -e ".[dev]"), add PyPI credentials (secrets.json or TWINE_PASSWORD),
      and test tablish bugfix --dry-run.
      3. On npmjs.com, configure Trusted Publishing for railroad-diagrams pointing to .github/workflows/publish-npm.yml (or add an NPM_TOKEN
      GitHub Actions secret), or run cd js && npm publish --access public locally once node/npm is available.