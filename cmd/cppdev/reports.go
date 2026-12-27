package main

import (
	"encoding/json"
	"fmt"
	"maps"
	"os"
	"slices"
)

type checkReport struct {
	Files   []string `json:"files"`
	Version int      `json:"version"`
	Target  string   `json:"-"`
	Data    struct {
		Status string `json:"status"`
	} `json:"data"`
	Findings []finding `json:"findings"`
}

type finding struct {
	Formatted *string           `json:"formatted"`
	Fixes     string            `json:"fixes"`
	Digests   map[string]string `json:"digests"`
	Source    string            `json:"source"`
	Kind      string            `json:"kind"`
	Message   string            `json:"message"`
	Diff      string            `json:"diff"`
}

func readReport(path string) (checkReport, error) {
	var report checkReport
	raw, err := os.ReadFile(path)
	if err != nil {
		return report, err
	}
	if err := json.Unmarshal(raw, &report); err != nil {
		return report, fmt.Errorf("reading %s: %w", path, err)
	}
	status := "success"
	if len(report.Findings) > 0 {
		status = "failure"
	}
	if report.Version != 1 || report.Data.Status != status {
		return report, fmt.Errorf("invalid check report %s", path)
	}
	for _, f := range report.Findings {
		if f.Source == "" || f.Message == "" || (f.Kind != "fmt" && f.Kind != "lint") {
			return report, fmt.Errorf("invalid finding in %s", path)
		}
	}
	return report, nil
}

func (q query) reports(kind string) ([]checkReport, error) {
	var paths map[string]string
	if err := q.run("check.bxl:"+kind, &paths); err != nil {
		return nil, err
	}
	var reports []checkReport
	for _, target := range slices.Sorted(maps.Keys(paths)) {
		r, err := readReport(paths[target])
		if err != nil {
			return nil, err
		}
		for _, f := range r.Findings {
			fmt.Fprintln(os.Stdout, target, f.Message)
			fmt.Fprint(os.Stdout, f.Diff, f.Fixes)
		}
		reports = append(reports, r)
	}
	return reports, nil
}

func (q query) fix(kind string, apply bool) error {
	root, err := os.Getwd()
	if err != nil {
		return err
	}
	kinds := []string{kind}
	if kind == "all" {
		kinds = []string{"lint", "fmt"}
	} else if kind != "fmt" && kind != "lint" {
		return fmt.Errorf("choose fmt, lint or all")
	}
	for _, phase := range kinds {
		reports, err := q.reports(phase)
		if err != nil {
			return err
		}
		if _, err := applyFixes(root, phase, reports, apply); err != nil {
			return err
		}
	}
	if !apply {
		return nil
	}
	reports, err := q.reports(kind)
	if err != nil {
		return err
	}
	for _, r := range reports {
		if r.Data.Status != "success" {
			return findings
		}
	}
	return nil
}
