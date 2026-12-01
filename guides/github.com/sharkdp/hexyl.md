+++
repo = "https://github.com/sharkdp/hexyl"
commit = "6ecc29b9c8c84d08a7e860f7f69c22b113b480ea"
image = "rust:1.88-slim"
setup = "cargo test --locked --no-run -q"
test = "cargo test --locked -q --test integration_tests basic::can_print_simple_ascii_file"
expect = 'test result: ok\. 1 passed'
sabotage = "sed -i 's/30 31 32 33 34 35 36 37 /30 31 32 33 34 35 36 38 /' tests/integration_tests.rs"
watch = ["Cargo.toml", "Cargo.lock", ".github/workflows", "tests/integration_tests.rs", "tests/examples"]
+++

hexyl is a command-line hex viewer: one binary crate (`src/main.rs`) on top of a
library crate (`src/lib.rs`). Rust only, no system dependencies.

## Layout

- `src/lib.rs`: the library. `PrinterBuilder` configures a `Printer`, which
  renders bytes into the bordered table. Most behavior changes land here.
- `src/main.rs`: the CLI. clap 4 derive arguments, unit parsing for
  `--length`/`--skip` (like `4KiB`), and `fn run()`. Unit tests for it live in
  `src/tests.rs` (`mod tests;` at the bottom of main.rs).
- `src/colors.rs`: color constants per byte category. `src/input.rs`: reading
  files or stdin, with skipping.
- `tests/integration_tests.rs`: runs the real binary with `assert_cmd`, one
  `mod` per flag (`basic`, `length`, `skip`, ...), against files in
  `tests/examples/`.
- `doc/hexyl.1.md`: the man page source (pandoc). Update it when adding a flag.
- `examples/simple.rs`: library usage; CI runs it.

## Conventions

- Upstream CI runs `cargo fmt -- --check`, `cargo clippy --locked --all-targets`
  and `cargo test --locked`, on stable and on the MSRV (`rust-version` in
  Cargo.toml, 1.88 at this commit). Keep `--locked`.
- Integration tests compare the whole output string, borders included. Pass
  `--color=never` so ANSI codes stay out of expected output.
- Any behavior change gets a line in `CHANGELOG.md` under "unreleased", like
  `- Short description, see #123 (@user)`. New features: open an issue first.

## Traps

- Cargo prints a warning about `package.homepage` being redundant on every
  build. It is harmless; ignore it.
- One run of the full suite is fast (about 60 tests, under a second after the
  build). The slow part is the first build of dependencies.
- Expected outputs contain box-drawing characters (`┌ ┊ │`). Editors or tools
  that change encoding or trailing spaces break the tests.
- A test filter like `basic::` matches tests in both `src/tests.rs` and
  `tests/integration_tests.rs`; add `--test integration_tests` to run only the
  integration file.
