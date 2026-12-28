load("@buckmod//:defs.bzl", "module")

manifest = module(
    "cpp_devtools",
    version = "0.1.2",
    deps = {"rules_cppm": "0.9.2"},
    platform = ["prelude", "toolchains"],
    dev_only = True,
)
