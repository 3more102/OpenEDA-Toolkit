from __future__ import annotations

from dataclasses import dataclass
import re


_TOKEN_RE = re.compile(
    r"\s*(\!|\~|\&\&|\|\||\&|\*|\||\+|\^|\(|\)|'|0|1|[A-Za-z_][A-Za-z0-9_.$\[\]<>:]*)"
)


class ConditionSyntaxError(ValueError):
    pass


@dataclass
class _Parser:
    tokens: list[str]
    values: dict[str, int | bool]
    pos: int = 0

    def peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self) -> str:
        if self.pos >= len(self.tokens):
            raise ConditionSyntaxError("unexpected end of Liberty Boolean expression")
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    @staticmethod
    def _not(value: bool | None) -> bool | None:
        return None if value is None else not value

    @staticmethod
    def _and(lhs: bool | None, rhs: bool | None) -> bool | None:
        if lhs is False or rhs is False:
            return False
        if lhs is True and rhs is True:
            return True
        return None

    @staticmethod
    def _or(lhs: bool | None, rhs: bool | None) -> bool | None:
        if lhs is True or rhs is True:
            return True
        if lhs is False and rhs is False:
            return False
        return None

    @staticmethod
    def _xor(lhs: bool | None, rhs: bool | None) -> bool | None:
        if lhs is None or rhs is None:
            return None
        return bool(lhs) ^ bool(rhs)

    def parse(self) -> bool | None:
        value = self.parse_or()
        if self.peek() is not None:
            raise ConditionSyntaxError(f"unexpected token {self.peek()!r} in Liberty Boolean expression")
        return value

    def parse_or(self) -> bool | None:
        value = self.parse_xor()
        while self.peek() in {"|", "+", "||"}:
            self.take()
            value = self._or(value, self.parse_xor())
        return value

    def parse_xor(self) -> bool | None:
        value = self.parse_and()
        while self.peek() == "^":
            self.take()
            value = self._xor(value, self.parse_and())
        return value

    def parse_and(self) -> bool | None:
        value = self.parse_unary()
        while self.peek() in {"&", "*", "&&"}:
            self.take()
            value = self._and(value, self.parse_unary())
        return value

    def parse_unary(self) -> bool | None:
        if self.peek() in {"!", "~"}:
            self.take()
            value = self._not(self.parse_unary())
        elif self.peek() == "(":
            self.take()
            value = self.parse_or()
            if self.take() != ")":
                raise ConditionSyntaxError("missing ')' in Liberty Boolean expression")
        else:
            token = self.take()
            if token == "0":
                value = False
            elif token == "1":
                value = True
            elif token in {"'", ")", "&", "*", "|", "+", "^", "&&", "||"}:
                raise ConditionSyntaxError(f"expected identifier/constant, got {token!r}")
            else:
                raw = self.values.get(token)
                value = None if raw is None else bool(int(raw))
        while self.peek() == "'":
            self.take()
            value = self._not(value)
        return value


def _tokenize(expression: str) -> list[str]:
    tokens: list[str] = []
    pos = 0
    while pos < len(expression):
        match = _TOKEN_RE.match(expression, pos)
        if not match:
            tail = expression[pos:].strip()
            if not tail:
                break
            raise ConditionSyntaxError(f"unsupported Liberty Boolean syntax near {tail!r}")
        tokens.append(match.group(1))
        pos = match.end()
    if not tokens:
        raise ConditionSyntaxError("empty Liberty Boolean expression")
    return tokens


def evaluate_condition(expression: str | None, values: dict[str, int | bool] | None = None) -> bool | None:
    """Evaluate a practical Liberty Boolean expression with three-state semantics.

    ``True`` means the condition is proven active, ``False`` means it is proven
    inactive, and ``None`` means one or more referenced pins are unknown.  STA
    can therefore remain conservative by retaining arcs whose condition is not
    proven false.
    """
    if expression is None or not expression.strip():
        return True
    return _Parser(_tokenize(expression), values or {}).parse()
