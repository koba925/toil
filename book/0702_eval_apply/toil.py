from __future__ import annotations

class Ident:
    __match_args__ = ("name",)

    def __init__(self, name: str) -> None: self.name = name
    def __hash__(self): return hash(self.name)
    def __repr__(self): return self.name
    def __str__(self): return self.name
    def __eq__(self, other):
        return isinstance(other, Ident) and self.name == other.name

def is_ident_first(c): return c.isalpha() or c == "_"
def is_ident_rest(c): return c.isalnum() or c == "_"
def is_ident(s): return is_ident_first(s[0])

from typing import Callable

type Token = None | bool | int | str | Ident
type Expr = None | bool | int | str | Ident | tuple | list | dict
type Value = None | bool | int | str | Ident | Callable | tuple | list | dict
type Instruction = tuple

class Scanner:
    def __init__(self, src: str) -> None:
        self._src = src
        self._start_pos = 0
        self._current_pos = 0
        self._tokens: list[Token] = []

    def tokenize(self) -> list[Token]:
        while (c := self._current_char()) != "$EOF":
            self._start_pos = self._current_pos
            match c:
                case c if c.isspace(): self._advance()
                case "#": self._comment()
                case c if c.isdecimal(): self._number()
                case "'": self._raw_string()
                case '"': self._string()
                case c if is_ident_first(c): self._ident()
                case "-": self._two_char_operator(">")
                case c if c in "=<>!:": self._two_char_operator("=")
                case c if c in "+*/%|()[]{}.,;":
                    self._tokens.append(Ident(c)); self._advance()
                case invalid:
                    assert False, f"Invalid character @ tokenize(): {invalid}"

        self._tokens.append(Ident("$EOF"))
        return self._tokens

    def _comment(self):
        while self._current_char() not in ("\n", "$EOF"):
            self._advance()

    def _number(self):
        while self._current_char().isdecimal(): self._advance()
        self._tokens.append(int(self._lexeme()))

    def _raw_string(self):
        self._advance()
        self._start_pos = self._current_pos
        while (c := self._current_char()) != "'":
            assert c != "$EOF", f"Unterminated string @ _raw_string(): {c}"
            self._advance()
        self._tokens.append(self._lexeme())
        self._advance()

    def _string(self):
        self._advance()
        s = []
        while (c := self._current_char()) != '"':
            assert c != "$EOF", f"Unterminated string @ _string(): {c}"
            if c == "\\":
                self._advance()
                c = self._current_char()
                assert c != "$EOF", f"Unterminated escape sequence @ _string(): {c}"
                match c:
                    case "n": s.append("\n")
                    case _: s.append(c)
            else:
                s.append(c)
            self._advance()
        self._advance()
        self._tokens.append("".join(s))

    def _ident(self):
        self._advance()
        while is_ident_rest(self._current_char()): self._advance()
        match self._lexeme():
            case "None": self._tokens.append(None)
            case "True": self._tokens.append(True)
            case "False": self._tokens.append(False)
            case ident: self._tokens.append(Ident(ident))

    def _two_char_operator(self, successors):
        self._advance()
        if self._current_char() in successors: self._advance()
        self._tokens.append(Ident(self._lexeme()))

    def _lexeme(self):
        return self._src[self._start_pos:self._current_pos]

    def _advance(self): self._current_pos += 1

    def _current_char(self):
        if self._current_pos < len(self._src):
            return self._src[self._current_pos]
        else:
            return "$EOF"


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens
        self._pos = 0

    def parse(self) -> Expr:
        expr = self._expression()
        assert self._current_token() == Ident("$EOF"), \
            f"Extra token @ parse(): {self._current_token()}"
        return expr

    def _expression(self) -> Expr: return self._sequence()

    def _sequence(self):
        exprs = [self._define_assign()]
        while self._current_token() == Ident(";"):
            self._current_and_advance()
            exprs.append(self._define_assign())
        return exprs[0] if len(exprs) == 1 else (Ident("seq"), exprs)

    def _define_assign(self):
        return self._binary_right({
            Ident(":="): Ident("define"), Ident("="): Ident("assign")
        }, self._arrow)

    def _arrow(self):
        left = self._and_or()
        if self._current_token() == Ident("->"):
            self._current_and_advance()
            body_expr = self._arrow()
            params = left if isinstance(left, list) else [left]
            return (Ident("func"), [params, body_expr])
        return left

    def _and_or(self):
        return self._binary_left({
            Ident("and"): Ident("and"), Ident("or"): Ident("or"),
            Ident("|"): Ident("|")
        }, self._not)

    def _not(self):
        return self._unary({Ident("not"): Ident("not")}, self._comparison)

    def _comparison(self):
        return self._binary_left({
            Ident("=="): Ident("equal"), Ident("!="): Ident("not_equal"),
            Ident("<"): Ident("less"), Ident(">"): Ident("greater"),
            Ident("<="): Ident("less_equal"), Ident(">="): Ident("greater_equal"),
        }, self._add_sub)

    def _add_sub(self):
        return self._binary_left({
            Ident("+"): Ident("add"), Ident("-"): Ident("sub")
        }, self._mul_div_mod)

    def _mul_div_mod(self):
        return self._binary_left({
            Ident("*"): Ident("mul"), Ident("/"): Ident("div"),
            Ident("%"): Ident("mod")
        }, self._unaries)

    def _unaries(self):
        return self._unary({
            Ident("-"): Ident("neg"), Ident("*"): Ident("*")
        }, self._call_index_dot)

    def _call_index_dot(self):
        target = self._primary()
        while (op := self._current_token()) in (
            Ident("("), Ident("["), Ident(".")
        ):
            self._current_and_advance()
            match op:
                case Ident("("):
                    target = (target, self._comma_separated_exprs(Ident(")")))
                    self._consume(Ident(")"))
                case Ident("["):
                    index = self._expression()
                    self._consume(Ident("]"))
                    target = (Ident("index"), [target, index])
                case Ident("."):
                    attr_name = self._current_and_advance()
                    assert type(attr_name) is Ident and is_ident(attr_name.name), \
                        f"Invalid attribute @ _call_index_dot(): {attr_name}"
                    target = (Ident("dot"), [target, attr_name.name])
        return target

    def _primary(self) -> Expr:
        match self._current_token():
            case None | bool() | int() | str(): return self._current_and_advance()
            case Ident("("): return self._group()
            case Ident("["): return self._list()
            case Ident("{"): return self._dict()
            case Ident("func"): return self._func()
            case Ident("def"): return self._def()
            case Ident("scope"): return self._scope()
            case Ident("if"): return self._if()
            case Ident("match"): return self._match()
            case Ident("while"): return self._while()
            case Ident("for"): return self._for()
            case Ident("try"): return self._try()
            case Ident("defclass"): return self._defclass()
            case Ident("defmethod"): return self._defmethod()
            case Ident(name) if is_ident(name): return self._current_and_advance()
            case invalid:
                assert False, f"Invalid token @ _primary(): {invalid}"

    def _group(self):
        self._current_and_advance()
        expr = self._expression()
        self._consume(Ident(")"))
        return expr

    def _list(self):
        self._current_and_advance()
        exprs = self._comma_separated_exprs(Ident("]"))
        self._consume(Ident("]"))
        return exprs

    def _dict(self):
        def _parse_key_value(dic):
            match self._current_token():
                case Ident("*"):
                    self._current_and_advance()
                    dic["*"] = self._current_and_advance()
                case str():
                    key = self._current_and_advance()
                    self._consume(Ident(":"))
                    dic[key] = self._expression()
                case Ident(key) if is_ident(key):
                    self._current_and_advance()
                    if self._current_token() == Ident(":"):
                        self._current_and_advance()
                        dic[key] = self._expression()
                    else:
                        dic[key] = Ident(key)
                case invalid:
                    assert False, f"Invalid key @ _dict(): {invalid}"

        self._current_and_advance()
        dic = {}
        if self._current_token() != Ident("}"):
            _parse_key_value(dic)
            while self._current_token() != Ident("}"):
                self._consume(Ident(","))
                _parse_key_value(dic)
        self._consume(Ident("}"))
        return dic

    def _func(self):
        self._current_and_advance()
        params = self._comma_separated_exprs(Ident("do"))
        self._consume(Ident("do"))
        body_expr = self._expression()
        self._consume(Ident("end"))
        return (Ident("func"), [params, body_expr])

    def _def(self):
        self._current_and_advance()
        call_expr = self._expression()
        self._consume(Ident("do"))
        body_expr = self._expression()
        self._consume(Ident("end"))
        match call_expr:
            case (Ident() as ident, params):
                return (Ident("define"), [ident, (Ident("func"), [params, body_expr])])
            case Ident() as ident:
                return (Ident("define"), [ident, (Ident("func"), [[], body_expr])])
            case _:
                assert False, f"Invalid def syntax @ _def(): {call_expr}"

    def _scope(self):
        self._current_and_advance()
        body_expr = self._expression()
        self._consume(Ident("end"))
        return (Ident("scope"), [body_expr])

    def _if(self):
        self._current_and_advance()
        cond_expr = self._expression()
        self._consume(Ident("then"))
        then_expr = self._expression()
        if self._current_token() == Ident("elif"):
            else_expr = self._if()
        elif self._current_token() == Ident("else"):
            self._current_and_advance()
            else_expr = self._expression()
            self._consume(Ident("end"))
        else:
            else_expr = None
            self._consume(Ident("end"))
        return (Ident("if"), [cond_expr, then_expr, else_expr])

    def _match(self):
        self._current_and_advance()
        val_expr = self._expression()
        cases = []
        while self._current_token() == Ident("case"):
            self._current_and_advance()
            pat_expr = self._expression()
            self._consume(Ident("then"))
            body_expr = self._expression()
            cases.append((pat_expr, body_expr))
        self._consume(Ident("end"))
        return (Ident("match"), [val_expr, cases])

    def _while(self):
        self._current_and_advance()
        cond_expr = self._expression()
        self._consume(Ident("do"))
        body_expr = self._expression()
        then_expr = else_expr = None
        if self._current_token() == Ident("then"):
            self._current_and_advance()
            then_expr = self._expression()
        if self._current_token() == Ident("else"):
            self._current_and_advance()
            else_expr = self._expression()
        self._consume(Ident("end"))
        return (Ident("while"), [cond_expr, body_expr, then_expr, else_expr])

    def _for(self):
        self._current_and_advance()
        pat_expr = self._expression()
        self._consume(Ident("in"))
        coll_expr = self._expression()
        self._consume(Ident("do"))
        body_expr = self._expression()
        then_expr = else_expr = None
        if self._current_token() == Ident("then"):
            self._current_and_advance()
            then_expr = self._expression()
        if self._current_token() == Ident("else"):
            self._current_and_advance()
            else_expr = self._expression()
        self._consume(Ident("end"))
        return (Ident("for"), [pat_expr, coll_expr, body_expr, then_expr, else_expr])

    def _try(self):
        self._current_and_advance()
        body_expr = self._expression()
        clauses = []
        while self._current_token() == Ident("except"):
            self._current_and_advance()
            exc_pat = self._expression()
            self._consume(Ident("then"))
            exc_expr = self._expression()
            clauses.append((exc_pat, exc_expr))
        self._consume(Ident("end"))
        return (Ident("try"), [body_expr, clauses])

    def _defclass(self):
        self._current_and_advance()
        call_expr = self._expression()
        self._consume(Ident("do"))
        body_expr = self._expression()
        self._consume(Ident("end"))

        match call_expr:
            case (Ident() as ident, params):
                return (Ident("define"), [ident, (Ident("func"), [params,
                    (Ident("seq"), [
                        (Ident("define"), [Ident("self"), {}]),
                        body_expr,
                        Ident("self")
                    ])
                ])])
            case Ident() as ident:
                return (Ident("define"), [ident, (Ident("func"), [[],
                    (Ident("seq"), [
                        (Ident("define"), [Ident("self"), {}]),
                        body_expr,
                        Ident("self")
                    ])
                ])])
            case _:
                assert False, f"Invalid defclass syntax @ _defclass(): {call_expr}"

    def _defmethod(self):
        self._current_and_advance()
        call_expr = self._expression()
        self._consume(Ident("do"))
        body_expr = self._expression()
        self._consume(Ident("end"))

        match call_expr:
            case (Ident() as ident, params):
                return (Ident("assign"), [
                    (Ident("dot"), [Ident("self"), ident.name]),
                    (Ident("func"), [[Ident("self")] + params, body_expr])
                ])
            case Ident() as ident:
                return (Ident("assign"), [
                    (Ident("dot"), [Ident("self"), ident.name]),
                    (Ident("func"), [[Ident("self")], body_expr])
                ])
            case _:
                assert False, f"Invalid defmethod syntax @ _defmethod(): {call_expr}"

    def _binary_left(self, ops, sub_elem):
        left = sub_elem()
        while type(op := self._current_token()) is Ident and op in ops:
            self._current_and_advance()
            left = (ops[op], [left, sub_elem()])
        return left

    def _binary_right(self, ops, sub_elem):
        left = sub_elem()
        if type(op := self._current_token()) is Ident and op in ops:
            self._current_and_advance()
            return (ops[op], [left, self._binary_right(ops, sub_elem)])
        else:
            return left

    def _unary(self, ops, sub_elem):
        if type(op := self._current_token()) is Ident and op in ops:
            self._current_and_advance()
            return (ops[op], [self._unary(ops, sub_elem)])
        else:
            return sub_elem()

    def _comma_separated_exprs(self, terminator):
        cse = []
        if self._current_token() != terminator:
            cse.append(self._expression())
            while self._current_token() == Ident(","):
                self._current_and_advance()
                cse.append(self._expression())
        return cse

    def _consume(self, expected):
        assert self._current_token() == expected, \
            f"Expected {expected} @ _consume(): {self._current_token()}"
        return self._current_and_advance()

    def _current_token(self): return self._tokens[self._pos]

    def _current_and_advance(self):
        self._pos += 1
        return self._tokens[self._pos - 1]


