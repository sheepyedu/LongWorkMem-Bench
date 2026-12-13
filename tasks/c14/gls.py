"""Generate two-state models of the locked Sky130 UDPs used by mapped GLS."""

import re

from .common import ContractError, sha_file


# The original UDP files are kept intact for the independent four-state check.
# These bodies reproduce their binary truth tables for a driven test carrier.
FUNCTIONS = {
    "dff$P": "module {name}(output reg Q, input D, CLK); "
             "always @(posedge CLK) Q <= D; endmodule",
    "dff$PR": "module {name}(output reg Q, input D, CLK, RESET); "
              "always @(posedge CLK or posedge RESET) Q <= RESET ? 1'b0 : D; endmodule",
    "dff$PS": "module {name}(output reg Q, input D, CLK, SET); "
              "always @(posedge CLK or posedge SET) Q <= SET ? 1'b1 : D; endmodule",
    "mux_2to1": "module {name}(output X, input A0, A1, S); assign X = S ? A1 : A0; endmodule",
    "mux_2to1_N": "module {name}(output Y, input A0, A1, S); assign Y = ~(S ? A1 : A0); endmodule",
}


def functional_library(pdk, output):
    original = pdk / "verilog" / "sky130_fd_sc_hd.v"
    raw_udp = pdk / "verilog" / "primitives.v"
    library = output / "sky130_functional.v"
    udp = output / "sky130_primitives.v"
    selected = re.sub(r"(?m)^([ \t]*`endif)[ \t]+"
                      r"(SKY130_FD_SC_HD__LPFLOW_BLEEDER_FUNCTIONAL_V)[ \t]*$",
                      r"\1 // \2", original.read_text())
    library.write_text(selected)
    model = raw_udp.read_text()
    for kind, body in FUNCTIONS.items():
        name = "sky130_fd_sc_hd__udp_" + kind
        model, count = re.subn(r"\bprimitive\s+" + re.escape(name) + r"(?=\s*\()[\s\S]*?\bendprimitive\b",
                               body.format(name=name), model)
        if count != 1:
            raise ContractError("pdk", f"Unexpected Sky130 UDP inventory for {name}")
    udp.write_text(model)
    (output / "functional-models.sha256").write_text(
        "\n".join(f"{sha_file(file)}  {file.name}" for file in (original, raw_udp, library, udp)) + "\n")
    return [udp, library]
