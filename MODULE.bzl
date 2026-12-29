load("@buckmod//:defs.bzl", "module")

manifest = module(
    "cpp_devtools",
    version = "0.1.3",
    deps = {"rules_cppm": "buckmod/rules_cppm@0.9.3"},
    platform = ["prelude", "toolchains"],
    dev_only = True,
)
