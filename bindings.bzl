"""Bind developer queries to the workspace's C++ module rule implementation."""

load(
    "@prelude//cxx/modules:providers.bzl",
    _ModuleCommands = "ModuleCommands",
    _ModuleCompilationInfo = "ModuleCompilationInfo",
)
load(
    "@prelude//cxx/modules:toolchain.bzl",
    _ModuleTools = "ModuleTools",
    _compiler_flags = "compiler_flags",
    _module_tools_dep = "module_tools_dep",
)

ModuleCommands = _ModuleCommands
ModuleCompilationInfo = _ModuleCompilationInfo
ModuleTools = _ModuleTools
compiler_flags = _compiler_flags
module_tools_dep = _module_tools_dep

def has_module_tools(ctx):
    """Check the toolchains package before requesting the optional module toolchain."""
    return any([node.label.name == "modules" for node in ctx.unconfigured_targets("toolchains//:")])

def module_info(result, required = False):
    """Only ordinary C++ targets may fall back to the native compile command."""
    info = result.providers().get(ModuleCompilationInfo)
    if info != None:
        return info

    # Provider identity includes the defining file. A different definition
    # would leave scan response files in source-only editor commands.
    for other in result.providers_info():
        if other.name == "ModuleCompilationInfo":
            fail("{} provides ModuleCompilationInfo from {}. ".format(result.label(), other.path) +
                 "Use the same module rules in the project and cpp_devtools//:bindings.bzl.")
    if required:
        fail("{} does not provide ModuleCompilationInfo".format(result.label()))
    return None
