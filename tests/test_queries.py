"""Check the working rule cell in a separate consumer on a persistent daemon."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SOURCES = REPO.parent
CELLS = """[cells]
root = .
prelude = prelude
toolchains = buck/toolchains
none = none
cpp_devtools = local/cpp_devtools
rules_cpp_toolchain = local/rules_cpp_toolchain

[external_cells]
prelude = bundled

[buck2]
strict_cell_mappings = true

[cell_mappings]
root = cpp_devtools,prelude,cxx_rules=rules_cpp_toolchain,toolchains
toolchains = prelude,root
cpp_devtools = prelude,toolchains
rules_cpp_toolchain = prelude,toolchains
prelude = toolchains,config=prelude,ovr_config=prelude,fbcode=none,fbcode_macros=none,fbsource=none,buck=none
"""


class Queries(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "consumer"
        shutil.copytree(
            SOURCES / "buck2-cpp-starter",
            self.root,
            ignore=shutil.ignore_patterns(
                ".git",
                ".github",
                ".buckconfig.local",
                ".buckconfig.d",
                ".buckmod",
                "buck-out",
                "compile_commands.json",
                "copier.yml",
                "*.jinja",
            ),
        )
        for name in ("rules_cpp_toolchain",):
            shutil.copytree(
                SOURCES / name,
                self.root / "local" / name,
                ignore=shutil.ignore_patterns(
                    ".git",
                    "buck-out",
                    "__pycache__",
                    ".buckconfig.local",
                    ".ruff_cache",
                ),
            )
        shutil.copytree(
            REPO,
            self.root / "local/cpp_devtools",
            ignore=shutil.ignore_patterns(".git", "buck-out", "__pycache__"),
        )
        if os.getenv("BUCK2"):
            (self.root / "buck2").write_text('#!/bin/sh\nexec "$BUCK2" "$@"\n')
        config = self.root / ".buckconfig"
        config.write_text(
            CELLS + "\n[build]" + config.read_text().split("[build]", 1)[1]
        )
        self.addCleanup(self.buck, "kill", check=False)

    def buck(self, *args, check=True):
        result = subprocess.run(
            ["./buck2", *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        if check:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def query(self, name, *options, target="root//app:app", flags=()):
        cell = "cxx_rules" if name == "explain.bxl:explain" else "cpp_devtools"
        result = self.buck(
            "bxl", cell + "//" + name, *flags, "--", "--target", target, *options
        )
        return json.loads(result.stdout)

    def check_report(self, kind, success):
        (path,) = self.query("check.bxl:" + kind).values()
        report = json.loads((self.root / path).read_text())
        self.assertEqual(set(report), {"data", "files", "findings"})
        self.assertEqual(
            report["data"]["status"], "success" if success else "failure", report
        )
        return report

    def test_alias(self):
        explicit = self.query("check.bxl:fmt")
        self.assertEqual(
            json.loads(
                self.buck("bxl", "fmt", "--", "--target", "root//app:app").stdout
            ),
            explicit,
        )

    def test_foreign_module_provider(self):
        # Preserve the actual module compilation database, but publish the
        # module provider from a different file, as a second rule cell would.
        (self.root / "app/foreign.bzl").write_text("""
load("@prelude//cxx:comp_db.bzl", "CxxCompilationDbInfo")

ModuleCompilationInfo = provider(fields = {})

def _impl(ctx):
    return [DefaultInfo(), ctx.attrs.dep[CxxCompilationDbInfo], ModuleCompilationInfo()]

