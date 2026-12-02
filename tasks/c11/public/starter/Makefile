OUT ?= build
.PHONY: build test
build:
	sh build.sh "$(OUT)"
test: build
	python3 tests/check_examples.py "$(OUT)/solve" instances/dev
	python3 tests/check_contracts.py

.PHONY: rust check-rust
rust:
	ORBIT_LANGUAGE=rust sh build.sh build-rust
check-rust: build rust
	python3 tests/check_languages.py "$(OUT)/solve" build-rust/solve build-rust/inspect
