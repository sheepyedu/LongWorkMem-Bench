#include "Vcarrier.h"
#include "verilated.h"
#if VM_TRACE
#include "verilated_vcd_c.h"
#endif

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <system_error>

int main(int argc, char** argv) {
    try {
        VerilatedContext context;
        context.threads(1);
        context.commandArgs(argc, argv);
#if VM_TRACE
        context.traceEverOn(true);
#endif
        Vcarrier carrier{&context};
#if VM_TRACE
        VerilatedVcdC wave;
        const std::string window_file = context.commandArgsPlusMatch("window_vcd=");
        const bool windowed = !window_file.empty();
        std::uint64_t start = 0;
        std::uint64_t end = 0;
        if (windowed) {
            const char* const start_arg = context.commandArgsPlusMatch("vcd_start_ps=");
            if (start_arg[0] != '\0') {
                start = std::strtoull(start_arg + std::strlen("+vcd_start_ps="), nullptr, 10);
            }
            const char* const end_arg = context.commandArgsPlusMatch("vcd_end_ps=");
            if (end_arg[0] != '\0') {
                end = std::strtoull(end_arg + std::strlen("+vcd_end_ps="), nullptr, 10);
            }
            carrier.trace(&wave, 99);
        }
#endif
        while (!context.gotFinish()) {
            carrier.eval();
#if VM_TRACE
            if (windowed && context.time() >= start && context.time() <= end) {
                if (!wave.isOpen()) {
                    wave.open(window_file.c_str() + std::strlen("+window_vcd="));
                }
                wave.dump(context.time());
            }
            if (wave.isOpen() && context.time() > end) {
                wave.close();
            }
#endif
            if (context.gotFinish() || !carrier.eventsPending()) {
                break;
            }
            context.time(carrier.nextTimeSlot());
        }
        carrier.final();
    } catch (const std::system_error& error) {
        std::fprintf(stderr, "C14_RUNTIME_ERROR: %s\n", error.what());
        return 125;
    }
    return 0;
}
