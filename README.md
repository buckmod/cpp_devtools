# cpp_devtools

This BXL cell queries configured Buck2 C++ targets for editor commands,
module graphs and source checks. The default [module bindings](bindings.bzl)
use the Prelude bundled with the [Buckmod fork](https://github.com/buckmod/buck2).
Checks run with the workspace's Python bootstrap toolchain.

## Start with an existing project

The [C++ starter](https://github.com/buckmod/buck2-cpp-starter) includes
this cell and its BXL aliases. From a locked checkout, use the project's
launcher directly. The optional [Go client](#check-module-structure) adds
workspace operations such as writing `compile_commands.json` and applying
formatting fixes.

```sh
./buck2 mod check
./buck2 mod explain cpp_devtools
./buck2 bxl compdb -- --target root//app:app
```

## Enable the tools

Select `buckmod/cpp_devtools` under the local alias `cpp_devtools`
in root `dev_deps`. For a Git pin, pass `package = "buckmod/cpp_devtools"`. Add the selected aliases to the
root `.buckconfig`. The last alias uses a separate toolchain provider.

```ini
[bxl_aliases]
fmt = cpp_devtools//check.bxl:fmt
lint = cpp_devtools//check.bxl:lint
check = cpp_devtools//check.bxl:all
ci = cpp_devtools//check.bxl:ci
syntax = cpp_devtools//syntax.bxl:check
compdb = cpp_devtools//ide.bxl:compdb
prepare = cpp_devtools//ide.bxl:prepare
impact = cpp_devtools//ide.bxl:impact
explain = cxx_rules//explain.bxl:explain
```

For a new exact release, [import its records](https://github.com/buckmod/buckmod/blob/main/docs/workspaces.md#select-a-registry).
For a Git pin or a removal, run `./buck2 mod resolve` and
`./buck2 mod check`. When removing `cpp_devtools`, remove its eight
aliases from `[bxl_aliases]` too. Keep `explain` if the project still uses
the C++ toolchain. Commit the changed configuration, manifest and lock.

Use `./buck2 bxl compdb -- --help` to inspect the compilation database arguments.
`bxl explain` comes from the selected C++ toolchain. The other commands
below use `cpp_devtools`. Qualify application labels with `root//` so
the query resolves them from the correct cell.

```sh
./buck2 bxl compdb -- --target root//app:app
./buck2 bxl prepare -- --target root//app:app --file main.cc
./buck2 bxl impact -- --target root//app:app
./buck2 bxl explain -m release -- --target root//app:app
./buck2 bxl syntax -- --target root//app:app --deps true
./buck2 bxl fmt -- --target root//app:app
./buck2 bxl lint -- --target root//app:app
./buck2 bxl check -- --target root//app:app --deps true
```

Use `--source-only true` for editors that build their own module files.
The optional `cppdev` executable has its own command-line syntax. In a
workspace that exposes the BXL cell directly, the corresponding query is

```sh
./buck2 bxl cpp_devtools//ide.bxl:compdb -- --target root//app:app --source-only true
```

### Tool requirements

| Operation | Tools selected by the query |
| --- | --- |
| Format sources | Python bootstrap and the registered module toolchain's `clang-format`, or `clang-format` on `PATH` when that toolchain is absent |
| Run lint or the combined checks | A Clang configuration and `toolchains//:modules` for `clang-tidy` and header dependency validation |
| Export module commands | The configured module rules and the standard library query from `toolchains//:modules` |
| Check syntax | The target's native Clang `[check]` subtarget |

An ordinary C++ workspace can run `fmt` and
`cppdev fix --kind fmt --apply //app:app` with just the C++ and Python
bootstrap toolchains. Registering `toolchains//:modules` selects its
formatter for the whole workspace, including ordinary libraries in a
mixed project. A broken registration surfaces as a toolchain error.

### Use standalone rules_cppm with upstream Buck2

Buck2 identifies a provider by its defining file and name. The module
rules, `toolchains//:modules` registration and developer queries must
use the same provider definitions. If a query finds a different
`ModuleCompilationInfo`, it reports the target and defining file.
Falling back to an ordinary compile command would omit standard library
entries and retain BMI arguments in a source-only database.

For a project using [standalone rules_cppm](https://github.com/buckmod/rules_cppm),
make both cells visible in the workspace and let `cpp_devtools` load
`@rules_cppm`. In a local copy of [bindings.bzl](bindings.bzl), change
the two load paths as follows. Keep the imported symbols and aliases.

| Default Prelude binding | Standalone binding |
| --- | --- |
| `@prelude//cxx/modules:providers.bzl` | `@rules_cppm//:providers.bzl` |
| `@prelude//cxx/modules:toolchain.bzl` | `@rules_cppm//:toolchain.bzl` |

Register `module_toolchain` from the same standalone cell. Use full BXL
labels as shown above on upstream Buck2. The short aliases require the
fork. `explain` and `cppdev audit` additionally require the project's
`cxx_rules//explain.bxl:explain` query.

## Enforce checks in CI

```sh
./buck2 mod check -m release
./buck2 bxl ci -m release -- --target root//app:app --deps true
```

Use a Clang configuration. The command invokes `cpp_devtools//check.bxl:ci`.
It builds the selected `[check]`
subtargets and reads the completed formatting and lint reports, including
cache hits. A failed compilation, tool error or finding gives the command
a nonzero exit status. Omit `--deps true` to limit checks to the requested
targets. Use the individual queries below for JSON output.

## Read the results

- [IDE queries](ide.bxl) return a JSON path for the compilation database,
  preparation result or impact report. Pass `--source-only true` to
  `compdb` to omit scan-generated arguments. The database can still
  include standard library module sources. Use `./buck2 bxl cpp_devtools//ide.bxl:sources -- --target root//app:app`
  for module graph manifests. The starter exposes this query by full label.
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

## Test a local checkout

Copy this repository to `local/devtools` under the workspace root. For a
Git or archive dependency, add the following argument to the root
`module(...)` call.

```python
overrides = {"buckmod/cpp_devtools": local("local/devtools")},
```

This reads the local checkout's `.buckconfig.d/modules.lock`. Regenerate it in the producer after editing its manifest. For an exact registry version,
use `overrides = {"buckmod/cpp_devtools": checkout("local/devtools")}` to keep the published
dependency metadata while testing local files. Run `./buck2 mod resolve`
and `./buck2 mod check` after adding or removing either override.

## Module graph and compatibility tests

Each file returned by `ide.bxl:sources` contains `target`, `configuration`
and a `graph` keyed by node label. Read the
`modules` array for all primary names owned by that node. Importers have
an empty array. The singular `module` field is populated only for a single
primary. Each node also lists `sources`, direct `deps` and re-exported
`forward` edges. The query materializes generated sources before returning.

Check out `buck2-cpp-starter` and `rules_cpp_toolchain` alongside
`cpp_devtools`. The [consumer workflow](.github/workflows/consumer.yml)
selects the starter's `main` branch or the revision in `STARTER_TEST_REF`.
It checks out the toolchain commit recorded in that starter's
`.buckconfig.d/modules.lock`. Use the same pair to reproduce CI locally.

With DotSlash, Go, Clang and GCC on PATH, run `go test ./...` and
`python3 -m unittest discover -s tests -v`. Each test creates an isolated
consumer using the starter's launcher and application. Local cells replace
the locked dependencies so the tests exercise edits to both working trees.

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

The command requests `explain.bxl:explain --audit true`. For a pinned
SDK the query reads the selected workspace profile and checks the target triple. The command passes that triple and
the pinned `sdk.abi` JSON to `clangup audit` and returns its exit status.
For an unpinned local toolchain it inspects the ELF file. Use
`--require-baseline` for a deployment check that rejects missing metadata.

Install a version of clangup providing `audit --abi-file` on PATH. On
x86-64 glibc Linux, run `CPPDEV_TEST_CLANGUP=1 go test ./...` to exercise
an accepted ELF file and a deliberate glibc mismatch.
