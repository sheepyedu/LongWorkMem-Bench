PYTHON_CONFIG ?= python3-config
CPPFLAGS += -Iinclude
CFLAGS += -std=c11 -fPIC
all: build/_symcore.so

build:
	mkdir -p $@

build/libsymcore.so: src/core.c include/symcore.h | build
	$(CC) $(CPPFLAGS) $(CFLAGS) -shared -o $@ $<

build/_symcore.so: bindings/module.c build/libsymcore.so | build
	$(CC) $(CPPFLAGS) $(CFLAGS) $(shell $(PYTHON_CONFIG) --includes) -shared -o $@ $< -Lbuild -lsymcore -Wl,-rpath,'$$ORIGIN'