class Environment:
    def __init__(self, parent: Environment | None = None) -> None:
        self._parent = parent
        self._vars: dict[Ident, Value] = {}

    def define(self, ident: Ident, val: Value) -> Value:
        self._vars[ident] = val
        return val

    def assign(self, ident: Ident, val: Value) -> Value:
        if ident in self._vars:
            self._vars[ident] = val
            return val
        elif self._parent:
            return self._parent.assign(ident, val)
        else:
            assert False, f"Undefined variable @ assign(): {ident}"

    def val(self, ident: Ident) -> Value:
        if ident in self._vars: return self._vars[ident]
        elif self._parent:
            return self._parent.val(ident)
        else:
            assert False, f"Undefined variable @ val(): {ident}"

    def bind(self, pattern: Expr, value: Value) -> bool:
        match pattern:
            case Ident() as ident:
                self.define(ident, value)
                return True
            case list():
                return isinstance(value, list) and self._bind_seq(pattern, value)
            case dict():
                return isinstance(value, dict) and self._bind_dict(pattern, value)
            case (Ident("tuple"), sub_pats):
                return isinstance(value, tuple) and self._bind_seq(sub_pats, value)
            case (Ident("|"), [left_pat, right_pat]):
                return self.bind(left_pat, value) or self.bind(right_pat, value)
            case (Ident("Ident"), [name_pat]):
                return isinstance(value, Ident) and self.bind(name_pat, value.name)
            case (Ident(typ), [val_pat]):
                return type(value).__name__ == typ and self.bind(val_pat, value)
            case _:
                return type(pattern) is type(value) and pattern == value

    def _bind_seq(self, pattern, value):
        for i, sub_pat in enumerate(pattern):
            match sub_pat:
                case (Ident("*"), [rest_pat]):
                    return i == len(pattern) - 1 and self.bind(rest_pat, value[i:])
                case _:
                    if i >= len(value) or not self.bind(sub_pat, value[i]):
                        return False
        return len(pattern) == len(value)

    def _bind_dict(self, pattern, value):
        tmp_pat, tmp_val = pattern.copy(), value.copy()

        rest_pat = tmp_pat.pop("*", None)

        for key, sub_pat in tmp_pat.items():
            if key not in tmp_val or not self.bind(sub_pat, tmp_val.pop(key)):
                return False

        if rest_pat is not None: return self.bind(rest_pat, tmp_val)
        return True

