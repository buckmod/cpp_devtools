package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"strconv"
)

func (q query) compdb(source, replace bool) error {
	var result struct{ Path string }
	if err := q.run("ide.bxl:compdb", &result, "--source-only", strconv.FormatBool(source)); err != nil {
		return err
	}
	data, err := os.ReadFile(result.Path)
	if err != nil {
		return err
	}
	var rows []struct{ File string }
	if err := json.Unmarshal(data, &rows); err != nil || len(rows) == 0 || rows[0].File == "" {
		return fmt.Errorf("invalid compilation database %s", result.Path)
	}
	const name = "compile_commands.json"
	tmp, err := os.CreateTemp(".", ".compdb-*")
	if err != nil {
		return err
	}
	defer os.Remove(tmp.Name())
	_, err = tmp.Write(data)
	if closeErr := tmp.Close(); err == nil {
		err = closeErr
	}
	if err != nil {
		return err
	}
	if replace {
		return os.Rename(tmp.Name(), name)
	}
	// An exclusive link also protects a file created during the query.
	if err := os.Link(tmp.Name(), name); err != nil {
		return fmt.Errorf("installing %s (use --replace for an existing file): %w", name, err)
	}
	return nil
}

type selection struct {
	Artifact string
	ABI      json.RawMessage
	Runtime  struct{ Triple string }
}

func (q query) audit(require bool) error {
	if len(q.targets) != 1 {
		return fmt.Errorf("audit expects one linked target")
	}
	var selected selection
	if err := q.run("explain.bxl:explain", &selected, "--audit", "true"); err != nil {
		return err
	}
	return selected.audit(require)
}

func (s selection) audit(require bool) error {
	args := []string{"audit"}
	var input *bytes.Reader
	if len(s.ABI) > 0 && string(s.ABI) != "null" {
		if s.Runtime.Triple == "" {
			return fmt.Errorf("missing target triple for ABI baseline")
		}
		args = append(args, "--target", s.Runtime.Triple, "--abi-file", "-")
		input = bytes.NewReader(s.ABI)
	} else {
		if require {
			return fmt.Errorf("selected profile has no locked sysroot ABI")
		}
		fmt.Fprintln(os.Stderr, "Inspecting an ELF file with no locked sysroot baseline")
	}
	cmd := exec.Command("clangup", append(args, "--", s.Artifact)...)
	cmd.Stdout, cmd.Stderr = os.Stdout, os.Stderr
	if input != nil {
		cmd.Stdin = input
	}
	return cmd.Run()
}
