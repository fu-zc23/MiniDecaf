from typing import Optional

from frontend.symbol.symbol import Symbol

from .scope import Scope

class ScopeStack:
    def __init__(self, globalscope: Scope) -> None:
        self.stack = [globalscope]
        self.loopDepth = 0
        self.globalscope = globalscope

    def push(self, scope: Scope) -> None:
        self.stack.append(scope)

    def pop(self) -> Optional[Scope]:
        return self.stack.pop() if self.stack else None
    
    def top(self) -> Optional[Scope]:
        return self.stack[-1] if self.stack else None
    
    def declare(self, symbol: Symbol) -> None:
        self.top().declare(symbol)
    
    def conflict(self, name: str) -> Optional[Symbol]:
        return self.top().lookup(name)

    def lookup(self, name: str) -> Optional[Symbol]:
        for scope in reversed(self.stack):
            symbol = scope.lookup(name)
            if symbol is not None:
                return symbol
        return None
    
    def openLoop(self) -> None:
        self.loopDepth += 1

    def closeLoop(self) -> None:
        self.loopDepth -= 1

    def inLoop(self) -> bool:
        return self.loopDepth > 0