+++
repo = "https://github.com/BurntSushi/ripgrep"
commit = "3e85c6c148fdce38a99ceeb9d2780dc7b03b4a4f"
image = "rust:1.96-slim"
setup = "cargo test --locked --no-run -q"
test = "cargo test --locked -q --test integration misc::single_file"
expect = 'test result: ok\. 1 passed'
sabotage = 'sed -i "s/the result of luck\. Sherlock Holmes$/the result of luck. Sherlock Holmez/" tests/misc.rs'
watch = ["Cargo.toml", "Cargo.lock", "build.rs", ".github/workflows", "tests/tests.rs", "tests/macros.rs", "tests/util.rs", "tests/hay.rs", "tests/misc.rs"]
+++

ripgrep is a recursive, gitignore-aware regex search tool. The root package
builds the `rg` binary. The other nine library crates in `crates/` are
workspace members, published separately as `grep`, `grep-*`, `globset` and
`ignore`.
`rust-version` is 1.96 and the edition is 2024 (`[workspace.package]` in
Cargo.toml).

## Layout

- `crates/core/`: the `rg` binary (`[[bin]] path = "crates/core/main.rs"`).
  `flags/defs.rs` defines every flag as a unit struct implementing `Flag`,
  including its docs. `flags/lowargs.rs` and `flags/hiargs.rs` turn parsed
  flags into settings. `flags/doc/` holds the help and man page templates and
  `flags/complete/` the shell completions. `search.rs` and `haystack.rs`
  connect the library crates.
- `crates/printer`: output formats (standard, `--json`, summary), colors and
  hyperlinks. `crates/searcher`: line-oriented and multiline searching,
  binary detection, encodings. `crates/ignore`: gitignore/`.ignore` rules and
  the parallel directory walker. `crates/globset`: glob matching.
  `crates/regex` and `crates/pcre2`: the two regex engines behind
  `crates/matcher`'s trait. `crates/grep`: a facade crate re-exporting the others.
  `crates/cli`: process, decompression and terminal helpers.
- Library crates keep their unit tests in `mod tests` inside the source files.
- `tests/`: one integration test target named `integration` (`tests/tests.rs`;
  Cargo.toml sets `autotests = false`). `feature.rs` is where new features get
  tests; `regression.rs`, `misc.rs`, `json.rs`, `multiline.rs`, `binary.rs`
  and others cover their areas. `hay.rs` holds shared haystacks such as
  `SHERLOCK`; `tests/data/` holds binary inputs.
- `CHANGELOG.md`: per-release sections listing enhancements and bug fixes by
  issue number. `GUIDE.md` and `FAQ.md`: user docs.

## Conventions

- Upstream CI (`.github/workflows/ci.yml`) builds and tests on Rust 1.96.0,
  stable, beta and nightly, on Linux, macOS and Windows, plus 32-bit and big-endian
  targets through `cross`. It runs `cargo build --workspace` with and
  without `--features pcre2`, and `cargo test --workspace` with
  `--features pcre2`, except on cross targets, which test without it.
- The test job also runs `ci/test-complete` (zsh completions) outside cross
  and Windows. Separate jobs run `cargo fmt --all --check`,
  `cargo doc --no-deps --document-private-items --workspace`, a `wasm` job
  that adds the wasm32-wasip1 target and runs `cargo build`, and a nightly
  `cargo test -p ignore --benches`.
- `rustfmt.toml` sets `max_width = 79` and `use_small_heuristics = "max"`.
- Integration tests use the `rgtest!(name, |dir: Dir, mut cmd: TestCommand|
  {...})` macro from `tests/macros.rs`. They write files with `dir.create`, run
  `cmd.arg(...).stdout()` and compare with `eqnice!(expected, got)`.
- Commit subjects use `fix:`, `feat:` and `chore:` prefixes, with an issue
  or pull request number in parentheses when there is one.
- `AI_POLICY.md` (linked from `CONTRIBUTING.md`) does not allow autonomous
  agents to contribute. Pull request bodies, issues and replies must be
  written by a human.

## Traps

- Plain `cargo test` from the root tests only the root package (the `rg`
  binary and `integration`). The library crates' tests need `--workspace`
  or `-p <crate>`.
- With `--features pcre2`, `rgtest!` runs each test twice, the second time with
  `--pcre2`, so a failure can come from either engine. The feature pulls in
  `pcre2-sys` (see Cargo.lock).
- Integration tests run the `rg` binary that Cargo builds (`CARGO_BIN_EXE_rg`)
  in a directory under the system temp dir, with `RIPGREP_CONFIG_PATH`
  removed and `--path-separator /` added. `--path-separator` can be passed
  again to override it.
- Tests that need external tools (`xz`, `gzip`, `bzip2`, `lz4`, `brotli`,
  `zstd`, ...) check `cmd_exists` and return early, so they pass without
  checking anything when those tools are missing. On Ubuntu, CI installs
  most of them with `ci/ubuntu-install-packages`.
- Filter integration tests by module path:
  `cargo test --test integration misc::single_file`. Unit tests in the `rg`
  binary, such as `flags::defs::tests::available_shorts`, are selected with
  `--bin rg`, as CI does.