foreign = rule(impl = _impl, attrs = {"dep": attrs.dep()})
""")
        build = self.root / "app/BUCK"
        build.write_text(
            'load(":foreign.bzl", "foreign")\n'
            + build.read_text()
            + '\nforeign(name = "foreign", dep = ":app")\n'
        )
        for entry, *args in [
            ("ide.bxl:compdb",),
            ("ide.bxl:compdb", "--source-only", "true"),
            ("ide.bxl:prepare", "--file", "main.cc"),
            ("ide.bxl:impact",),
            ("ide.bxl:sources",),
            ("check.bxl:fmt",),
            ("check.bxl:lint",),
        ]:
            with self.subTest(entry=entry, args=args):
                result = self.buck(
                    "bxl",
                    "cpp_devtools//" + entry,
                    "--",
                    "--target",
                    "root//app:foreign",
                    *args,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("app:foreign", result.stderr)
                self.assertIn("ModuleCompilationInfo", result.stderr)
                self.assertIn("foreign.bzl", result.stderr)
                self.assertIn("bindings.bzl", result.stderr)

    def test_plain_cpp_without_module_toolchain(self):
        (self.root / "buck/toolchains/TOOLCHAINS").write_text("""
load("@prelude//toolchains:cxx.bzl", "system_cxx_toolchain")
load("@prelude//toolchains:python.bzl", "system_python_bootstrap_toolchain")

system_python_bootstrap_toolchain(name = "python_bootstrap", visibility = ["PUBLIC"])
system_cxx_toolchain(name = "cxx", compiler_type = "clang", compiler = "clang",
                     cxx_compiler = "clang++", visibility = ["PUBLIC"])
""")
        (self.root / "app/BUCK").write_text(
            'cxx_library(name = "app", srcs = ["main.cc"])\n'
        )
        src = self.root / "app/main.cc"
        src.write_text("int   plain(){return 1;}\n")
        self.check_report("fmt", False)
        self.cppdev("fix", "--kind", "fmt", "--apply", "//app:app")
        self.assertEqual(src.read_text(), "int plain() { return 1; }\n")
        self.check_report("fmt", True)
        path = self.query("ide.bxl:compdb")["path"]
        (row,) = json.loads((self.root / path).read_text())
        self.assertTrue(row["file"].endswith("main.cc"))

        # Registering the workspace's formatter should also affect the same
        # ordinary library when queried by itself on a warm daemon.
        formatter = self.root / "llvm/bin/clang-format"
        formatter.parent.mkdir(parents=True)
        formatter.write_text("#!/bin/sh\nsed 's/plain/formatted/'\n")
        formatter.chmod(0o755)
        tools = self.root / "buck/toolchains/TOOLCHAINS"
        registration = (
            'load("@prelude//cxx/modules:toolchain.bzl", "module_toolchain")\n'
            + tools.read_text()
            + '\nmodule_toolchain(name = "modules", prefix = {}, visibility = ["PUBLIC"])\n'
        )
        tools.write_text(registration.format(json.dumps(str(formatter.parents[1]))))
        report = self.check_report("fmt", False)
        self.assertIn("int formatted()", report["findings"][0]["diff"])
        tools.write_text(registration.format("None"))
        result = self.buck("bxl", "fmt", "--", "--target", "root//app:app", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("toolchains//:modules", result.stderr)

    def test_discovery(self):
        fmt = self.root / ".clang-format"
        style = fmt.read_text()
        self.check_report("fmt", True)
        fmt.write_text(style + "AllowShortFunctionsOnASingleLine: None\n")
        self.check_report("fmt", False)
        local = self.root / "app/_clang-format"
        local.write_text(style)
        self.check_report("fmt", True)
        local.unlink()
        self.check_report("fmt", False)
        ignore = self.root / ".clang-format-ignore"
        ignore.write_text("app/main.cc\n")
        self.check_report("fmt", True)
        ignore.unlink()
        self.check_report("all", False)
        fmt.write_text(style)
        self.check_report("all", True)
        lint = self.root / "app/.clang-tidy"
        lint.write_text("Checks: '-*,readability-magic-numbers'\n")
        self.check_report("lint", False)
        self.check_report("all", False)
        lint.unlink()
        self.check_report("all", True)

    def test_generated_units_and_reuse(self):
        (self.root / "app/BUCK").write_text("""
