# cpp_devtools

The [BXL cell](.) queries configured Buck2 C++ targets. It reads
Prelude compilation commands and the module graph from `rules_cppm`.
Checks use the configured compiler tools and the workspace's Python
bootstrap toolchain.

## Enable the tools

Add `dev_deps = {"cpp_devtools": "0.1.0"}` to the root Buckmod `module()`
declaration and regenerate the lock. Only the development workspace
imports the cell. The registry record shares `rules_cppm` with the project
and grants access to `prelude` and `toolchains`.

The commands below use the `examples/cpp` workspace in `buckmod-registry`.
Use a fully qualified label such as `root//app:app` to address the
application from the BXL cell.

```sh
./buck2 bxl cpp_devtools//ide.bxl:compdb -- --target root//app:app
./buck2 bxl cpp_devtools//ide.bxl:prepare -- --target root//app:app --file main.cc
./buck2 bxl cpp_devtools//ide.bxl:impact -- --target root//app:app
./buck2 bxl cxx_rules//explain.bxl:explain -m release -- --target root//app:app
./buck2 bxl cpp_devtools//syntax.bxl:check -- --target root//app:app --deps true
./buck2 bxl cpp_devtools//check.bxl:all -- --target root//app:app --deps true
```

## Enforce checks in CI

```sh
./buck2 bxl cpp_devtools//check.bxl:ci -m release -- --target root//app:app --deps true
```

Use a Clang configuration. This entry point builds the selected `[check]`
subtargets and reads the completed formatting and lint reports, including
cache hits. A failed compilation, tool error or finding gives the command
a nonzero exit status. Omit `--deps true` to limit checks to the requested
targets. Use the individual queries below for JSON output.

## Read the results

- [IDE queries](ide.bxl) return a JSON path for the compilation database,
  preparation result or impact report. Pass `--source-only true` to
  `compdb` to omit scan-generated arguments. The database can still
  include standard library module sources. Use `sources` for a list of
  module graph manifests.
- [Explain](https://github.com/buckmod/rules_cpp_toolchain/blob/main/explain.bxl) reports compiler settings and runtime selection
  from `rules_cpp_toolchain`. The optional `--audit true` materializes
  the linked output and returns its path.
- [Syntax checking](syntax.bxl) builds the native Clang `[check]`
  subtargets. An empty JSON array means all selected targets passed.
- [Source checks](check.bxl) return a map from target labels to
  report paths. Read each report's `data.status` and `data.message`.
  BXL can finish successfully when a report contains findings. The
  `fmt` and `lint` entry points run individual checks. Lint requires Clang.
  Each handwritten file tracks its ancestor `.clang-format`, `_clang-format`,
  `.clang-format-ignore` or `.clang-tidy` files up to the workspace root.
  Clang resolves precedence and inheritance. For settings outside the workspace
  or a changed system tool, use `--refresh` with a new value.

To test a working tree, copy [the repository](.) into the consumer at
`local/devtools`, set `local_paths = {"cpp_devtools": "local/devtools"}`
in `module()` and regenerate the lock. The repository root is the cell root.

## Module graph and compatibility tests

Each file returned by `ide.bxl:sources` contains the schema `version` (1),
`target`, `configuration` and a `graph` keyed by node label. Read the
`modules` array for all primary names owned by that node. Importers have
an empty array. The singular `module` field is populated only for a single
primary. Each node also lists `sources`, direct `deps` and re-exported
`forward` edges. The query materializes generated sources before returning.

Check out `registry` as `buckmod-registry`, `rules_cppm` and
`rules_cpp_toolchain` next to this checkout. See
[the consumer workflow](.github/workflows/consumer.yml) for compatible
revisions and Linux packages. With DotSlash, Clang and GCC on PATH run
`python3 -m unittest discover -s tests -v`. The tests copy the example
and local cells into temporary workspaces and use the example's launcher.

## Check module structure

Build the optional workspace command with `go install ./cmd/cppdev` from
this repository. Run it in a project root with the matching BXL cell.

```sh
cppdev modules -m release //app:app
cppdev modules --strict-names //...
```

The command requests configured source manifests, reads generated and
handwritten units, and emits a JSON report. Findings include module
ownership, hidden imports, implementation partitions imported by interfaces
and missing re-exports. A finding gives a nonzero exit status. A path
convention is enforced only with `--strict-names`.

The [source analyzer](internal/cxxmodules/) is adapted from the MIT-licensed
clangup module checker. It reads declarations and imports from source text.
Preprocessing can change the active declarations. Conditional imports may
be unresolved, and inputs outside the module graph can require additional
context. Buck2 continues to use the compiler scan to plan the build.

## Preview and apply fixes

```sh
cppdev fix //app:app
cppdev fix --kind fmt --apply //app:app
cppdev fix --apply //app:app
```

The default preview prints Clang's proposed replacements and diffs.
Choose `fmt`, `lint` or `all` with `--kind`. The combined operation
applies lint replacements first and queries formatting again against the
resulting source. The command rechecks the selected targets after writing.
Remaining findings return a nonzero exit status.

Only the explicit workspace command writes files. Each phase validates
the selected reports and source digests, combines identical suggestions
and rejects overlaps before writing. It skips generated artifacts and
suggestions spanning unselected files. Each file is replaced atomically.
A concurrent edit can stop a batch after earlier files were updated.

## Install an editor database

```sh
cppdev compdb //app:app
cppdev compdb --source-only --replace -m release //app:app
```

Run in the project root. The command materializes and validates the selected
database before installing a snapshot at `compile_commands.json`. It
preserves an existing file unless you pass `--replace`. Repeat the command
after changing target flags or adding sources. Use `--source-only` for editors
that build their own module files.

## Audit an ELF output

```sh
cppdev audit //app:app
cppdev audit --require-baseline -m arm //app:app
```

The command requests `explain.bxl:explain --audit true`. For a registered
Buckmod SDK the query follows the selected profile to its locked sysroot
artifact and checks the target triple. The command passes that triple and
the pinned `sdk.abi` JSON to `clangup audit` and returns its exit status.
For an unpinned local toolchain it inspects the ELF file. Use
`--require-baseline` for a deployment check that rejects missing metadata.

Install a version of clangup providing `audit --abi-file` on PATH. On
x86-64 glibc Linux, run `CPPDEV_TEST_CLANGUP=1 go test ./...` to exercise
an accepted ELF file and a deliberate glibc mismatch.
