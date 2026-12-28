// Command cppdev runs explicit workspace operations on Buck2 query results.
package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"os"
	"os/exec"
	"strings"

	"github.com/buckmod/cpp_devtools/internal/cxxmodules"
)

type query struct {
	flags   []string
	targets []string
}

func (q query) run(name string, result any, options ...string) error {
	cell := "cpp_devtools"
	if name == "explain.bxl:explain" {
		cell = "cxx_rules"
	}
	args := append([]string{"bxl", cell + "//" + name}, q.flags...)
	args = append(args, "--")
	for _, target := range q.targets {
		if strings.HasPrefix(target, "//") {
			target = "root" + target
		}
		kind := "--target"
		if name == "ide.bxl:sources" && (strings.HasSuffix(target, "/...") || strings.HasSuffix(target, ":")) {
			kind = "--pattern"
		}
		args = append(args, kind, target)
	}
	cmd := exec.Command("./buck2", append(args, options...)...)
	cmd.Stderr = os.Stderr
	data, err := cmd.Output()
	if err != nil {
		return err
	}
	return json.Unmarshal(data, result)
}

var findings = errors.New("checks failed")

func run(args []string) error {
	if len(args) < 2 {
		return errors.New("usage: cppdev <modules|fix|compdb|audit> [options] //package:target ...")
	}
	var q query
	flags := flag.NewFlagSet(args[1], flag.ContinueOnError)
	flags.Func("m", "Buck2 modifier (repeatable)", func(value string) error { q.flags = append(q.flags, "-m", value); return nil })
	var execute func() error
	switch args[1] {
	case "compdb":
		replace := flags.Bool("replace", false, "replace an existing compilation database")
		source := flags.Bool("source-only", false, "omit build-generated module arguments")
		execute = func() error { return q.compdb(*source, *replace) }
	case "audit":
		require := flags.Bool("require-baseline", false, "fail if the selected profile has no locked ABI")
		execute = func() error { return q.audit(*require) }
	case "fix":
		kind := flags.String("kind", "all", "fmt, lint or all")
		apply := flags.Bool("apply", false, "apply the fixes and check again")
		execute = func() error { return q.fix(*kind, *apply) }
	case "modules":
		strict := flags.Bool("strict-names", false, "check path-based naming")
		execute = func() error {
			var paths []string
			if err := q.run("ide.bxl:sources", &paths); err != nil {
				return err
			}
			root, err := os.Getwd()
			if err != nil {
				return err
			}
			report, err := checkManifests(paths, root, cxxmodules.Options{StrictNames: *strict})
			if err != nil {
				return err
			}
			if err := json.NewEncoder(os.Stdout).Encode(report); err != nil {
				return err
			}
			if report.HasErrors() {
				return findings
			}
			return nil
		}
	default:
		return fmt.Errorf("unknown command %s", args[1])
	}
	if err := flags.Parse(args[2:]); err != nil {
		return err
	}
	q.targets = flags.Args()
	if len(q.targets) == 0 {
		return errors.New("select at least one configured target")
	}
	return execute()
}

func main() {
	if err := run(os.Args); err != nil {
		fmt.Fprintln(os.Stderr, err)
		var exit *exec.ExitError
		if errors.As(err, &exit) {
			os.Exit(exit.ExitCode())
		}
		os.Exit(1)
	}
}
