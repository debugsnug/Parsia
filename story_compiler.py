import sys
import json
import re
import io

# Force UTF-8 encoding for Windows consoles - Fixes UnicodeEncodeError
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from enum import Enum, auto
from dataclasses import dataclass, field
from typing import Any, List, Optional, Dict

# ╔══════════════════════════════════════════════════════════════════╗
# ║              PARSIA  v1.0                            ║
# ║   Full Pipeline: Lexer → Parser → Semantic → IR → Optimizer     ║
# ║                  → Code Generator                               ║
# ╚══════════════════════════════════════════════════════════════════╝


# ══════════════════════════════════════════
# PHASE 0 — TOKEN TYPES
# ══════════════════════════════════════════

class TT(Enum):
    # Literals
    NUMBER     = auto()
    STRING     = auto()
    IDENT      = auto()

    # Keywords – story
    SCENE      = auto()
    CHARACTER  = auto()
    ENTER      = auto()
    EXIT       = auto()
    SAY        = auto()
    MOVE       = auto()
    WAIT       = auto()
    EMOTE      = auto()

    # Keywords – control flow
    TASK       = auto()
    DO         = auto()
    IF         = auto()
    ELSE       = auto()
    LOOP       = auto()
    REPEAT     = auto()   # REPEAT UNTIL <cond>
    RETURN     = auto()
    LET        = auto()
    SET        = auto()
    PRINT      = auto()

    # Directions
    LEFT       = auto()
    RIGHT      = auto()
    UP         = auto()
    DOWN       = auto()

    # Operators
    PLUS       = auto()
    MINUS      = auto()
    STAR       = auto()
    SLASH      = auto()
    EQ_EQ      = auto()
    BANG_EQ    = auto()
    LT         = auto()
    GT         = auto()
    LT_EQ      = auto()
    GT_EQ      = auto()
    AND        = auto()
    OR         = auto()
    NOT        = auto()
    ASSIGN     = auto()   # =

    # Punctuation
    COLON      = auto()
    LPAREN     = auto()
    RPAREN     = auto()
    COMMA      = auto()
    NEWLINE    = auto()
    INDENT     = auto()
    DEDENT     = auto()
    EOF        = auto()


KEYWORDS: Dict[str, TT] = {
    "SCENE": TT.SCENE, "CHARACTER": TT.CHARACTER, "ENTER": TT.ENTER,
    "EXIT": TT.EXIT, "SAY": TT.SAY, "MOVE": TT.MOVE, "WAIT": TT.WAIT,
    "EMOTE": TT.EMOTE, "task": TT.TASK, "do": TT.DO, "if": TT.IF,
    "else": TT.ELSE, "loop": TT.LOOP, "repeat": TT.REPEAT,
    "return": TT.RETURN, "let": TT.LET, "set": TT.SET, "print": TT.PRINT,
    "and": TT.AND, "or": TT.OR, "not": TT.NOT,
    "LEFT": TT.LEFT, "RIGHT": TT.RIGHT, "UP": TT.UP, "DOWN": TT.DOWN,
}


@dataclass
class Token:
    type: TT
    value: Any
    line: int
    col: int

    def __repr__(self):
        return f"Token({self.type.name}, {self.value!r}, L{self.line}:C{self.col})"


# ══════════════════════════════════════════
# PHASE 1 — LEXER  (Lexical Analysis)
# ══════════════════════════════════════════
# Converts raw source text into a flat stream of Tokens.
# Handles: strings, numbers, identifiers, operators, indent/dedent tracking.

class LexerError(Exception):
    def __init__(self, msg, line, col):
        super().__init__(f"🔴 LexerError at L{line}:C{col} — {msg}")
        self.line = line; self.col = col

