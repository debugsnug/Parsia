#!/usr/bin/env python3
"""
Quick AST Viewer: Compile a .story file and show ONLY the AST.
Usage: python show_ast.py <story.story>
"""

import sys
from story_compiler import Lexer, Parser

def show_ast(filename: str):
    """Compile a story file and print just the AST."""
    try:
        # Read the source file
        with open(filename, 'r', encoding='utf-8') as f:
            source = f.read()

        # Run Lexer → Parser to get AST
        lexer = Lexer(source)
        tokens = lexer.tokenize()

        parser = Parser(tokens)
        ast = parser.parse()

        # Pretty-print the AST
        print("\n" + "═" * 60)
        print("ABSTRACT SYNTAX TREE (AST)")
        print("═" * 60 + "\n")
        print(ast)
        print("\n" + "═" * 60 + "\n")

    except FileNotFoundError:
        print(f"❌ Error: File '{filename}' not found", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python show_ast.py <story.story>")
        sys.exit(1)

    show_ast(sys.argv[1])
