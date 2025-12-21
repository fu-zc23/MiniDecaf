import random

from backend.dataflow.basicblock import BasicBlock, BlockKind
from backend.dataflow.cfg import CFG
from backend.dataflow.loc import Loc
from backend.reg.regalloc import RegAlloc
from backend.riscv.riscvasmemitter import RiscvAsmEmitter
from backend.riscv.riscvasmemitter import RiscvSubroutineEmitter
from backend.subroutineinfo import SubroutineInfo
from utils.riscv import Riscv
from utils.tac.reg import Reg
from utils.tac.temp import Temp

"""
BruteRegAlloc: one kind of RegAlloc

bindings: map from temp.index to Reg

we don't need to take care of GlobalTemp here
because we can remove all the GlobalTemp in selectInstr process

1. accept：根据每个函数的 CFG 进行寄存器分配，寄存器分配结束后生成相应汇编代码
2. bind：将一个 Temp 与寄存器绑定
3. unbind：将一个 Temp 与相应寄存器解绑定
4. localAlloc：根据数据流对一个 BasicBlock 内的指令进行寄存器分配
5. allocForLoc：每一条指令进行寄存器分配
6. allocRegFor：根据数据流决定为当前 Temp 分配哪一个寄存器
"""

class BruteRegAlloc(RegAlloc):
    def __init__(self, emitter: RiscvAsmEmitter) -> None:
        super().__init__(emitter)
        self.bindings = {}
        for reg in emitter.allocatableRegs:
            reg.used = False

    def accept(self, graph: CFG, info: SubroutineInfo) -> None:
        subEmitter = RiscvSubroutineEmitter(self.emitter, info)
        for bb in graph.iterator():
            # you need to think more here
            # maybe we don't need to alloc regs for all the basic blocks
            if bb.id in graph.reachable:
                if bb.label is not None:
                    subEmitter.emitLabel(bb.label)
                self.localAlloc(bb, subEmitter)
        subEmitter.emitFunc()

    def bind(self, temp: Temp, reg: Reg):
        reg.used = True
        self.bindings[temp.index] = reg
        reg.occupied = True
        reg.temp = temp

    def unbind(self, temp: Temp):
        if temp.index in self.bindings:
            self.bindings[temp.index].occupied = False
            self.bindings.pop(temp.index)

    def localAlloc(self, bb: BasicBlock, subEmitter: RiscvSubroutineEmitter):
        for reg in self.emitter.allocatableRegs:
            reg.occupied = False

        # in step9, you may need to think about how to store callersave regs here
        for loc in bb.allSeq():
            subEmitter.emitComment(str(loc.instr))

            if isinstance(loc.instr, Riscv.Call):
                self.allocForCall(loc, subEmitter)
            else:
                self.allocForLoc(loc, subEmitter)

        for tempindex in bb.liveOut:
            if tempindex in self.bindings:
                subEmitter.emitStoreToStack(self.bindings.get(tempindex))

        if (not bb.isEmpty()) and (bb.kind is not BlockKind.CONTINUOUS):
            self.allocForLoc(bb.locs[len(bb.locs) - 1], subEmitter)
        
        self.bindings.clear()  

    def allocForCall(self, loc: Loc, subEmitter: RiscvSubroutineEmitter):
        instr = loc.instr
        # 保存 caller-saved 寄存器
        regs_to_save = []
        for tempindex in loc.liveIn:
            if tempindex in self.bindings:
                reg = self.bindings[tempindex]
                temp = reg.temp
                if reg in Riscv.CallerSaved:
                    regs_to_save.append((temp, reg))
                    subEmitter.emitStoreToStack(reg)
                    self.unbind(temp)
        # 加载函数参数到对应寄存器
        for idx, arg_temp in enumerate(instr.args):
            arg_reg = Riscv.ArgRegs[idx]
            if arg_reg.occupied:
                subEmitter.emitStoreToStack(arg_reg)
                self.unbind(arg_reg.temp)
            subEmitter.emitLoadFromStack(arg_reg, arg_temp)
        # 函数调用
        subEmitter.emitAsm(instr)
        # 处理寄存器 a0
        if Riscv.A0.occupied:
            self.unbind(Riscv.A0.temp)
        self.bind(instr.dst, Riscv.A0)
        # 恢复 caller-saved 寄存器（除了 a0）
        for temp, reg in regs_to_save:
            if reg is not Riscv.A0:
                subEmitter.emitLoadFromStack(reg, temp)
                self.bind(temp, reg)

    def allocForLoc(self, loc: Loc, subEmitter: RiscvSubroutineEmitter):
        instr = loc.instr
        srcRegs: list[Reg] = []
        dstRegs: list[Reg] = []

        for i in range(len(instr.srcs)):
            temp = instr.srcs[i]
            if isinstance(temp, Reg):
                srcRegs.append(temp)
            else:
                srcRegs.append(self.allocRegFor(temp, True, loc.liveIn, subEmitter))

        for i in range(len(instr.dsts)):
            temp = instr.dsts[i]
            if isinstance(temp, Reg):
                dstRegs.append(temp)
            else:
                dstRegs.append(self.allocRegFor(temp, False, loc.liveIn, subEmitter))
        instr.fillRegs(dstRegs, srcRegs)
        subEmitter.emitAsm(instr)

    def allocRegFor(
        self, temp: Temp, isRead: bool, live: set[int], subEmitter: RiscvSubroutineEmitter
    ):
        if temp.index in self.bindings:
            return self.bindings[temp.index]

        for reg in self.emitter.allocatableRegs:
            if (not reg.occupied) or (not reg.temp.index in live):
                subEmitter.emitComment(
                    "  allocate {} to {}  (read: {}):".format(
                        str(temp), str(reg), str(isRead)
                    )
                )
                if isRead:
                    subEmitter.emitLoadFromStack(reg, temp)
                if reg.occupied:
                    self.unbind(reg.temp)
                self.bind(temp, reg)
                return reg

        reg = self.emitter.allocatableRegs[
            random.randint(0, len(self.emitter.allocatableRegs) - 1)
        ]
        subEmitter.emitStoreToStack(reg)
        subEmitter.emitComment("  spill {} ({})".format(str(reg), str(reg.temp)))
        self.unbind(reg.temp)
        self.bind(temp, reg)
        subEmitter.emitComment(
            "  allocate {} to {} (read: {})".format(str(temp), str(reg), str(isRead))
        )
        if isRead:
            subEmitter.emitLoadFromStack(reg, temp)
        return reg
