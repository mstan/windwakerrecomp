# SPDX-License-Identifier: MIT
"""Statically lower valid system instructions delegated by the donor emitter.

Opcode decoding happens during source preparation. Emitted C calls the same
typed primitives as gcnllr's LLE executor, with no runtime instruction decoder.
Cycle charges follow its backend/ppc_cycles.c model.
"""
import re

CALL=re.compile(r"ppc_fallback_instruction\((ctx|cpu), 0x([0-9A-Fa-f]+)u, 0x([0-9A-Fa-f]+)u\);")


def emit(raw: int, cia: int, context="ctx") -> str:
    op,xo=raw>>26,(raw>>1)&1023
    reg=(raw>>21)&31
    spr=((raw>>16)&31)|((raw>>6)&0x3e0)
    ra,rb=(raw>>16)&31,(raw>>11)&31
    ea=(f"{context}->gpr[{ra}]" if ra else "0u")+f" + {context}->gpr[{rb}]"
    if op==31 and xo==339:
        operation=f"{context}->gpr[{reg}] = ppc_mfspr({context}, {spr}u, 0x{cia:08X}u);"
        cycles=1
    elif op==31 and xo==467:
        operation=f"ppc_mtspr({context}, {spr}u, {context}->gpr[{reg}], 0x{cia:08X}u);"
        cycles=2
    elif op==31 and xo==982:
        operation=f"ppc_icbi({context}, {ea});"
        cycles=4
    elif op==31 and xo in (54,86,470):
        # The maintained flat-memory LLE has no modeled data-cache effect.
        operation=f"(void){context};"
        cycles=5
    else:
        raise ValueError(f"Native lowering required for opcode {raw:08X} at {cia:08X} (op={op}, xo={xo})")
    return ("{ /* AOT system instruction; no interpreter fallback. */\n"
            "        gcn_donor_refund();\n"
            f"        gcn_donor_timing.downcount -= {cycles};\n"
            f"        {operation}\n"
            f"        if (!{context}->exception) {context}->pc = 0x{cia+4:08X}u;\n"
            "    }")


def lower(source: str) -> tuple[str,int]:
    def replacement(match):
        return emit(int(match[2],16),int(match[3],16),match[1])
    result,count=CALL.subn(replacement,source)
    if "ppc_fallback_instruction(" in result:
        raise ValueError("Unresolved native instruction fallback remains in generated source")
    return result,count
