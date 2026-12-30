load(":tools.bzl", "check_driver", "developer_tools")

check_driver(name = "driver", driver = "checks.py", default_target_platform = "prelude//platforms:default")
developer_tools(name = "tools", driver = ":driver", default_target_platform = "prelude//platforms:default")