class ToilException(Exception):
    def __init__(self, val: Value = None) -> None: self.val = val

class ReturnException(Exception):
    def __init__(self, val: Value = None) -> None: self.val = val

class BreakException(Exception): pass
class ContinueException(Exception): pass

class Evaluator:
    def eval(self, expr: Expr, env: Environment) -> Value:
        match expr:
            case None | bool() | int() | str(): return expr
            case list() as exprs:
                return [self.eval(expr, env) for expr in exprs]
            case dict() as exprs:
                return {key: self.eval(val, env) for key, val in exprs.items()}
            case Ident("return"): raise ReturnException(None)
            case Ident("break"): raise BreakException()
            case Ident("continue"): raise ContinueException()
            case Ident() as ident: return env.val(ident)
            case (Ident("func"), [params, body_expr]):
                return (Ident("closure"), [params, body_expr, env])
            case (Ident("return"), args):
                raise ReturnException(self.eval(args[0], env))
            case (Ident("scope"), [body_expr]):
                return self.eval(body_expr, Environment(env))
            case (Ident("define"), [pat_expr, val_expr]):
                return self._define(pat_expr, val_expr, env)
            case (Ident("assign"), [left_expr, right_expr]):
                return self._assign(left_expr, right_expr, env)
            case (Ident("seq"), exprs): return self._seq(exprs, env)
            case (Ident("if"), [cond_expr, then_expr, else_expr]):
                return self._if(cond_expr, then_expr, else_expr, env)
            case (Ident("and"), [left_expr, right_expr]):
                return self.eval(left_expr, env) and self.eval(right_expr, env)
            case (Ident("or"), [left_expr, right_expr]):
                return self.eval(left_expr, env) or self.eval(right_expr, env)
            case (Ident("match"), [val_expr, cases]):
                return self._match(val_expr, cases, env)
            case (Ident("while"), [cond_expr, body_expr, then_expr, else_expr]):
                return self._while(cond_expr, body_expr, then_expr, else_expr, env)
            case (Ident("for"), [pat_expr, coll_expr, body_expr, then_expr, else_expr]):
                return self._for(
                    pat_expr, coll_expr, body_expr, then_expr, else_expr, env
                )
            case (Ident("try"), [body_expr, clauses]):
                return self._try(body_expr, clauses, env)
            case (Ident("raise"), args):
                raise ToilException(self.eval(args[0], env))
            case (Ident("dot"), [target_expr, attr_name]):
                return self._dot(target_expr, attr_name, env)
            case (op_expr, args_expr):
                return self._op(op_expr, args_expr, env)
            case _:
                assert False, f"Unexpected expression @ eval(): {expr}"

    def _define(self, pat_expr, val_expr, env):
        val = self.eval(val_expr, env)
        assert env.bind(pat_expr, val), \
            f"Pattern mismatch @ _define(): {pat_expr}, {val}"
        return val

    def _assign(self, left_expr, right_expr, env):
        val = self.eval(right_expr, env)
        match left_expr:
            case Ident() as ident:
                return env.assign(ident, val)
            case (Ident("index"), [coll_expr, index_expr]) | \
                 (Ident("dot"), [coll_expr, index_expr]):
                coll_val = self.eval(coll_expr, env)
                index_val = self.eval(index_expr, env)
                match coll_val:
                    case list() if isinstance(index_val, int):
                        coll_val[index_val] = val
                    case dict() if isinstance(index_val, str):
                        coll_val[index_val] = val
                    case _: assert False, \
                        f"Invalid index/dot assignment @ _assign(): {left_expr}"
                return val
            case unexpected:
                assert False, f"Invalid assign target @ _assign(): {unexpected}"

    def _seq(self, exprs, env):
        val = None
        for expr in exprs: val = self.eval(expr, env)
        return val

    def _if(self, cond_expr, then_expr, else_expr, env):
        if self.eval(cond_expr, env):
            return self.eval(then_expr, env)
        else:
            return self.eval(else_expr, env)

    def _match(self, val_expr, cases, env):
        val = self.eval(val_expr, env)
        for pat_expr, body_expr in cases:
            if env.bind(pat_expr, val):
                return self.eval(body_expr, env)
        return None

    def _while(self, cond_expr, body_expr, then_expr, else_expr, env):
        while self.eval(cond_expr, env):
            try:
                self.eval(body_expr, env)
            except ContinueException: continue
            except BreakException: return self.eval(else_expr, env)
        return self.eval(then_expr, env)

    def _for(self, pat_expr, coll_expr, body_expr, then_expr, else_expr, env):
        coll_val = self.eval(coll_expr, env)
        assert isinstance(coll_val, (list, tuple, str)), \
            f"Invalid loop target @ _for(): {coll_val}"
        for val in coll_val:
            try:
                assert env.bind(pat_expr, val), \
                    f"Pattern mismatch @ _for(): {pat_expr}, {val}"
                self.eval(body_expr, env)
            except ContinueException: continue
            except BreakException: return self.eval(else_expr, env)
        return self.eval(then_expr, env)

    def _try(self, body_expr, clauses, env):
        try:
            return self.eval(body_expr, env)
        except ToilException as e:
            for exc_pat, exc_expr in clauses:
                if env.bind(exc_pat, e.val):
                    return self.eval(exc_expr, env)
            raise e

    def _dot(self, target_expr, attr_name, env):
        target_val = self.eval(target_expr, env)
        match target_val:
            case dict() if attr_name in target_val:
                match target_val[attr_name]:
                    case (Ident("closure"), [[Ident("self"), *_], *_]) as func_val:
                        return (Ident("binding"), [func_val, target_val])
                    case attr_val:
                        return attr_val
            case _:
                func_val = env.val(Ident(attr_name))
                return (Ident("binding"), [func_val, target_val])

    def _op(self, op_expr, args_expr, env) -> Value:
        op_val = self.eval(op_expr, env)
        args_val = [self.eval(arg, env) for arg in args_expr]
        return self.apply(op_val, args_val)

    def apply(self, op_val: Value, args_val: list[Value]) -> Value:
        match op_val:
            case (Ident("binding"), [func_val, target_val]):
                op_val = func_val
                args_val = [target_val] + args_val
        match op_val:
            case f if isinstance(f, Callable): return f(args_val)
            case (Ident("closure"), [params, body_expr, closure_env]):
                new_env = Environment(closure_env)
                assert new_env.bind(params, args_val), \
                    f"Pattern mismatch @ apply(): {params}, {args_val}"
                try:
                    return self.eval(body_expr, new_env)
                except ReturnException as e: return e.val
            case _:
                assert False, f"Invalid operator @ apply(): {op_val}"