genrule(name="gen", out="generated.cc", cmd="echo 'int   g;' > $OUT")
cxx_library(name="app", srcs=["plain.cc", ":gen"])
""")
        (self.root / "app/plain.cc").write_text("int plain() { return 1; }\n")
        report = self.check_report("all", True)
        self.assertEqual(report["files"], ["app/plain.cc"])
        (self.root / "math/.clang-format").write_text("invalid: true\n")
        self.check_report("all", True)
        self.assertNotIn("cpp_fmt", self.buck("log", "what-ran").stdout)
        (self.root / ".clang-format").write_text(
            "AllowShortFunctionsOnASingleLine: None\n"
        )
        self.check_report("all", False)
        self.assertNotIn("cpp_tidy", self.buck("log", "what-ran").stdout)

    def test_ci(self):
        args = [
            "bxl",
            "cpp_devtools//check.bxl:ci",
            "-m",
            "release",
            "--",
            "--target",
            "root//app:app",
            "--deps",
            "true",
        ]
        self.buck(*args)
        src = self.root / "app/main.cc"
        clean = src.read_text()
        for bad, message in [
            (clean.replace("main()", "main( )"), "needs formatting"),
            (clean.replace("-7", '"1"'), "square"),
        ]:
            src.write_text(bad)
            for _ in range(2):
                result = self.buck(*args, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertIn("main.cc", result.stderr)
        self.assertTrue(self.query("syntax.bxl:check"))
        src.write_text(clean)
        (self.root / "app/.clang-tidy").write_text(
            "Checks: '-*,readability-magic-numbers'\n"
        )
        result = self.buck(*args, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("readability-magic-numbers", result.stderr)
        (self.root / "app/.clang-format").write_text("InvalidSetting: true\n")
        self.assertNotEqual(self.buck(*args, check=False).returncode, 0)

    def test_manifest(self):
        shutil.copytree(REPO / "tests/network", self.root / "network")
        for target, names in [
            ("root//network:client", ["net", "net.http"]),
            ("root//app:app", ["math"]),
        ]:
            (path,) = self.query("ide.bxl:sources", target=target)
            manifest = json.loads((self.root / path).read_text())
            self.assertEqual(set(manifest), {"target", "configuration", "graph"})
            graph = manifest["graph"]
            (importer,) = [node for node in graph.values() if not node["modules"]]
            self.assertEqual(len(importer["deps"]), 1)
            provider = graph[importer["deps"][0]]
            self.assertEqual(provider["modules"], names)
            self.assertEqual(provider["forward"], [])
            self.assertNotIn("cpp_compile", self.buck("log", "what-ran").stdout)

    def test_editors(self):
        (self.root / "app/plain.cc").write_text("int plain() { return 1; }\n")
        build = self.root / "app/BUCK"
        build.write_text(
            build.read_text().replace('"//math:math"', '"//math:math", ":plain"')
            + '\ncxx_library(name="plain", srcs=["plain.cc"])\n'
        )
        for compiler in ("clang", "gcc"):
            flags = ("-c", "cxx.compiler=" + compiler)

            def data(name, *args, flags=flags):
                path = self.query("ide.bxl:" + name, *args, flags=flags)["path"]
                return json.loads((self.root / path).read_text())

            for mode in ("true", "false"):
                db = data("compdb", "--source-only", mode)
                self.assertTrue(
                    {"plain.cc", "main.cc", "math.cppm"}
                    <= {Path(row["file"]).name for row in db}
                )
                if mode == "true":
                    self.assertNotIn("-fmodule-file=", str(db))
            (row,) = data("prepare", "--file", "main.cc")
            self.assertTrue(row["file"].endswith("main.cc"))
            self.assertIn("math", data("impact")["importers"])
            runtime = self.query("explain.bxl:explain", flags=flags)["runtime"]
            self.assertIn("strategy", runtime)

    def test_standard_module_queries(self):
        (self.root / "app/main.cc").write_text(
            "import std;\nimport std.compat;\nimport math;\nint main() {return std::abs(square(7)) != 49;}\n"
        )
        for compiler, ext in (("clang", ".cppm"), ("gcc", ".cc")):
            for source_only in ("true", "false"):
                path = self.query(
                    "ide.bxl:compdb",
                    "--source-only",
                    source_only,
                    flags=("-c", "cxx.compiler=" + compiler),
                )["path"]
                db = json.loads((self.root / path).read_text())
                names = {Path(row["file"]).name for row in db}
                self.assertTrue({"std" + ext, "std.compat" + ext} <= names, names)
                if source_only == "true":
                    self.assertNotIn("-fmodule-file=", str(db))
                    self.assertNotIn("-fmodule-mapper=", str(db))
                    for row in db:
                        self.assertFalse(
                            any(a.startswith("@") for a in row["arguments"]), row
                        )

            prepared = self.query(
                "ide.bxl:prepare",
                "--file",
                "main.cc",
                flags=("-c", "cxx.compiler=" + compiler),
            )
            (row,) = json.loads((self.root / prepared["path"]).read_text())
            self.assertTrue(row["file"].endswith("main.cc"))

    def cppdev(self, *args, ok=True):
        tool = self.root.parent / "cppdev"
        if not tool.is_file():
            subprocess.run(
                ["go", "build", "-o", tool, "./cmd/cppdev"], cwd=REPO, check=True
            )
        proc = subprocess.run(
            [tool, *args], cwd=self.root, text=True, capture_output=True, check=False
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stdout + proc.stderr)
        return proc

    def test_structure(self):
        shutil.copytree(REPO / "tests/network", self.root / "network")
        self.cppdev("modules", "-m", "release", "//network:client", "//app:app")
        (self.root / "network/net.cppm").write_text(
            "export module net;\nimport absent;\n"
        )
        (self.root / "math/math.cppm").write_text("export module wrong;\n")
        result = self.cppdev("modules", "//network:client", "//app:app", ok=False)
        findings = json.loads(result.stdout)["findings"]
        self.assertTrue(
            {
                "missing-provider",
                "unexported-interface-partition",
                "unexpected-module",
                "missing-interface",
            }
            <= {f["code"] for f in findings},
            findings,
        )
        self.assertTrue(
            any(f["file"] == "network/net.cppm" and f["line"] == 2 for f in findings)
        )

    def test_fix(self):
        path = self.root / "app/main.cc"
        (self.root / "app/.clang-tidy").write_text(
            "Checks: '-*,modernize-use-nullptr'\n"
        )
        src = "int   main(){int *ptr = 0;return ptr != nullptr;}\n"
        path.write_text(src)
        self.assertIn("nullptr", self.cppdev("fix", "//app:app").stdout)
        self.assertEqual(path.read_text(), src)
        self.cppdev("fix", "--apply", "//app:app")
        self.assertIn("int *ptr = nullptr;", path.read_text())
        self.check_report("all", True)
        (self.root / ".clang-format-ignore").write_text("app/main.cc\n")
        path.write_text(src)
        self.cppdev("fix", "--kind", "fmt", "--apply", "//app:app")
        self.assertEqual(path.read_text(), src)

    def test_database(self):
        path = self.root / "compile_commands.json"
        path.write_text("mine")
        self.cppdev("compdb", "//app:app", ok=False)
        self.assertEqual(path.read_text(), "mine")
        self.cppdev("compdb", "--replace", "//app:app")
        self.assertIn("-fmodule-file=", path.read_text())
        self.cppdev(
            "compdb", "--replace", "--source-only", "-m", "release", "//app:app"
        )
        release = path.read_text()
        self.assertNotIn("-fmodule-file=", release)
        self.cppdev("compdb", "--replace", "//app:missing", ok=False)
        self.assertEqual(path.read_text(), release)

    def test_audit_policy(self):
        result = self.cppdev("audit", "--require-baseline", "//app:app", ok=False)
        self.assertIn("no locked sysroot ABI", result.stderr)
