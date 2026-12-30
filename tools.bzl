"""Run the check driver with the workspace's execution-platform Python."""

load("@prelude//decls:toolchains_common.bzl", "toolchains_common")
load("@prelude//python_bootstrap:toolchain.bzl", "PythonBootstrapToolchainInfo")
load(":bindings.bzl", "ModuleTools", "module_tools_dep")

def _driver(ctx):
    python = ctx.attrs._python[PythonBootstrapToolchainInfo].interpreter
    return [DefaultInfo(), RunInfo(args = cmd_args(python, "-B", ctx.attrs.driver))]

check_driver = rule(
    impl = _driver,
    attrs = {
        "_python": toolchains_common.python_bootstrap(),
        "driver": attrs.source(),
    },
)

def _tools(ctx):
    return [DefaultInfo(), ctx.attrs.driver[RunInfo], ctx.attrs.tools[ModuleTools]]

developer_tools = rule(
    impl = _tools,
    attrs = {
        "driver": attrs.dep(providers = [RunInfo]),
        "tools": module_tools_dep(),
    },
)
