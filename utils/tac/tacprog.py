from typing import Any, Optional, Union
from frontend.ast.tree import *

from .tacfunc import TACFunc


# A TAC program consists of several TAC functions.
class TACProg:
    def __init__(self, funcs: list[TACFunc], globalVars: Optional[dict[str, Declaration]] = None) -> None:
        self.funcs = funcs
        self.globalVars = globalVars if globalVars is not None else {}

    def printTo(self) -> None:
        for func in self.funcs:
            func.printTo()