class Compiler:
    def __init__(self, expr: Expr) -> None:
        self._expr = expr
        self._code: list[Instruction] = []

    def compile(self) -> list[Instruction]:
        self._expression(self._expr)
        self._emit("ret")
        return self._code

    def _expression(self, expr: Expr):
        match expr:
            case None | bool() | int(): self._emit("const", expr)
            case Ident() as ident: self._emit("get", ident)
            case (Ident("func"), [params, body_expr]): self._func(params, body_expr)
            case (Ident("define"), [Ident() as ident, expr]):
                self._expression(expr)
                self._emit("def", ident)
            case (Ident("assign"), [Ident() as ident, expr]):
                self._expression(expr)
                self._emit("set", ident)
            case (Ident("scope"), [body_expr]): self._scope(body_expr)
            case (Ident("seq"), exprs): self._seq(exprs)
            case (Ident("if"), [cond_expr, then_expr, else_expr]):
                self._if(cond_expr, then_expr, else_expr)
            case (Ident("while"), [cond_expr, body_expr]):
                self._while(cond_expr, body_expr)
            case (op_expr, args_expr):
                self._op(op_expr, args_expr)
            case _: assert False, f"Unsupported expression @ _expression(): {expr}"

    def _func(self, params, body_expr):
        body_code = Compiler(body_expr).compile()
        self._emit("make_closure", params, body_code)

    def _scope(self, body_expr):
        self._emit("enter_scope")
        self._expression(body_expr)
        self._emit("leave_scope")

    def _seq(self, exprs):
        assert len(exprs) > 0, f"Empty sequence @ _seq(): {exprs}"
        for expr in exprs[:-1]:
            self._expression(expr)
            self._emit("pop")
        self._expression(exprs[-1])

    def _if(self, cond_expr, then_expr, else_expr):
        self._expression(cond_expr)
        else_jump = self._current_addr()
        self._emit("jump_if_false", None)
        self._expression(then_expr)
        end_jump = self._current_addr()
        self._emit("jump", None)
        self._set_operand(else_jump, self._current_addr())
        self._expression(else_expr)
        self._set_operand(end_jump, self._current_addr())

    def _while(self, cond_expr, body_expr):
        self._emit("const", None)
        loop_jump = self._current_addr()
        self._expression(cond_expr)
        cond_jump = self._current_addr()
        self._emit("jump_if_false", None)
        self._emit("pop")
        self._expression(body_expr)
        self._emit("jump", loop_jump)
        self._set_operand(cond_jump, self._current_addr())

    def _op(self, op_expr, args_expr):
        for arg in args_expr: self._expression(arg)
        self._expression(op_expr)
        self._emit("call", len(args_expr))

    def _set_operand(self, ip, operand):
        inst = self._code[ip]
        self._code[ip] = (inst[0], operand)

    def _emit(self, *inst):
        self._code.append(inst)

    def _current_addr(self):
        return len(self._code)


