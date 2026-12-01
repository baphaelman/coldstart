+++
repo = "https://github.com/chalk/chalk"
commit = "72110019e147683f60e13fa0ff5c14a0c27cd9fe"
image = "node:22-bookworm-slim"
setup = "npm install --no-audit --no-fund"
test = "node --test --test-reporter=spec --test-name-pattern='^style string$' test/chalk.js"
expect = 'pass 1\s+\S+ fail 0'
sabotage = 'sed -i "s/bgRed: \[41, 49\]/bgRed: [42, 49]/" source/vendor/ansi-styles/index.js'
watch = ["package.json", ".npmrc", ".github/workflows", "test/chalk.js", "source/index.js", "source/vendor/ansi-styles/index.js"]
+++

chalk is a pure-ESM JavaScript library for styling terminal strings with ANSI
escape codes. No runtime dependencies: the two helpers it needs are vendored.
`engines.node` is `>=22`.

## Layout

- `source/index.js`: the whole library. `createChalk` builds the chainable
  instance, `createBuilder`/`createStyler` chain styles, `applyStyle` wraps the
  string and re-opens outer styles around nested ones, and `createModelConverters`
  handles `rgb`/`hex`/`ansi256` with downsampling by `level`. Exports include
  `Chalk`, `chalkStderr`, `supportsColor`, the `*Names` style lists and the
  default `chalk`.
- `source/utilities.js`: string helpers used by `applyStyle` for nested closes
  and line breaks.
- `source/index.d.ts`: hand-written types. Change it alongside any API change.
- `source/vendor/ansi-styles/` and `source/vendor/supports-color/`: vendored
  copies, reached through the `#ansi-styles` and `#supports-color` entries in
  `package.json` `imports` (supports-color resolves to `browser.js` outside Node). Escape code
  tables live in `source/vendor/ansi-styles/index.js`; color detection
  (`FORCE_COLOR`, `--color`, `TERM`, `CI`) in `source/vendor/supports-color/index.js`.
- `test/*.js`: `node:test` files with `node:assert/strict`. `test/chalk.js`
  holds most behavior tests and sets `chalk.level = 3` at the top.
  `test/force-color.js` and `test/level.js` spawn `test/_force-color-fixture.js`
  and `test/_fixture.js` with execa and compare their stdout.
- `benchmark.js`: `node:bench` suite run by `npm run bench`.
- `examples/`: demo scripts; they import dev dependencies (`color-convert`,
  `log-update`, `ansi-styles`).
- `readme.md`: the API documentation. Update it when behavior changes.

## Conventions

- Upstream CI (`.github/workflows/main.yml`) runs `npm install` then `npm test`
  on Node 26 and 22.
- `npm test` is `xo && c8 node --test 'test/[!_]*.js' && tsc --noEmit --types
  node source/index.d.ts`: lint, then all tests under coverage, then a type
  check of the declarations. Files starting with `_` in `test/` are fixtures,
  not test files.
- xo enforces style (tabs, which `.editorconfig` also sets) and ignores `source/vendor`.
  The `xo` field in `package.json` turns some rules off.
- Tests are flat `test('description', () => {...})` calls that compare full
  strings with escape codes written as `\u{1B}[31m`. Set `level` explicitly
  (on `chalk` or with `new Chalk({level})`) so the result does not depend on
  the terminal.
- No changelog file; `contributing.md` only points to the code of conduct.

## Traps

- There is no lockfile: `.npmrc` sets `package-lock=false`, so `npm install`
  resolves dev dependencies fresh each time and writes no `package-lock.json`.
- Node 22 defaults to the TAP reporter when stdout is not a TTY, which is what
  `npm test` prints in CI and in pipes. Pass `--test-reporter=spec` for the
  readable form.
- Run one test with `node --test --test-name-pattern='^name$' test/chalk.js`.
  `test/chalk.js` prints `TERM:` and `platform:` lines on load; that is not a
  failure.
- `npm run bench` uses `node --experimental-bench --bench`; on Node 22 it
  fails with `bad option: --experimental-bench`.
- `npm test` stops at the first failing stage: an xo lint error means the tests
  never ran.
