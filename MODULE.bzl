load("@buckmod//:defs.bzl", "module")

manifest = module(
    "cpp_devtools",
    version = "0.1.0",
    deps = {"rules_cppm": "0.9.0"},
    platform = ["prelude", "toolchains"],
    dev_only = True,
)