class VM:
    def __init__(self, code: list[Instruction], env: Environment) -> None:
        self._code = code
        self._env = env
        self._ip = 0
        self._stack: list[Value] = []
        self._ctrl_stack: list[tuple] = [("call", [("halt",)], 0, env)]

    def execute(self) -> Value:
        while (inst := self._code[self._ip]) != ("halt",):
            self._ip += 1
            match inst:
                case ("const", val): self._stack.append(val)
                case ("pop",): self._stack.pop()
                case ("enter_scope",):
                    self._ctrl_stack.append(("scope", self._env))
                    self._env = Environment(self._env)
                case ("leave_scope",):
                    _, self._env = self._ctrl_stack.pop()
                case ("def", ident): self._env.define(ident, self._stack[-1])
                case ("set", ident): self._env.assign(ident, self._stack[-1])
                case ("get", ident): self._stack.append(self._env.val(ident))
                case ("jump", addr): self._ip = addr
                case ("jump_if_false", addr):
                    if not self._stack.pop(): self._ip = addr
                case ("make_closure", params, body_code):
                    self._stack.append((Ident("closure"),
                            [params, body_code, self._env]))
                case ("call", nargs): self._call(nargs)
                case ("ret",): self._ret()
                case _:
                    assert False, f"Invalid instruction @ execute(): {inst}"
        assert len(self._ctrl_stack) == 0, \
            f"Invalid control stack state @ execute(): {self._ctrl_stack}"
        assert len(self._stack) == 1, \
            f"Invalid stack state @ execute(): {self._stack}"
        return self._stack.pop()

    def _call(self, nargs):
        op = self._stack.pop()
        args = list(reversed([self._stack.pop() for _ in range(nargs)]))
        match op:
            case f if callable(f): self._stack.append(f(args))
            case (Ident("closure"), [params, body_code, closure_env]):
                self._ctrl_stack.append(("call", self._code, self._ip, self._env))
                self._env = Environment(closure_env)
                self._env.bind(params, args)
                self._code = body_code
                self._ip = 0
            case _:
                assert False, f"Invalid operator @ _call(): {op}"

    def _ret(self):
        _, self._code, self._ip, self._env = self._ctrl_stack.pop()

