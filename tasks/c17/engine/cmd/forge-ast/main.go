// forge-ast audits only candidate-owned Go files. The verifier installs its
// read-only protocol, framing adapter and pinned dependencies itself.
package main

import (
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
)

func approved(path string) bool {
	std := []string{"bufio", "bytes", "cmp", "container/heap", "context", "crypto/sha256",
		"encoding/base64", "encoding/binary", "encoding/hex", "encoding/json", "errors", "fmt",
		"hash", "hash/crc32", "hash/fnv", "io", "iter", "maps", "math", "math/bits", "math/rand",
		"math/rand/v2", "runtime", "slices", "sort", "strconv", "strings", "sync", "sync/atomic", "testing",
		"unicode", "unicode/utf8"}
	if slices.Contains(std, path) {
		return true
	}
	for _, prefix := range []string{"faultforge/node", "faultforge/store", "faultforge/wal", "faultforge/simenv",
		"faultforge/pkg", "go.etcd.io/raft/v3"} {
		if path == prefix || strings.HasPrefix(path, prefix+"/") {
			return true
		}
	}
	return false
}

func wellKnownStatic(value ast.Expr) bool {
	call, ok := value.(*ast.CallExpr)
	if !ok {
		return false
	}
	selector, ok := call.Fun.(*ast.SelectorExpr)
	if !ok {
		return false
	}
	packageName, ok := selector.X.(*ast.Ident)
	if !ok {
		return false
	}
	return (packageName.Name == "errors" && selector.Sel.Name == "New") ||
		(packageName.Name == "crc32" && selector.Sel.Name == "MakeTable")
}

func audit(path string) error {
	set := token.NewFileSet()
	file, err := parser.ParseFile(set, path, nil, parser.ParseComments)
	if err != nil {
		return err
	}
	for _, item := range file.Imports {
		name, _ := strconv.Unquote(item.Path.Value)
		if !approved(name) {
			return fmt.Errorf("restricted import %s in %s", name, filepath.Base(path))
		}
	}
	for _, block := range file.Comments {
		for _, comment := range block.List {
			if strings.HasPrefix(comment.Text, "//go:") && !strings.HasPrefix(comment.Text, "//go:build ") &&
				!strings.HasPrefix(comment.Text, "//go:noinline") {
				return fmt.Errorf("restricted compiler directive in %s", filepath.Base(path))
			}
		}
	}
	for _, item := range file.Decls {
		decl, isDeclaration := item.(*ast.GenDecl)
		if !isDeclaration || decl.Tok != token.VAR {
			continue
		}
		for _, group := range decl.Specs {
			value := group.(*ast.ValueSpec)
			if len(value.Names) != len(value.Values) {
				return fmt.Errorf("mutable package-level storage in %s", filepath.Base(path))
			}
			for _, initialized := range value.Values {
				if !wellKnownStatic(initialized) {
					return fmt.Errorf("mutable package-level storage in %s", filepath.Base(path))
				}
			}
		}
	}
	return nil
}

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "supply the captured source directory")
		os.Exit(3)
	}
	for _, part := range []string{"node", "wal", "store", "pkg"} {
		path := filepath.Join(os.Args[1], part)
		if _, err := os.Stat(path); os.IsNotExist(err) && part == "pkg" {
			continue
		}
		err := filepath.WalkDir(path, func(path string, entry fs.DirEntry, err error) error {
			if err != nil {
				return err
			}
			if !entry.IsDir() && filepath.Ext(path) == ".go" {
				return audit(path)
			}
			return nil
		})
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(2)
		}
	}
}