class Lexer:
    def __init__(self, source: str):
        self.source = source
        self.pos = 0
        self.line = 1
        self.col = 1
        self.indent_stack = [0]
        self.tokens: List[Token] = []
        self.pending_dedents = 0

    # ── character helpers ──────────────────
    def peek(self, offset=0) -> str:
        p = self.pos + offset
        return self.source[p] if p < len(self.source) else "\0"

    def advance(self) -> str:
        ch = self.source[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1; self.col = 1
        else:
            self.col += 1
        return ch

    def match(self, expected: str) -> bool:
        if self.peek() == expected:
            self.advance(); return True
        return False

    def make(self, tt: TT, val=None) -> Token:
        return Token(tt, val, self.line, self.col)

    # ── main scan ─────────────────────────
    def tokenize(self) -> List[Token]:
        lines = self.source.splitlines(keepends=True)
        for raw_line in lines:
            self._scan_line(raw_line)
        # flush remaining dedents
        while len(self.indent_stack) > 1:
            self.indent_stack.pop()
            self.tokens.append(self.make(TT.DEDENT))
        self.tokens.append(self.make(TT.EOF))
        return self.tokens

    def _scan_line(self, raw_line: str):
        # Strip trailing newline for indent counting
        stripped = raw_line.rstrip("\n\r")

        # Blank / comment-only lines → skip (no NEWLINE emitted)
        content = stripped.lstrip()
        if not content or content.startswith("#"):
            return

        # Measure indent
        indent = len(stripped) - len(content)
        prev_indent = self.indent_stack[-1]

        if indent > prev_indent:
            self.indent_stack.append(indent)
            self.tokens.append(Token(TT.INDENT, indent, self.line, 1))
        else:
            while indent < self.indent_stack[-1]:
                self.indent_stack.pop()
                self.tokens.append(Token(TT.DEDENT, None, self.line, 1))
            if indent != self.indent_stack[-1]:
                raise LexerError(f"Inconsistent indentation (got {indent}, expected {self.indent_stack[-1]})", self.line, 1)

        # Scan tokens on this line
        self._scan_content(content)
        self.tokens.append(Token(TT.NEWLINE, None, self.line, len(stripped)))

    def _scan_content(self, text: str):
        i = 0
        while i < len(text):
            ch = text[i]

            # Whitespace
            if ch in " \t":
                i += 1; continue

            # Comment
            if ch == "#":
                break

            # String literal
            if ch == '"':
                j = i + 1
                while j < len(text) and text[j] != '"':
                    j += 1
                if j >= len(text):
                    raise LexerError("Unterminated string", self.line, i + 1)
                val = text[i+1:j]
                self.tokens.append(Token(TT.STRING, val, self.line, i + 1))
                i = j + 1
                continue

            # Number
            if ch.isdigit() or (ch == '-' and i + 1 < len(text) and text[i+1].isdigit()):
                j = i + (1 if ch == '-' else 0)
                while j < len(text) and (text[j].isdigit() or text[j] == '.'):
                    j += 1
                self.tokens.append(Token(TT.NUMBER, float(text[i:j]), self.line, i + 1))
                i = j
                continue

            # Identifier / keyword
            if ch.isalpha() or ch == '_':
                j = i
                while j < len(text) and (text[j].isalnum() or text[j] == '_'):
                    j += 1
                word = text[i:j]
                tt = KEYWORDS.get(word, TT.IDENT)
                self.tokens.append(Token(tt, word, self.line, i + 1))
                i = j
                continue

            # Two-char operators
            two = text[i:i+2]
            if two == "==":
                self.tokens.append(Token(TT.EQ_EQ, "==", self.line, i + 1)); i += 2; continue
            if two == "!=":
                self.tokens.append(Token(TT.BANG_EQ, "!=", self.line, i + 1)); i += 2; continue
            if two == "<=":
                self.tokens.append(Token(TT.LT_EQ, "<=", self.line, i + 1)); i += 2; continue
            if two == ">=":
                self.tokens.append(Token(TT.GT_EQ, ">=", self.line, i + 1)); i += 2; continue

            # Single-char operators / punctuation
            singles = {
                '+': TT.PLUS, '-': TT.MINUS, '*': TT.STAR, '/': TT.SLASH,
                '<': TT.LT, '>': TT.GT, '=': TT.ASSIGN, ':': TT.COLON,
                '(': TT.LPAREN, ')': TT.RPAREN, ',': TT.COMMA,
            }
            if ch in singles:
                self.tokens.append(Token(singles[ch], ch, self.line, i + 1))
                i += 1; continue

            raise LexerError(f"Unexpected character '{ch}'", self.line, i + 1)


# ══════════════════════════════════════════
# PHASE 2 — AST NODE DEFINITIONS
# ══════════════════════════════════════════
# Abstract Syntax Tree nodes produced by the Parser.

# ASTNode is a plain (non-dataclass) base so subclasses can freely
# place `line` at the end with a default without hitting the
# "non-default argument follows default argument" restriction.
class ASTNode:
    pass

# ── Declarations ──────────────────────────
@dataclass
class Program(ASTNode):
    body: List[ASTNode]
    line: int = field(default=0, repr=False)

@dataclass
class SceneDecl(ASTNode):
    name: str
    line: int = field(default=0, repr=False)

@dataclass
class CharacterDecl(ASTNode):
    name: str
    line: int = field(default=0, repr=False)

@dataclass
class TaskDecl(ASTNode):
    name: str
    body: List[ASTNode]
    line: int = field(default=0, repr=False)

# ── Statements ────────────────────────────
@dataclass
class EnterStmt(ASTNode):
    character: str
    line: int = field(default=0, repr=False)

@dataclass
class ExitStmt(ASTNode):
    character: str
    line: int = field(default=0, repr=False)

@dataclass
class SayStmt(ASTNode):
    character: str
    text: str
    line: int = field(default=0, repr=False)

@dataclass
class MoveStmt(ASTNode):
    character: str
    direction: str
    steps: Any        # expr node
    line: int = field(default=0, repr=False)

@dataclass
class WaitStmt(ASTNode):
    duration: Any     # expr node
    line: int = field(default=0, repr=False)

@dataclass
class EmoteStmt(ASTNode):
    character: str
    emotion: str
    line: int = field(default=0, repr=False)

@dataclass
class DoStmt(ASTNode):
    task: str
    line: int = field(default=0, repr=False)

@dataclass
class LetStmt(ASTNode):
    name: str
    value: Any        # expr node
    line: int = field(default=0, repr=False)

@dataclass
class SetStmt(ASTNode):
    name: str
    value: Any
    line: int = field(default=0, repr=False)

@dataclass
class PrintStmt(ASTNode):
    value: Any
    line: int = field(default=0, repr=False)

@dataclass
class IfStmt(ASTNode):
    condition: Any
    then_body: List[ASTNode]
    else_body: List[ASTNode]
    line: int = field(default=0, repr=False)

@dataclass
class LoopStmt(ASTNode):
    count: Any
    body: List[ASTNode]
    line: int = field(default=0, repr=False)

@dataclass
class RepeatStmt(ASTNode):
    body: List[ASTNode]
    condition: Any    # repeat UNTIL condition
    line: int = field(default=0, repr=False)

@dataclass
class ReturnStmt(ASTNode):
    value: Any
    line: int = field(default=0, repr=False)

# ── Expressions ───────────────────────────
@dataclass
class NumberLit(ASTNode):
    value: float
    line: int = field(default=0, repr=False)

@dataclass
class StringLit(ASTNode):
    value: str
    line: int = field(default=0, repr=False)

@dataclass
class VarRef(ASTNode):
    name: str
    line: int = field(default=0, repr=False)

@dataclass
class BinOp(ASTNode):
    op: str
    left: Any
    right: Any
    line: int = field(default=0, repr=False)

@dataclass
class UnaryOp(ASTNode):
    op: str
    operand: Any
    line: int = field(default=0, repr=False)

@dataclass
class CallExpr(ASTNode):
    task: str
    line: int = field(default=0, repr=False)


# ══════════════════════════════════════════
# PHASE 3 — PARSER  (Syntax Analysis)
# ══════════════════════════════════════════
# Recursive-descent parser. Consumes the token stream and builds an AST.

class ParseError(Exception):
    def __init__(self, msg, token: Token):
        super().__init__(f"🟠 ParseError at L{token.line}:C{token.col} — {msg} (got {token.type.name} '{token.value}')")
        self.token = token

class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = [t for t in tokens if t.type not in (TT.NEWLINE,)]
        # We keep NEWLINE for statement boundaries — actually let's keep them
        self.tokens = tokens
        self.pos = 0

    # ── token helpers ──────────────────────
    def cur(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, offset=1) -> Token:
        p = self.pos + offset
        return self.tokens[p] if p < len(self.tokens) else self.tokens[-1]

    def advance(self) -> Token:
        t = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return t

    def expect(self, tt: TT) -> Token:
        t = self.cur()
        if t.type != tt:
            raise ParseError(f"Expected {tt.name}", t)
        return self.advance()

    def match(self, *types: TT) -> bool:
        return self.cur().type in types

    def skip_newlines(self):
        while self.cur().type == TT.NEWLINE:
            self.advance()

    # ── top level ─────────────────────────
    def parse(self) -> Program:
        body = []
        self.skip_newlines()
        while not self.match(TT.EOF):
            stmt = self.parse_stmt()
            if stmt:
                body.append(stmt)
            self.skip_newlines()
        return Program(body=body, line=1)

    def parse_block(self) -> List[ASTNode]:
        """Parse an indented block of statements."""
        stmts = []
        self.expect(TT.INDENT)
        self.skip_newlines()
        while not self.match(TT.DEDENT, TT.EOF):
            s = self.parse_stmt()
            if s:
                stmts.append(s)
            self.skip_newlines()
        if self.match(TT.DEDENT):
            self.advance()
        return stmts

    def parse_stmt(self) -> Optional[ASTNode]:
        self.skip_newlines()
        t = self.cur()
        line = t.line

        if t.type == TT.NEWLINE:
            self.advance(); return None

        if t.type == TT.SCENE:
            return self.parse_scene()
        if t.type == TT.CHARACTER:
            return self.parse_character()
        if t.type == TT.TASK:
            return self.parse_task()
        if t.type == TT.ENTER:
            return self.parse_enter()
        if t.type == TT.EXIT:
            return self.parse_exit()
        if t.type == TT.WAIT:
            return self.parse_wait()
        if t.type == TT.DO:
            return self.parse_do()
        if t.type == TT.LET:
            return self.parse_let()
        if t.type == TT.SET:
            return self.parse_set()
        if t.type == TT.PRINT:
            return self.parse_print()
        if t.type == TT.IF:
            return self.parse_if()
        if t.type == TT.LOOP:
            return self.parse_loop()
        if t.type == TT.REPEAT:
            return self.parse_repeat()
        if t.type == TT.RETURN:
            return self.parse_return()

        # Character action: IDENT SAY / MOVE / EMOTE
        if t.type == TT.IDENT and self.peek().type in (TT.SAY, TT.MOVE, TT.EMOTE):
            return self.parse_char_action()

        raise ParseError("Unexpected token", t)

    # ── declarations ──────────────────────
    def parse_scene(self) -> SceneDecl:
        line = self.cur().line
        self.expect(TT.SCENE)
        name = self.expect(TT.IDENT).value
        self._end_stmt()
        return SceneDecl(name=name, line=line)

    def parse_character(self) -> CharacterDecl:
        line = self.cur().line
        self.expect(TT.CHARACTER)
        name = self.expect(TT.IDENT).value
        self._end_stmt()
        return CharacterDecl(name=name, line=line)

    def parse_task(self) -> TaskDecl:
        line = self.cur().line
        self.expect(TT.TASK)
        name = self.expect(TT.IDENT).value
        self.expect(TT.COLON)
        self._end_stmt()
        body = self.parse_block()
        return TaskDecl(name=name, body=body, line=line)

    # ── story statements ──────────────────
    def parse_enter(self) -> EnterStmt:
        line = self.cur().line
        self.expect(TT.ENTER)
        name = self.expect(TT.IDENT).value
        self._end_stmt()
        return EnterStmt(character=name, line=line)

    def parse_exit(self) -> ExitStmt:
        line = self.cur().line
        self.expect(TT.EXIT)
        name = self.expect(TT.IDENT).value
        self._end_stmt()
        return ExitStmt(character=name, line=line)

    def parse_wait(self) -> WaitStmt:
        line = self.cur().line
        self.expect(TT.WAIT)
        dur = self.parse_expr()
        self._end_stmt()
        return WaitStmt(duration=dur, line=line)

    def parse_char_action(self):
        line = self.cur().line
        char_name = self.advance().value  # IDENT
        action = self.advance()           # SAY / MOVE / EMOTE

        if action.type == TT.SAY:
            text_tok = self.expect(TT.STRING)
            self._end_stmt()
            return SayStmt(character=char_name, text=text_tok.value, line=line)

        if action.type == TT.MOVE:
            dir_tok = self.advance()
            if dir_tok.type not in (TT.LEFT, TT.RIGHT, TT.UP, TT.DOWN):
                raise ParseError("Expected direction (LEFT/RIGHT/UP/DOWN)", dir_tok)
            steps = self.parse_expr()
            self._end_stmt()
            return MoveStmt(character=char_name, direction=dir_tok.value, steps=steps, line=line)

        if action.type == TT.EMOTE:
            emotion = self.expect(TT.IDENT).value
            self._end_stmt()
            return EmoteStmt(character=char_name, emotion=emotion, line=line)

        raise ParseError("Unknown character action", action)

    # ── control flow ──────────────────────
    def parse_do(self) -> DoStmt:
        line = self.cur().line
        self.expect(TT.DO)
        name = self.expect(TT.IDENT).value
        self._end_stmt()
        return DoStmt(task=name, line=line)

    def parse_let(self) -> LetStmt:
        line = self.cur().line
        self.expect(TT.LET)
        name = self.expect(TT.IDENT).value
        self.expect(TT.ASSIGN)
        val = self.parse_expr()
        self._end_stmt()
        return LetStmt(name=name, value=val, line=line)

    def parse_set(self) -> SetStmt:
        line = self.cur().line
        self.expect(TT.SET)
        name = self.expect(TT.IDENT).value
        self.expect(TT.ASSIGN)
        val = self.parse_expr()
        self._end_stmt()
        return SetStmt(name=name, value=val, line=line)

    def parse_print(self) -> PrintStmt:
        line = self.cur().line
        self.expect(TT.PRINT)
        val = self.parse_expr()
        self._end_stmt()
        return PrintStmt(value=val, line=line)

    def parse_if(self) -> IfStmt:
        line = self.cur().line
        self.expect(TT.IF)
        cond = self.parse_expr()
        self.expect(TT.COLON)
        self._end_stmt()
        then_body = self.parse_block()
        else_body = []
        self.skip_newlines()
        if self.match(TT.ELSE):
            self.advance()
            self.expect(TT.COLON)
            self._end_stmt()
            else_body = self.parse_block()
        return IfStmt(condition=cond, then_body=then_body, else_body=else_body, line=line)

    def parse_loop(self) -> LoopStmt:
        line = self.cur().line
        self.expect(TT.LOOP)
        count = self.parse_expr()
        self.expect(TT.COLON)
        self._end_stmt()
        body = self.parse_block()
        return LoopStmt(count=count, body=body, line=line)

    def parse_repeat(self) -> RepeatStmt:
        line = self.cur().line
        self.expect(TT.REPEAT)
        self.expect(TT.COLON)
        self._end_stmt()
        body = self.parse_block()
        # expect UNTIL <expr>
        self.skip_newlines()
        until_tok = self.cur()
        if until_tok.type != TT.IDENT or until_tok.value != "until":
            raise ParseError("Expected 'until' after repeat block", until_tok)
        self.advance()
        cond = self.parse_expr()
        self._end_stmt()
        return RepeatStmt(body=body, condition=cond, line=line)

    def parse_return(self) -> ReturnStmt:
        line = self.cur().line
        self.expect(TT.RETURN)
        val = self.parse_expr()
        self._end_stmt()
        return ReturnStmt(value=val, line=line)

    # ── expressions (Pratt-style precedence) ──
    PREC = {
        TT.OR: 1, TT.AND: 2,
        TT.EQ_EQ: 3, TT.BANG_EQ: 3,
        TT.LT: 4, TT.GT: 4, TT.LT_EQ: 4, TT.GT_EQ: 4,
        TT.PLUS: 5, TT.MINUS: 5,
        TT.STAR: 6, TT.SLASH: 6,
    }
    OP_NAMES = {
        TT.PLUS: "+", TT.MINUS: "-", TT.STAR: "*", TT.SLASH: "/",
        TT.EQ_EQ: "==", TT.BANG_EQ: "!=",
        TT.LT: "<", TT.GT: ">", TT.LT_EQ: "<=", TT.GT_EQ: ">=",
        TT.AND: "and", TT.OR: "or",
    }

    def parse_expr(self, min_prec=0) -> Any:
        left = self.parse_unary()
        while self.cur().type in self.PREC and self.PREC[self.cur().type] > min_prec:
            op_tok = self.advance()
            op = self.OP_NAMES[op_tok.type]
            right = self.parse_expr(self.PREC[op_tok.type])
            left = BinOp(op=op, left=left, right=right, line=op_tok.line)
        return left

    def parse_unary(self) -> Any:
        t = self.cur()
        if t.type == TT.NOT:
            self.advance()
            return UnaryOp(op="not", operand=self.parse_unary(), line=t.line)
        if t.type == TT.MINUS:
            self.advance()
            return UnaryOp(op="-", operand=self.parse_unary(), line=t.line)
        return self.parse_primary()

    def parse_primary(self) -> Any:
        t = self.cur()
        if t.type == TT.NUMBER:
            self.advance()
            return NumberLit(value=t.value, line=t.line)
        if t.type == TT.STRING:
            self.advance()
            return StringLit(value=t.value, line=t.line)
        if t.type == TT.IDENT:
            # Could be var or task-call-as-expr
            if self.peek().type == TT.LPAREN:
                name = self.advance().value
                self.expect(TT.LPAREN)
                self.expect(TT.RPAREN)
                return CallExpr(task=name, line=t.line)
            self.advance()
            return VarRef(name=t.value, line=t.line)
        if t.type == TT.LPAREN:
            self.advance()
            expr = self.parse_expr()
            self.expect(TT.RPAREN)
            return expr
        raise ParseError("Expected expression", t)

    def _end_stmt(self):
        """Consume trailing NEWLINE (or EOF). Allows optional trailing newline."""
        while self.cur().type == TT.NEWLINE:
            self.advance()


# ══════════════════════════════════════════
# PHASE 4 — SEMANTIC ANALYSER
# ══════════════════════════════════════════
# Walks the AST and checks:
#   • Characters declared before use
#   • Characters on-stage before actions
#   • Variables declared before use
#   • Tasks defined before called
#   • Direction validity
#   • Type compatibility (basic)

class SemanticError(Exception):
    def __init__(self, msg, line=0):
        super().__init__(f"🔴 SemanticError at L{line} — {msg}")

class SemanticAnalyser:
    VALID_DIRECTIONS = {"LEFT", "RIGHT", "UP", "DOWN"}
    VALID_EMOTIONS   = {"happy", "sad", "angry", "scared", "surprised", "thinking", "wave", "jump"}

    def __init__(self):
        self.characters: Dict[str, dict] = {}   # name → {on_stage}
        self.variables: Dict[str, str]   = {}   # name → "num"|"str"
        self.tasks:     set              = set()
        self.scene: Optional[str]        = None
        self.warnings:  List[str]        = []
        self.current_task: Optional[str] = None
        self.in_task_body: bool          = False  # skip on_stage checks inside tasks

    def analyse(self, program: Program):
        # Pre-pass: collect all task names so forward-calls are ok
        for node in program.body:
            if isinstance(node, TaskDecl):
                self.tasks.add(node.name)
        for node in program.body:
            self._visit(node)

    def _visit(self, node: ASTNode):
        method = f"_visit_{type(node).__name__}"
        visitor = getattr(self, method, self._generic_visit)
        visitor(node)

    def _generic_visit(self, node):
        pass

    def _visit_SceneDecl(self, n: SceneDecl):
        if self.scene:
            self.warnings.append(f"L{n.line}: Scene redeclared (was '{self.scene}', now '{n.name}')")
        self.scene = n.name

    def _visit_CharacterDecl(self, n: CharacterDecl):
        if n.name in self.characters:
            raise SemanticError(f"Character '{n.name}' already declared", n.line)
        self.characters[n.name] = {"on_stage": False}

    def _visit_TaskDecl(self, n: TaskDecl):
        # Tasks execute at call-time, not definition-time, so we cannot know
        # which characters are on stage when the task runs. We still check
        # declarations and variable usage, but skip on_stage enforcement.
        saved_task    = self.current_task
        saved_in_task = self.in_task_body
        self.current_task  = n.name
        self.in_task_body  = True
        for stmt in n.body:
            self._visit(stmt)
        self.current_task  = saved_task
        self.in_task_body  = saved_in_task

    def _visit_EnterStmt(self, n: EnterStmt):
        self._require_declared(n.character, n.line)
        if not self.in_task_body:
            if self.characters[n.character]["on_stage"]:
                self.warnings.append(f"L{n.line}: '{n.character}' is already on stage")
            self.characters[n.character]["on_stage"] = True

    def _visit_ExitStmt(self, n: ExitStmt):
        self._require_declared(n.character, n.line)
        if not self.in_task_body:
            if not self.characters[n.character]["on_stage"]:
                self.warnings.append(f"L{n.line}: '{n.character}' exits but wasn't on stage")
            self.characters[n.character]["on_stage"] = False

    def _visit_SayStmt(self, n: SayStmt):
        if self.in_task_body:
            self._require_declared(n.character, n.line)
        else:
            self._require_on_stage(n.character, n.line)

    def _visit_MoveStmt(self, n: MoveStmt):
        if self.in_task_body:
            self._require_declared(n.character, n.line)
        else:
            self._require_on_stage(n.character, n.line)
        if n.direction not in self.VALID_DIRECTIONS:
            raise SemanticError(f"Invalid direction '{n.direction}'", n.line)
        self._check_expr(n.steps, n.line)

    def _visit_WaitStmt(self, n: WaitStmt):
        self._check_expr(n.duration, n.line)

    def _visit_EmoteStmt(self, n: EmoteStmt):
        if self.in_task_body:
            self._require_declared(n.character, n.line)
        else:
            self._require_on_stage(n.character, n.line)
        if n.emotion not in self.VALID_EMOTIONS:
            self.warnings.append(f"L{n.line}: Unknown emotion '{n.emotion}'. Known: {self.VALID_EMOTIONS}")

    def _visit_DoStmt(self, n: DoStmt):
        if n.task not in self.tasks:
            raise SemanticError(f"Undefined task '{n.task}'", n.line)

    def _visit_LetStmt(self, n: LetStmt):
        if n.name in self.variables:
            raise SemanticError(f"Variable '{n.name}' already declared (use 'set' to update)", n.line)
        inferred = self._infer_type(n.value)
        self.variables[n.name] = inferred

    def _visit_SetStmt(self, n: SetStmt):
        if n.name not in self.variables:
            raise SemanticError(f"Variable '{n.name}' not declared (use 'let' to declare)", n.line)
        self._check_expr(n.value, n.line)

    def _visit_PrintStmt(self, n: PrintStmt):
        self._check_expr(n.value, n.line)

    def _visit_IfStmt(self, n: IfStmt):
        self._check_expr(n.condition, n.line)
        for s in n.then_body: self._visit(s)
        for s in n.else_body: self._visit(s)

    def _visit_LoopStmt(self, n: LoopStmt):
        self._check_expr(n.count, n.line)
        for s in n.body: self._visit(s)

    def _visit_RepeatStmt(self, n: RepeatStmt):
        for s in n.body: self._visit(s)
        self._check_expr(n.condition, n.line)

    def _visit_ReturnStmt(self, n: ReturnStmt):
        if not self.current_task:
            raise SemanticError("'return' outside of a task", n.line)
        self._check_expr(n.value, n.line)

    # ── helpers ───────────────────────────
    def _require_declared(self, name: str, line: int):
        if name not in self.characters:
            raise SemanticError(f"Character '{name}' not declared", line)

    def _require_on_stage(self, name: str, line: int):
        self._require_declared(name, line)
        if not self.characters[name]["on_stage"]:
            raise SemanticError(f"Character '{name}' is not on stage yet (use ENTER {name})", line)

    def _check_expr(self, expr, line: int):
        if isinstance(expr, VarRef):
            if expr.name not in self.variables:
                raise SemanticError(f"Undefined variable '{expr.name}'", line)
        elif isinstance(expr, CallExpr):
            if expr.task not in self.tasks:
                raise SemanticError(f"Undefined task '{expr.task}'", line)
        elif isinstance(expr, BinOp):
            self._check_expr(expr.left, line)
            self._check_expr(expr.right, line)
        elif isinstance(expr, UnaryOp):
            self._check_expr(expr.operand, line)

    def _infer_type(self, expr) -> str:
        if isinstance(expr, NumberLit): return "num"
        if isinstance(expr, StringLit): return "str"
        if isinstance(expr, VarRef):
            return self.variables.get(expr.name, "any")
        return "any"


# ══════════════════════════════════════════
# PHASE 5 — INTERMEDIATE REPRESENTATION (IR)
# ══════════════════════════════════════════
# Three-Address Code (TAC) / flat instruction list.
# Each IRInstr has an opcode + up to 3 operands.
# This is simpler to optimize than the tree.

@dataclass
class IRInstr:
    op:   str           # Opcode representing the instruction type (e.g., 'STORE', 'BINOP')
    dst:  Optional[str] = None  # Destination variable or temporary where the result is stored
    src1: Any           = None  # First source operand (variable, constant, temporary, or character name)
    src2: Any           = None  # Second source operand (optional, for binary ops or extra args)

    def __repr__(self):
        parts = [self.op]  # Start the string representation with the opcode
        if self.dst:  parts.append(f"dst={self.dst}")  # Append destination if it exists
        if self.src1 is not None: parts.append(f"src1={self.src1!r}")  # Append source 1 if it exists
        if self.src2 is not None: parts.append(f"src2={self.src2!r}")  # Append source 2 if it exists
        return "  " + " | ".join(parts)  # Join all parts with a pipe character and add indentation


class IRGenerator:
    """
    ╔═══════════════════════════════════════════════════════════════╗
    ║  PHASE 5 IMPLEMENTATION: LOWERING AST → THREE-ADDRESS CODE  ║
    ║                                                               ║
    ║  PURPOSE: Convert high-level AST nodes into simple,          ║
    ║  linear IR instructions (IRInstr) that are easy to           ║
    ║  analyze and optimize.                                       ║
    ║                                                               ║
    ║  KEY TRANSFORMATION:                                         ║
    ║  AST (tree, nested)  →  IR (linear, flat)                   ║
    ║  Example: (a + b) * c  →  t1 = a + b; t2 = t1 * c          ║
    ╚═══════════════════════════════════════════════════════════════╝
    """

    def __init__(self):
        self.instrs: List[IRInstr] = []  # Initialize an empty list to hold the generated IR instructions
        self._tmp = 0      # Counter for fresh temporaries (t1, t2, ...) used to generate unique names
        self._label = 0    # Counter for fresh labels (L1, L2, ...) used to generate unique jump targets

    def fresh_tmp(self) -> str:
        """Generate a unique temporary variable name (e.g., _t1, _t2, _t3)
        Used to hold intermediate expression results."""
        self._tmp += 1     # Increment the temporary counter to ensure uniqueness
        return f"_t{self._tmp}"  # Return the new temporary variable name as a string

    def fresh_label(self) -> str:
        """Generate a unique label name (e.g., L1, L2, L3)
        Used as jump targets for if/loop control flow."""
        self._label += 1   # Increment the label counter to ensure uniqueness
        return f"L{self._label}" # Return the new label name as a string

    def emit(self, op, dst=None, src1=None, src2=None):
        """Emit an IR instruction to the output stream.

        Parameters:
        - op: opcode (e.g., "LOAD_CONST", "BINOP", "STORE")
        - dst: destination (where result goes)
        - src1: first operand
        - src2: second operand
        """
        self.instrs.append(IRInstr(op=op, dst=dst, src1=src1, src2=src2)) # Create a new IRInstr and append it to the instruction list

    def generate(self, program: Program) -> List[IRInstr]:
        """
        MAIN ENTRY POINT FOR IR GENERATION

        Two-phase approach:
        1. TASK HOISTING: Emit all task definitions first with labels
           This ensures forward references to tasks are resolved.
        2. MAIN BODY: Emit the rest of the program

        Why hoist tasks?
        If you write: do my_task
                      task my_task: ...
        Without hoisting, when we encounter 'do my_task', the label
        doesn't exist yet. Hoisting ensures the label is already there.
        """
        # Phase 1: TASK HOISTING - emit task definitions first
        tasks = [n for n in program.body if isinstance(n, TaskDecl)] # Extract all task declarations from the program body
        rest  = [n for n in program.body if not isinstance(n, TaskDecl)] # Extract everything else (the main program body)

        for task in tasks: # Iterate over all extracted task declarations
            self._lower_task(task)  # Emits FUNC_BEGIN, body, FUNC_END for each task to the IR

        # Phase 2: MAIN SECTION - emit the rest
        self.emit("SECTION", src1="main")  # Mark start of main code execution in the IR
        for node in rest: # Iterate over all remaining non-task nodes
            self._lower(node) # Lower each top-level statement into IR instructions
        self.emit("HALT")  # Emit a HALT instruction to mark the end of execution
        return self.instrs # Return the complete list of generated IR instructions

    # ── lower dispatch ────────────────────
    def _lower(self, node: ASTNode):
        method = f"_lower_{type(node).__name__}" # Construct the method name dynamically based on node type
        fn = getattr(self, method, None) # Retrieve the corresponding lowering method from the class
        if fn: # If a specific lowering method exists
            fn(node) # Call the lowering method with the current node
        else: # If no method was found for this AST node type
            raise Exception(f"IRGenerator: no lowering for {type(node).__name__}") # Raise an exception indicating unsupported node

    def _lower_SceneDecl(self, n: SceneDecl):
        self.emit("SET_SCENE", src1=n.name) # Emit instruction to set the active scene

    def _lower_CharacterDecl(self, n: CharacterDecl):
        self.emit("DECL_CHAR", src1=n.name) # Emit instruction to declare a new character

    def _lower_task(self, n: TaskDecl):
        self.emit("FUNC_BEGIN", src1=n.name) # Emit instruction marking the start of a function/task
        for stmt in n.body: # Iterate through each statement inside the task's body
            self._lower(stmt) # Lower each statement into IR instructions
        self.emit("FUNC_END", src1=n.name) # Emit instruction marking the end of the function/task

    def _lower_TaskDecl(self, n: TaskDecl):
        self._lower_task(n) # Forward to the helper task lowering method

    def _lower_EnterStmt(self, n: EnterStmt):
        self.emit("ENTER", src1=n.character) # Emit instruction for a character to enter the stage

    def _lower_ExitStmt(self, n: ExitStmt):
        self.emit("EXIT", src1=n.character) # Emit instruction for a character to exit the stage

    def _lower_SayStmt(self, n: SayStmt):
        self.emit("SAY", src1=n.character, src2=n.text) # Emit instruction for a character to speak text

    def _lower_MoveStmt(self, n: MoveStmt):
        steps_tmp = self._lower_expr(n.steps) # Lower the expression for the number of steps into a temporary
        self.emit("MOVE", src1=n.character, src2=n.direction, dst=steps_tmp) # Emit the MOVE instruction using the character, direction, and step count

    def _lower_WaitStmt(self, n: WaitStmt):
        dur_tmp = self._lower_expr(n.duration) # Lower the wait duration expression into a temporary
        self.emit("WAIT", src1=dur_tmp) # Emit instruction to pause execution for the duration

    def _lower_EmoteStmt(self, n: EmoteStmt):
        self.emit("EMOTE", src1=n.character, src2=n.emotion) # Emit instruction for a character to show an emotion

    def _lower_DoStmt(self, n: DoStmt):
        self.emit("CALL", src1=n.task) # Emit instruction to call a previously defined task

    def _lower_LetStmt(self, n: LetStmt):
        tmp = self._lower_expr(n.value) # Lower the value expression into a temporary variable
        self.emit("STORE", dst=n.name, src1=tmp) # Emit instruction to store the temporary value into the named variable

    def _lower_SetStmt(self, n: SetStmt):
        tmp = self._lower_expr(n.value) # Lower the new value expression into a temporary variable
        self.emit("STORE", dst=n.name, src1=tmp) # Emit instruction to update the named variable with the new value

    def _lower_PrintStmt(self, n: PrintStmt):
        tmp = self._lower_expr(n.value) # Lower the print argument expression into a temporary
        self.emit("PRINT", src1=tmp) # Emit instruction to print the value of the temporary

    def _lower_IfStmt(self, n: IfStmt):
        cond_tmp = self._lower_expr(n.condition) # Lower the condition expression into a temporary
        else_lbl = self.fresh_label() # Generate a fresh label for the 'else' branch
        end_lbl  = self.fresh_label() # Generate a fresh label for the end of the 'if' statement
        self.emit("JMP_FALSE", src1=cond_tmp, dst=else_lbl) # Jump to 'else' label if the condition is false
        for s in n.then_body: self._lower(s) # Lower all statements in the 'then' block
        self.emit("JMP", dst=end_lbl) # Jump to the end label to skip the 'else' block
        self.emit("LABEL", src1=else_lbl) # Emit the label for the start of the 'else' block
        for s in n.else_body: self._lower(s) # Lower all statements in the 'else' block
        self.emit("LABEL", src1=end_lbl) # Emit the label for the end of the entire 'if' structure

    def _lower_LoopStmt(self, n: LoopStmt):
        count_tmp = self._lower_expr(n.count) # Lower the loop count expression into a temporary
        iter_var  = self.fresh_tmp() # Generate a temporary to act as the loop iterator variable
        zero_tmp  = self.fresh_tmp() # Generate a temporary to hold the constant 0
        one_tmp   = self.fresh_tmp() # Generate a temporary to hold the constant 1
        loop_lbl  = self.fresh_label() # Generate a label for the start of the loop body
        end_lbl   = self.fresh_label() # Generate a label for the end of the loop
        # Always use LOAD_CONST so iter_var is initialised via a proper tmp.
        # Bare int literals as src1 to STORE confuse DSE and _resolve.
        self.emit("LOAD_CONST", dst=zero_tmp, src1=0.0) # Load the constant 0 into zero_tmp
        self.emit("STORE",      dst=iter_var, src1=zero_tmp) # Initialize the iterator variable to 0
        self.emit("LABEL",      src1=loop_lbl) # Emit the label for the top of the loop
        cmp_tmp = self.fresh_tmp() # Generate a temporary to hold the result of the comparison
        self.emit("BINOP",      dst=cmp_tmp, src1=iter_var, src2=(count_tmp, "<")) # Compare iterator with the total count
        self.emit("JMP_FALSE",  src1=cmp_tmp, dst=end_lbl) # If iterator >= count, exit the loop
        for s in n.body: # Iterate over all statements in the loop body
            self._lower(s) # Lower each statement in the loop body
        inc_tmp = self.fresh_tmp() # Generate a temporary to hold the incremented value
        self.emit("LOAD_CONST", dst=one_tmp, src1=1.0) # Load the constant 1 into one_tmp
        self.emit("BINOP",      dst=inc_tmp, src1=iter_var, src2=(one_tmp, "+")) # Add 1 to the iterator variable
        self.emit("STORE",      dst=iter_var, src1=inc_tmp) # Store the incremented value back into the iterator
        self.emit("JMP",        dst=loop_lbl) # Jump back to the top of the loop for the next iteration
        self.emit("LABEL",      src1=end_lbl) # Emit the label marking the end of the loop

    def _lower_RepeatStmt(self, n: RepeatStmt):
        loop_lbl = self.fresh_label() # Generate a label for the top of the repeat block
        self.emit("LABEL", src1=loop_lbl) # Emit the loop start label
        for s in n.body: self._lower(s) # Lower all statements inside the repeat block
        cond_tmp = self._lower_expr(n.condition) # Lower the termination condition into a temporary
        self.emit("JMP_FALSE", src1=cond_tmp, dst=loop_lbl) # Jump back to the top if the condition is still false

    def _lower_ReturnStmt(self, n: ReturnStmt):
        val_tmp = self._lower_expr(n.value) # Lower the return value expression into a temporary
        self.emit("RETURN", src1=val_tmp) # Emit instruction to return the computed temporary

    # ════════════════════════════════════════════════════════════
    # EXPRESSION LOWERING: Breaking nested expressions into flat IR
    # ════════════════════════════════════════════════════════════
    # Recursively processes expression AST nodes and emits IR instructions
    # to compute their values into temporaries.
    #
    # PRINCIPLE: Each expression returns the name of a temporary holding
    # its result. This ensures proper sequentialization of computations.
    #
    # EXAMPLE:
    # Input AST:  (a + b) * 2
    # Output IR:
    #   LOAD_VAR a, _t1
    #   LOAD_VAR b, _t2
    #   BINOP _t1, (_t2, "+"), _t3
    #   LOAD_CONST 2, _t4
    #   BINOP _t3, (_t4, "*"), _t5
    # Returns: "_t5" (holds the result of the entire expression)

    def _lower_expr(self, expr) -> str:
        """Recursively lower an expression AST node to IR.
        Returns the name of the temporary holding the result."""

        if isinstance(expr, NumberLit):
            # Literal number: load it into a fresh temporary
            tmp = self.fresh_tmp() # Get a fresh temporary name for the number literal
            self.emit("LOAD_CONST", dst=tmp, src1=expr.value) # Emit instruction to load the numeric constant into the temporary
            return tmp # Return the temporary name that holds the result

        if isinstance(expr, StringLit):
            # Literal string: load it into a fresh temporary
            tmp = self.fresh_tmp() # Get a fresh temporary name for the string literal
            self.emit("LOAD_CONST", dst=tmp, src1=expr.value) # Emit instruction to load the string constant into the temporary
            return tmp # Return the temporary name that holds the result

        if isinstance(expr, VarRef):
            # Variable reference: load from environment into a temporary
            tmp = self.fresh_tmp() # Get a fresh temporary name for the variable reference
            self.emit("LOAD_VAR", dst=tmp, src1=expr.name) # Emit instruction to load the variable's value from the environment
            return tmp # Return the temporary name holding the loaded variable value

        if isinstance(expr, BinOp):
            # Binary operation (e.g., a + b, x * y)
            # STRATEGY: Evaluate left and right operands recursively,
            # then emit the BINOP instruction.
            l = self._lower_expr(expr.left)    # Recursively lower the left operand and get its temporary
            r = self._lower_expr(expr.right)   # Recursively lower the right operand and get its temporary
            tmp = self.fresh_tmp() # Get a fresh temporary name for the result of the binary operation
            # Emit: dst = l OP r
            self.emit("BINOP", dst=tmp, src1=l, src2=(r, expr.op)) # Emit the binary operation instruction with left, right, and operator
            return tmp # Return the temporary name holding the operation result

        if isinstance(expr, UnaryOp):
            # Unary operation (e.g., -x, not y)
            v = self._lower_expr(expr.operand)  # Recursively lower the operand to get its temporary
            tmp = self.fresh_tmp() # Get a fresh temporary for the unary operation result
            self.emit("UNOP", dst=tmp, src1=v, src2=expr.op) # Emit the unary operation instruction applying the operator
            return tmp # Return the temporary holding the result

        if isinstance(expr, CallExpr):
            # Function/task call expression
            tmp = self.fresh_tmp() # Get a fresh temporary to hold the function's return value
            self.emit("CALL_EXPR", dst=tmp, src1=expr.task) # Emit the task call instruction
            return tmp # Return the temporary holding the function's output

        raise Exception(f"IRGenerator: unknown expr {type(expr).__name__}") # Error out if an unknown expression type is encountered


# ══════════════════════════════════════════
# PHASE 6 — IR OPTIMIZER
# ══════════════════════════════════════════
# Passes applied to the flat IR list:
#   1. Constant Folding  — evaluate BINOP/UNOP on two constants at compile time
#   2. Dead Store Elim  — remove STORE to a tmp that's never LOADed
#   3. Peephole         — collapse LOAD_CONST + STORE into a single CONST_STORE

class IROptimizer:
    """
    ╔═══════════════════════════════════════════════════════════════╗
    ║  PHASE 6 IMPLEMENTATION: THREE-PASS IR OPTIMIZATION         ║
    ║                                                               ║
    ║  PURPOSE: Improve the IR by eliminating redundant            ║
    ║  computation without changing program semantics.             ║
    ║                                                               ║
    ║  THE THREE PASSES:                                           ║
    ║  1. Constant Folding: Pre-compute 5 + 3 → 8 at compile-time ║
    ║  2. Dead Store Elim: Remove stores to variables never read  ║
    ║  3. Peephole: Fuse local patterns (LOAD_CONST; WAIT)        ║
    ║                                                               ║
    ║  BENEFIT: Faster execution, smaller IR, cleaner code        ║
    ║  GUARANTEE: All optimizations are semantics-preserving      ║
    ╚═══════════════════════════════════════════════════════════════╝
    """

    def __init__(self, verbose=False):
        self.verbose = verbose

    def run(self, instrs: List[IRInstr]) -> List[IRInstr]:
        """Run all three optimization passes in sequence.

        The passes are applied in order:
        1. Constant Folding might create dead stores → Dead Store Elim catches them
        2. Dead Store Elim removes unused temporaries → Peephole can then fuse
        3. Peephole applies local patterns

        Output: Optimized IR that is functionally equivalent to input
        but faster and more compact.
        """
        passes = [
            ("Constant Folding",  self._constant_folding), # Register the Constant Folding pass
            ("Dead Store Elim",   self._dead_store_elim),  # Register the Dead Store Elimination pass
            ("Peephole",          self._peephole),         # Register the Peephole Optimization pass
        ]
        for name, fn in passes: # Iterate over each optimization pass sequentially
            before = len(instrs) # Record the number of instructions before the pass
            instrs = fn(instrs) # Execute the optimization pass on the instruction list
            after  = len(instrs) # Record the number of instructions after the pass
            if self.verbose: # If verbose mode is enabled, print optimization stats
                print(f"  ✦ {name}: {before} → {after} instructions") # Display the pass name and instruction counts
        return instrs # Return the fully optimized list of instructions

    # ════════════════════════════════════════════════════════════
    # PASS 1: CONSTANT FOLDING
    # ════════════════════════════════════════════════════════════
    # PURPOSE: Evaluate operations on constants at compile-time
    #
    # WHEN APPLIED:
    # If IR has: LOAD_CONST 10, _t1
    #            LOAD_CONST 5, _t2
    #            BINOP _t1, (_t2, "+"), _t3
    # We recognize _t1 and _t2 are constants (10 and 5),
    # compute 10 + 5 = 15 at compile-time,
    # replace with: LOAD_CONST 15, _t3
    #
    # BENEFIT: Avoids runtime arithmetic on constants

    def _constant_folding(self, instrs: List[IRInstr]) -> List[IRInstr]:
        const_map: Dict[str, Any] = {}  # Dictionary to track known constant values of temporaries (tmp → literal value)
        result = [] # List to accumulate the optimized instructions
        for instr in instrs: # Iterate through each instruction in the IR
            if instr.op == "LOAD_CONST": # Check if the instruction is loading a constant
                const_map[instr.dst] = instr.src1 # Record the constant value in the map for this destination
                result.append(instr) # Keep the LOAD_CONST instruction in the IR
            elif instr.op == "BINOP": # Check if it's a binary operation
                rhs_tmp, op = instr.src2 # Unpack the right-hand side temporary and operator
                lv = const_map.get(instr.src1) # Try to get a known constant value for the left-hand operand
                rv = const_map.get(rhs_tmp) # Try to get a known constant value for the right-hand operand
                if lv is not None and rv is not None and isinstance(lv, (int, float)) and isinstance(rv, (int, float)): # Ensure both are numbers
                    folded = self._fold(lv, rv, op) # Attempt to pre-compute the math operation at compile time
                    if folded is not None: # If the math operation was successfully computed
                        new_instr = IRInstr("LOAD_CONST", dst=instr.dst, src1=folded) # Create a new instruction that directly loads the computed result
                        const_map[instr.dst] = folded # Update our tracking map with the new folded result
                        result.append(new_instr) # Add the simplified LOAD_CONST instead of the BINOP
                        continue # Skip adding the original BINOP instruction
                result.append(instr) # If it couldn't be folded, keep the original BINOP instruction
            elif instr.op == "UNOP": # Check if it's a unary operation
                v = const_map.get(instr.src1) # Check if the operand is a known constant
                if v is not None and isinstance(v, (int, float)): # Ensure the operand is a numeric constant
                    if instr.src2 == "-": # If the unary operator is negation
                        folded = -v # Compute the negative value at compile time
                        const_map[instr.dst] = folded # Record the computed negative value
                        result.append(IRInstr("LOAD_CONST", dst=instr.dst, src1=folded)) # Replace the UNOP with a direct LOAD_CONST
                        continue # Skip appending the original UNOP
                result.append(instr) # If it couldn't be folded, keep the original UNOP
            else: # For all other instruction types
                result.append(instr) # Just append them without changes
        return result # Return the IR list with constants folded

    def _fold(self, a, b, op):
        try: # Use a try-except block to safely attempt the math operation
            if op == "+":  return a + b # Return sum for addition
            if op == "-":  return a - b # Return difference for subtraction
            if op == "*":  return a * b # Return product for multiplication
            if op == "/":  return a / b if b != 0 else None # Return quotient, avoiding division by zero
            if op == "==": return float(a == b) # Return 1.0 for true equality, 0.0 for false
            if op == "!=": return float(a != b) # Return 1.0 for inequality, 0.0 otherwise
            if op == "<":  return float(a < b)  # Return 1.0 if strictly less, 0.0 otherwise
            if op == ">":  return float(a > b)  # Return 1.0 if strictly greater, 0.0 otherwise
            if op == "<=": return float(a <= b) # Return 1.0 if less than or equal, 0.0 otherwise
            if op == ">=": return float(a >= b) # Return 1.0 if greater than or equal, 0.0 otherwise
        except: # Catch any potential runtime errors during compile-time computation
            pass # Ignore errors and fall through to returning None
        return None # Return None if the operator is unrecognized or calculation failed

    # ════════════════════════════════════════════════════════════
    # PASS 2: DEAD STORE ELIMINATION
    # ════════════════════════════════════════════════════════════
    # PURPOSE: Remove STORE instructions whose results are never read
    #
    # MOTIVATION: A store is "dead" if:
    # 1. A temporary is stored, then overwritten before being read
    # 2. A temporary is stored but never subsequently read
    #
    # WHEN APPLIED:
    # If IR has:  LOAD_CONST 99, _t1
    #             STORE _x, _t1        ← Dead: x overwritten next
    #             LOAD_CONST 42, _t2
    #             STORE _x, _t2        ← Only this store matters
    # We eliminate the first STORE because _x is overwritten.
    #
    # ALGORITHM:
    # 1. Scan IR to find all temporaries that are READ (used as operands)
    # 2. Scan again and remove STOREs to temporaries not in the READ set
    #
    # BENEFIT: Reduces memory operations, cleans up IR

    def _dead_store_elim(self, instrs: List[IRInstr]) -> List[IRInstr]:
        """
        STEP 1: Build a set of temporaries that are actually USED
        A temporary is "used" if it appears as an operand in any instruction.
        """
        # Collect all tmps used as operands (sources).
        # MOVE is special: its dst field holds the steps tmp (it is a USE, not a define).
        # WAIT's src1 is always a use.
        # Loop counter tmps appear in BINOP src2 tuples.
        used: set = set() # Set to keep track of all temporaries that are read as inputs
        for instr in instrs: # First pass: scan all instructions to find used temporaries
            # src1 uses
            if isinstance(instr.src1, str) and instr.src1.startswith("_t"): # If src1 is a temporary string
                used.add(instr.src1) # Mark this temporary as used
            # src2 uses — plain string or (tmp, op) tuple
            if isinstance(instr.src2, tuple): # If src2 is a tuple (used in BINOP)
                tmp, _ = instr.src2 # Unpack the temporary from the operator tuple
                if isinstance(tmp, str) and tmp.startswith("_t"): # If the tuple contains a temporary
                    used.add(tmp) # Mark the temporary as used
            elif isinstance(instr.src2, str) and instr.src2.startswith("_t"): # If src2 is a raw temporary string
                used.add(instr.src2) # Mark it as used
            # MOVE: dst is actually a USE (it holds the steps tmp)
            if instr.op == "MOVE" and isinstance(instr.dst, str) and instr.dst.startswith("_t"): # If the instruction is a MOVE, its destination is treated as a use
                used.add(instr.dst) # Mark the steps temporary as used
            # STORE: src1 may be a tmp name (loop counter init path)
            if instr.op == "STORE" and isinstance(instr.src1, str) and instr.src1.startswith("_t"): # Check if a variable store is reading from a temporary
                used.add(instr.src1) # Mark the source temporary as used

        result = [] # Create a list for the final instructions after removing dead stores
        for instr in instrs: # Second pass: keep only the instructions that have a side-effect or write to a 'used' temporary
            # Only eliminate a STORE/LOAD_CONST/BINOP whose dst tmp is never read.
            # Never eliminate MOVE (its dst is a use), WAIT, or any side-effect op.
            if (instr.op in ("LOAD_CONST", "BINOP", "UNOP", "LOAD_VAR") # If the instruction is side-effect-free (pure computation/load)
                    and instr.dst # And it has a destination
                    and instr.dst.startswith("_t") # And the destination is a temporary variable
                    and instr.dst not in used): # And this destination temporary was NEVER added to our 'used' set
                continue  # genuinely dead — skip # Skip adding it to the result because its output is never used
            result.append(instr) # Otherwise, the instruction is needed; append it to the result
        return result # Return the pruned list of instructions

    # ════════════════════════════════════════════════════════════
    # PASS 3: PEEPHOLE OPTIMIZATION
    # ════════════════════════════════════════════════════════════
    # PURPOSE: Apply local pattern transformations to optimize
    #          small instruction sequences
    #
    # THE PATTERNS WE MATCH:
    # 1. LOAD_CONST _t1, X  ;  WAIT _t1  →  WAIT_CONST X
    #    (Why? Skip the intermediate temporary)
    #
    # APPROACH: Scan IR with a 2-instruction lookahead window.
    # When we see a pattern match, fuse the instructions.
    #
    # BENEFIT: Catches local inefficiencies that other passes miss.
    # COST: Single pass, O(n) complexity.

    def _peephole(self, instrs: List[IRInstr]) -> List[IRInstr]:
        """Slide a 2-instruction window over the IR and look for patterns to optimize."""
        result = [] # Initialize a list for the optimized instruction sequence
        i = 0 # Pointer to track our position in the instruction list
        while i < len(instrs): # Iterate until we process all instructions
            cur = instrs[i] # The current instruction in the window
            nxt = instrs[i+1] if i+1 < len(instrs) else None # The next instruction in the window (if any)

            # PATTERN 1: Load constant, immediately use in WAIT
            # Before: LOAD_CONST _t1, 2
            #         WAIT _t1
            # After:  WAIT_CONST 2
            if cur.op == "LOAD_CONST" and nxt and nxt.op == "WAIT" and nxt.src1 == cur.dst: # Match LOAD_CONST immediately followed by WAIT on the loaded temporary
                # Fuse: emit WAIT_CONST with the constant value directly
                result.append(IRInstr("WAIT_CONST", src1=cur.src1)) # Combine them into a single WAIT_CONST instruction
                i += 2  # Skip both instructions # Advance the pointer by 2 since we consumed two instructions
                continue # Move to the next iteration of the loop

            # (MOVE_CONST fusion removed — MOVE dst encodes the steps tmp,
            #  fusing it here would destroy the who/dir/steps mapping.)

            # DEFAULT: No pattern matched, keep the instruction
            result.append(cur) # If no pattern matched, keep the current instruction unaltered
            i += 1 # Advance pointer by 1 to inspect the next instruction
        return result # Return the final peephole-optimized instructions


# ══════════════════════════════════════════
# PHASE 7 — CODE GENERATOR
# ══════════════════════════════════════════
# Interprets optimized IR and produces:
#   • Runtime execution (animation actions list)
#   • JSON output for the Animator

class RuntimeError_(Exception):
    def __init__(self, msg):
        super().__init__(f"🔴 RuntimeError — {msg}")

class CodeGenerator:
    def __init__(self):
        self.actions: List[dict]  = []
        self.env:     Dict[str, Any] = {}   # variables
        self.scene:   Optional[str] = None
        self.characters: Dict[str, bool] = {}   # name → on_stage
        self.tasks:   Dict[str, List[IRInstr]] = {}
        self.return_val: Any = None

    def execute(self, instrs: List[IRInstr]) -> dict:
        # First pass: collect task definitions
        i = 0
        while i < len(instrs):
            ins = instrs[i]
            if ins.op == "FUNC_BEGIN":
                task_name = ins.src1
                body = []
                i += 1
                while i < len(instrs) and not (instrs[i].op == "FUNC_END" and instrs[i].src1 == task_name):
                    body.append(instrs[i])
                    i += 1
                self.tasks[task_name] = body
            i += 1

        # Second pass: execute main section
        in_main = False
        main_instrs = []
        for ins in instrs:
            if ins.op == "SECTION" and ins.src1 == "main":
                in_main = True
                continue
            if in_main and ins.op not in ("FUNC_BEGIN", "FUNC_END"):
                main_instrs.append(ins)

        self._run(main_instrs)
        return {
            "scene": self.scene,
            "characters": list(self.characters.keys()),
            "actions": self.actions,
            "metadata": {
                "compiler": "Parsia v1.0",
                "actionCount": len(self.actions),
                "characterCount": len(self.characters)
            }
        }

    def _run(self, instrs: List[IRInstr]):
        """Execute a list of IR instructions. Handles jumps via index."""
        # Build label map
        label_map: Dict[str, int] = {}
        for idx, ins in enumerate(instrs):
            if ins.op == "LABEL":
                label_map[ins.src1] = idx

        ip = 0
        while ip < len(instrs):
            ins = instrs[ip]
            ip += 1

            if ins.op == "HALT" or ins.op == "FUNC_BEGIN" or ins.op == "FUNC_END":
                break

            elif ins.op == "SECTION":
                pass

            elif ins.op == "LABEL":
                pass

            elif ins.op == "SET_SCENE":
                if self.scene is not None and ins.src1 != self.scene:
                    # Emit a scene_change action for mid-story scene transitions
                    self.actions.append({"type": "scene_change", "scene": ins.src1})
                    print(f"  🎬 Scene change: {self.scene} → {ins.src1}")
                self.scene = ins.src1
                print(f"  🎬 Scene: {self.scene}")

            elif ins.op == "DECL_CHAR":
                self.characters[ins.src1] = False
                print(f"  👤 Declared: {ins.src1}")

            elif ins.op == "ENTER":
                self.characters[ins.src1] = True
                self.actions.append({"type": "enter", "who": ins.src1})
                print(f"  🚪 ENTER: {ins.src1}")

            elif ins.op == "EXIT":
                self.characters[ins.src1] = False
                self.actions.append({"type": "exit", "who": ins.src1})
                print(f"  🚶 EXIT: {ins.src1}")

            elif ins.op == "SAY":
                self.actions.append({"type": "say", "who": ins.src1, "text": ins.src2})
                print(f"  💬 SAY: {ins.src1} → \"{ins.src2}\"")

            elif ins.op == "MOVE":
                # Encoding: src1=character  src2=direction  dst=steps_tmp
                who       = ins.src1
                direction = ins.src2
                steps     = int(self._resolve(ins.dst))
                self.actions.append({"type": "move", "who": who, "dir": direction, "steps": steps})
                print(f"  🚶 MOVE: {who} {direction} {steps}")

            elif ins.op in ("WAIT", "WAIT_CONST"):
                dur = ins.src1 if ins.op == "WAIT_CONST" else self._resolve(ins.src1)
                self.actions.append({"type": "wait", "duration": dur})
                print(f"  ⏸️  WAIT: {dur}s")

            elif ins.op == "EMOTE":
                self.actions.append({"type": "emote", "who": ins.src1, "emotion": ins.src2})
                print(f"  🎭 EMOTE: {ins.src1} → {ins.src2}")

            elif ins.op == "LOAD_CONST":
                self.env[ins.dst] = ins.src1

            elif ins.op == "LOAD_VAR":
                if ins.src1 not in self.env:
                    raise RuntimeError_(f"Undefined variable '{ins.src1}'")
                self.env[ins.dst] = self.env[ins.src1]

            elif ins.op == "STORE":
                val = self.env.get(ins.src1, ins.src1)
                self.env[ins.dst] = val

            elif ins.op == "BINOP":
                rhs_tmp, op = ins.src2
                lv = self._resolve(ins.src1)
                rv = self._resolve(rhs_tmp)
                self.env[ins.dst] = self._apply_op(lv, rv, op)

            elif ins.op == "UNOP":
                v = self._resolve(ins.src1)
                if ins.src2 == "-": self.env[ins.dst] = -v
                elif ins.src2 == "not": self.env[ins.dst] = not v

            elif ins.op == "PRINT":
                val = self._resolve(ins.src1)
                print(f"  📢 PRINT: {val}")

            elif ins.op == "JMP":
                ip = label_map[ins.dst]

            elif ins.op == "JMP_FALSE":
                cond = self._resolve(ins.src1)
                if not cond:
                    ip = label_map[ins.dst]

            elif ins.op == "CALL" or ins.op == "CALL_EXPR":
                result = self._call_task(ins.src1)
                if ins.op == "CALL_EXPR" and ins.dst:
                    self.env[ins.dst] = result

            elif ins.op == "RETURN":
                self.return_val = self._resolve(ins.src1)
                break

            else:
                raise RuntimeError_(f"Unknown IR opcode '{ins.op}'")

    def _call_task(self, task_name: str):
        if task_name not in self.tasks:
            raise RuntimeError_(f"Task '{task_name}' not found")
        saved_ret = self.return_val
        self.return_val = None
        self._run(self.tasks[task_name])
        result = self.return_val
        self.return_val = saved_ret
        return result

    def _resolve(self, key) -> Any:
        if isinstance(key, (int, float)): return key
        if isinstance(key, str) and key in self.env: return self.env[key]
        return key

    def _apply_op(self, a, b, op):
        if op == "+":  return a + b
        if op == "-":  return a - b
        if op == "*":  return a * b
        if op == "/":  return a / b
        if op == "==": return a == b
        if op == "!=": return a != b
        if op == "<":  return a < b
        if op == ">":  return a > b
        if op == "<=": return a <= b
        if op == ">=": return a >= b
        if op == "and": return a and b
        if op == "or":  return a or b
        raise RuntimeError_(f"Unknown operator '{op}'")


# ══════════════════════════════════════════
# MAIN DRIVER
# ══════════════════════════════════════════

def compile_source(source: str, verbose: bool = False) -> dict:
    """Compile a .story source string and return the animation JSON as a dict."""
    lexer = Lexer(source)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    ast = parser.parse()
    sem = SemanticAnalyser()
    sem.analyse(ast)
    irgen = IRGenerator()
    ir = irgen.generate(ast)
    optimizer = IROptimizer(verbose=verbose)
    ir_opt = optimizer.run(ir)
    codegen = CodeGenerator()
    return codegen.execute(ir_opt)


def compile_file(filepath: str, output_file: Optional[str] = None, verbose: bool = False):
    DIVIDER = "═" * 56

    print(f"\n{'Parsia v1.0':^56}")
    print(DIVIDER)

    with open(filepath) as f:
        source = f.read()

    # ── Phase 1: Lexing ─────────────────────────────────────
    print("\n▶ Phase 1: Lexical Analysis")
    lexer = Lexer(source)
    tokens = lexer.tokenize()
    if verbose:
        for tok in tokens[:30]:
            print(f"   {tok}")
        if len(tokens) > 30:
            print(f"   ... ({len(tokens)} tokens total)")
    else:
        print(f"   Produced {len(tokens)} tokens ✓")

    # ── Phase 2-3: Parsing ──────────────────────────────────
    print("\n▶ Phase 2-3: Parsing (AST construction)")
    parser = Parser(tokens)
    ast = parser.parse()
    print(f"   AST root has {len(ast.body)} top-level nodes ✓")

    # ── Phase 4: Semantic Analysis ──────────────────────────
    print("\n▶ Phase 4: Semantic Analysis")
    sem = SemanticAnalyser()
    sem.analyse(ast)
    if sem.warnings:
        for w in sem.warnings:
            print(f"   ⚠️  {w}")
    print(f"   {len(sem.characters)} character(s), {len(sem.tasks)} task(s), {len(sem.variables)} variable(s) ✓")

    # ── Phase 5: IR Generation ──────────────────────────────
    print("\n▶ Phase 5: IR Generation (Three-Address Code)")
    irgen = IRGenerator()
    ir = irgen.generate(ast)
    print(f"   {len(ir)} IR instructions generated ✓")
    if verbose:
        print("   --- IR ---")
        for ins in ir:
            print(f"   {ins}")

    # ── Phase 6: Optimization ───────────────────────────────
    print("\n▶ Phase 6: Optimization")
    optimizer = IROptimizer(verbose=True)
    ir_opt = optimizer.run(ir)
    print(f"   {len(ir)} → {len(ir_opt)} instructions after optimization ✓")
    if verbose:
        print("   --- Optimized IR ---")
        for ins in ir_opt:
            print(f"   {ins}")

    # ── Phase 7: Code Generation / Execution ────────────────
    print("\n▶ Phase 7: Code Generation & Execution")
    codegen = CodeGenerator()
    output = codegen.execute(ir_opt)

    # ── Output ───────────────────────────────────────────────
    json_out = json.dumps(output, indent=2)
    if output_file:
        with open(output_file, "w") as f:
            f.write(json_out)
        print(f"\n✅ Animation JSON saved to: {output_file}")
    else:
        print("\n" + DIVIDER)
        print("📋 GENERATED ANIMATION JSON:")
        print(DIVIDER)
        print(json_out)

    print(f"\n{'Compilation successful! 🎉':^56}")
    print(DIVIDER)
    return output


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Parsia v1.0")
    ap.add_argument("script",  help="Path to .story script file")
    ap.add_argument("-o", "--output", help="Output JSON file", default=None)
    ap.add_argument("-v", "--verbose", action="store_true", help="Print tokens and IR")
    args = ap.parse_args()
    compile_file(args.script, args.output, args.verbose)


if __name__ == "__main__":
    main()