class Interpreter:
    def __init__(self) -> None:
        self._env = Environment()
        self._builtins()

    def _builtins(self):
        self._env.define(Ident("add"), lambda args: args[0] + args[1])
        self._env.define(Ident("sub"), lambda args: args[0] - args[1])
        self._env.define(Ident("mul"), lambda args: args[0] * args[1])
        self._env.define(Ident("div"), lambda args: args[0] // args[1])
        self._env.define(Ident("mod"), lambda args: args[0] % args[1])
        self._env.define(Ident("neg"), lambda args: -args[0])

        self._env.define(Ident("equal"), lambda args: args[0] == args[1])
        self._env.define(Ident("not_equal"), lambda args: args[0] != args[1])
        self._env.define(Ident("less"), lambda args: args[0] < args[1])
        self._env.define(Ident("greater"), lambda args: args[0] > args[1])
        self._env.define(Ident("less_equal"), lambda args: args[0] <= args[1])
        self._env.define(Ident("greater_equal"), lambda args: args[0] >= args[1])

        self._env.define(Ident("not"), lambda args: not args[0])

        self._env.define(Ident("tuple"), lambda args: tuple(args))
        self._env.define(Ident("list"), lambda args: args)
        self._env.define(Ident("dict"), lambda args: dict(args))
        self._env.define(Ident("Ident"), lambda args: Ident(args[0]))

        self._env.define(Ident("index"), lambda args: args[0][args[1]])
        self._env.define(Ident("len"), lambda args: len(args[0]))
        self._env.define(Ident("slice"), lambda args: args[0][args[1]:args[2]])
        self._env.define(Ident("push"), lambda args: args[0].append(args[1]))
        self._env.define(Ident("pop"), lambda args: args[0].pop(*args[1:]))
        self._env.define(Ident("in"), lambda args: args[0] in args[1])
        self._env.define(Ident("copy"), lambda args: args[0].copy())

        self._env.define(Ident("keys"), lambda args: list(args[0].keys()))
        self._env.define(Ident("items"),
            lambda args: [list(e) for e in args[0].items()])

        self._env.define(Ident("join"),
            lambda args: str(args[1]).join(map(str, args[0])))
        self._env.define(Ident("format"),
            lambda args: args[0].format(*args[1:]))

        self._env.define(Ident("print"), lambda args: print(*args))

        def _load(path):
            with open(path, "r") as f: src = f.read()
            return Evaluator().eval(self.ast(src), Environment(self._env))
        self._env.define(Ident("load"), lambda args: _load(args[0]))

        self._env.define(Ident("eval"),
            lambda args: Evaluator().eval(self.ast(args[0]), self._env))
        self._env.define(Ident("eval_expr"),
            lambda args: Evaluator().eval(args[0], self._env))
        self._env.define(Ident("apply"),
            lambda args: Evaluator().apply(args[0], args[1]))

        self._env = Environment(self._env)

    def stdlib(self) -> None:
        self.walk(r"""
            def first(a) do a[0] end;
            def rest(a) do slice(a, 1, None) end;
            def last(a) do a[-1] end;

            def range(start, stop, step) do
                b := [];
                i := start; while i < stop do push(b, i); i = i + step then b end
            end;

            def map(a, f) do
                b := [];
                for x in a do push(b, f(x)) then b end
            end;

            def filter(a, f) do
                b := [];
                for x in a do if f(x) then push(b, x) end then b end
            end;

            def zip(a, b) do
                z := [];
                i := 0; while i < len(a) and i < len(b) do
                    push(z, [a[i], b[i]]); i = i + 1
                then z end
            end;

            def reverse(a) do
                b := []; l := len(a);
                for i in range(1, l + 1, 1) do push(b, a[l - i]) then b end
            end;

            def enumerate(a) do
                zip(range(0, len(a), 1), a)
            end;

            def all(a, f) do
                for x in a do if not f(x) then return(False) end then True end
            end;

            def any(a, f) do
                for x in a do if f(x) then return(True) end then False end
            end
        """)

        self._env = Environment(self._env)

    def scan(self, src: str) -> list[Token]:
        return Scanner(src).tokenize()

    def parse(self, tokens: list[Token]) -> Expr:
        return Parser(tokens).parse()

    def ast(self, src: str) -> Expr:
        return self.parse(self.scan(src))

    def eval(self, expr: Expr) -> Value:
        try:
            return Evaluator().eval(expr, self._env)
        except ToilException as e:
            assert False, f"Unhandled exception @ eval(): {e.val}"
        except ReturnException as e: return e.val
        except ContinueException: assert False, "Continue at top level @ eval()"
        except BreakException: assert False, "Break at top level @ eval()"

    def walk(self, src: str) -> Value:
        return self.eval(self.ast(src))

    def compile(self, ast: Expr) -> list[Instruction]:
        return Compiler(ast).compile()

    def code(self, src: str) -> list[Instruction]:
        return self.compile(self.ast(src))

    def execute(self, code: list[Instruction]) -> Value:
        return VM(code, self._env).execute()

    def run(self, src: str) -> Value:
        return self.execute(self.code(src))


if __name__ == "__main__":
    import sys

    toil = Interpreter()
    toil.stdlib()

    def print_code(code):
        for addr, inst in enumerate(code): print(f"{addr:3}: {inst}")

    def repl(walk_or_run):
        while True:
            print("\nInput source and enter Ctrl+D (Linux/Mac) or Ctrl+Z (Windows):")
            if (src := sys.stdin.read()) == "":
                exit(0)
            try:
                expr = toil.ast(src)
                print("AST:", expr, sep="\n")
                if walk_or_run == "walk":
                    print("Output:")
                    result = toil.eval(expr)
                else:
                    code = toil.code(src)
                    print("Code:")
                    print_code(code)
                    print("Output:")
                    result = toil.execute(code)
                print("Result:", result, sep="\n")
            except AssertionError as e:
                print("Error:", e, sep="\n")

    def from_file(walk_or_run, filename):
        with open(filename, "r") as f:
            if walk_or_run == "walk":
                result = toil.walk(f.read())
            else:
                result = toil.run(f.read())
        exit(result if isinstance(result, int) else 255)

    match sys.argv:
        case [_]: pass
        case [_, "--repl"]: repl("walk")
        case [_, "--rcepl"]: repl("run")
        case [_, "--walk", filename]: from_file("walk", filename)
        case [_, "--run", filename]: from_file("run", filename)
        case _: assert False, f"Invalid command line: {sys.argv}"

    # Example

    print("Eval and apply:")

    print(toil.walk(r""" eval('2 + 3') """)) # -> 5
    print(toil.walk(r""" eval_expr(tuple(Ident('add'), [2, 3])) """)) # -> 5

    print(toil.walk(r""" x := 2; func x do eval('x') end (3) """)) # -> 2

    print(toil.walk(r""" try eval('raise(2)') except e then e end """)) # -> 2

    print(toil.walk(r""" apply(add, [2, 3]) """)) # -> 5
    print(toil.walk(r""" apply(2.add, [3]) """)) # -> 5
    print(toil.walk(r""" apply(func a, b do a + b end, [2, 3]) """)) # -> 5

    # print(toil.walk(r""" apply(func a, b do a + b end, [2]) """)) # -> Pattern mismatch
    # print(toil.walk(r""" apply(2, [3]) """)) # -> Invalid operator

    print("Call with variable length arguments:")

    toil.walk(r"""
        def print_twice(*args) do apply(print, args); apply(print, args) end
    """)
    toil.walk(r""" print_twice(2) """) # -> 2\n2
    toil.walk(r""" print_twice(2, 3) """) # -> 2 3\n2 3

    print("Define another if:")

    print(toil.walk(r""" a := 2; if a != 0 then 4 / a else 0 end """)) # -> 2
    print(toil.walk(r""" a := 0; if a != 0 then 4 / a else 0 end """)) # -> 0

    toil.walk(r"""
        def my_if(cnd, thn, els) do
            if cnd then thn else els end
        end
    """)
    print(toil.walk(r""" a := 2; my_if(a != 0, 4 / a, 0) """)) # -> 2
    # print(toil.walk(r""" a := 0; my_if(a != 0, 4 / a, 0) """)) # -> ZeroDivisionError

    toil.walk(r"""
        def my_if(cnd, thn, els) do
            eval('if {} then {} else {} end'.format(cnd, thn, els))
        end
    """)
    print(toil.walk(r""" a := 2; my_if('a != 0', '4 / a', '0') """)) # -> 2
    print(toil.walk(r""" a := 0; my_if('a != 0', '4 / a', '0') """)) # -> 0

    toil.walk(r"""
        def my_if(cnd, thn, els) do
            eval_expr(tuple(Ident('if'), [cnd, thn, els]))
        end
    """)
    print(toil.walk(r""" a := 2; my_if(
        tuple(Ident('not_equal'), [Ident('a'), 0]),
        tuple(Ident('div'), [4, Ident('a')]),
        0
    ) """)) # -> 2
    print(toil.walk(r""" a := 0; my_if(
        tuple(Ident('not_equal'), [Ident('a'), 0]),
        tuple(Ident('div'), [4, Ident('a')]),
        0
    ) """)) # -> 0

    print("Rewrite AST:")

    toil.walk(r""" expr := tuple(Ident('add'), [2, 3]) """)
    print(toil.walk(r""" eval_expr(expr) """)) # -> 5
    toil.walk(r""" tuple(Ident('add'), args) := expr """)
    print(toil.walk(r""" eval_expr(tuple(Ident('mul'), args)) """)) # -> 6

    print("Define functions on the fly:")

    toil.walk(r"""
        for n in [2, 3, 4] do
            eval('def add{}(x) do x + {} end'.format(n, n))
        end
    """)
    print(toil.walk(r""" [add2(10), add3(10), add4(10)] """)) # -> [12, 13, 14]

    print("Record type definition:")

    toil.walk(r"""
        def defrecord(name, *fields) do
            params := fields.join(', ');
            getters := fields.map(f -> '  def get_{}() do {} end'
                .format(f, f))
                .join(";\n");
            exports := '{' + fields.map(f -> 'get_{}'.format(f)).join(', ') + '}';
            definition := "def {}({}) do\n{};\n  {}\nend"
                .format(name, params, getters, exports);
            print(definition);
            eval(definition)
        end
    """)
    toil.walk(r""" defrecord('Node', 'val', 'left', 'right') """)
    # -> def Node(val, left, right) do
    # ->   def get_val() do val end;
    # ->   def get_left() do left end;
    # ->   def get_right() do right end;
    # ->   {get_val, get_left, get_right}
    # -> end
    toil.walk(r""" node := Node(2, 3, 4) """)
    print(toil.walk(r""" node.get_val() """)) # -> 2
    print(toil.walk(r""" node.get_left() """)) # -> 3
    print(toil.walk(r""" node.get_right() """)) # -> 4
