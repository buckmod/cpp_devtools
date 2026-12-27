package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"testing"
)

func TestAuditBaseline(t *testing.T) {
	if os.Getenv("CPPDEV_TEST_CLANGUP") == "" {
		t.Skip("set CPPDEV_TEST_CLANGUP with clangup on PATH on x86-64 GNU/Linux")
	}
	s := selection{Artifact: "/usr/bin/true"}
	s.Runtime.Triple = "x86_64-unknown-linux-gnu"
	for _, version := range []string{"2.99", "2.1"} {
		s.ABI = json.RawMessage(fmt.Sprintf(`{"libc":"glibc","libc_version":"%s","linux_uapi":"6.12.1","cpu_isa":"x86-64","interpreter":"/lib64/ld-linux-x86-64.so.2"}`, version))
		err := s.audit(true)
		var e *exec.ExitError
		if version == "2.99" && err != nil {
			t.Fatal(err)
		}
		if version == "2.1" && (!errors.As(err, &e) || e.ExitCode() != 1) {
			t.Fatalf("expected a policy violation, got %v", err)
		}
	}
}
