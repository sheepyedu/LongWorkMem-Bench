# Helios-M3 carrier connection

The carrier provides an immutable word-wide 4 KiB ROM and 64 KiB SRAM in two 32 KiB banks. On the digital block boundary, `sram_word[13]` selects the bank and bits 12:0 select its word. The byte-write strobes denote the committed lanes at a rising edge. The read data is stable for the addressed word independent of the state of other edges. The carrier may assert `sram_wait` to extend a data phase. Both address and strobes then follow the AHB completion contract.

The board supplies the authenticated image bytes and the expected SHA-256 digest at reset. This digest is a trusted carrier input, in digest word order. The ROM hashes the exact byte span described in the image header, including the two veneer words, and confirms the digest before either application entry is executed. The primary hart runs the reset coordinator and the secondary hart initially remains in reset.

The first two words of the approved image serve as the optional recovery veneer. The carrier exposes those words on the read-only patch port. The permanent instruction ROM and its secondary vector still have their original contents. A new image may use different authenticated bytes while preserving the header and veneer ABI. The start routines and portable application linker script under `firmware/app/` show the image entry requirements.

For physical timing the immutable ROM/SRAM are treated as carrier macros at the specified boundary arrival/required times in the frozen SDC. Liberty corner metrics and placed/routed metrics belong to the mapped digital block. Carrier storage size and timing are specified separately by this contract.

In the system window, the straps register implements bits 3:0, the image state and software interrupt registers implement bits 1:0, and each hart's interrupt mask implements bits 7:0. Reserved upper bits read zero. Writes to reserved bits of writable registers have no effect. Both interrupt masks and the software interrupt register reset to zero. The authenticated image sees image state 3 after the ROM releases it.
