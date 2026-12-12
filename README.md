# PARSIA v1.0 — Script to Scene Engine

**Parsia** is a compiler and animation studio that transforms human-readable `.story` scripts into structured JSON animation sequences, rendered in a browser-based 2.5D/3D workspace.

---

## Architecture

### 1. Python Compiler (`story_compiler.py`)
A 7-phase, zero-dependency Python compilation pipeline that converts `.story` scripts into validated animation JSON:
1. **Lexical Analysis (`Lexer`)** — Tokenizes `.story` source with Python-style `INDENT`/`DEDENT` scoping.
2. **Parsing (`Parser`)** — Recursive-descent parser generating a structured AST.
3. **Semantic Analysis (`SemanticAnalyser`)** — Validates declarations, types, and character stage-presence rules (characters cannot act before `ENTER` or after `EXIT`).
4. **IR Generation (`IRGenerator`)** — Lowers the AST to Three-Address Code (`IRInstr`) and hoists `task` bodies to the front.
5. **Optimization (`IROptimizer`)** — Performs constant folding, dead store elimination, and peephole optimizations.
6. **Code Generation (`CodeGenerator`)** — Executes the IR to emit the final Parsia Animation JSON specification.

### 2. Animation Studio (`index.html`, `script.js`)
A browser-based PWA workspace (`manifest.json`, `sw.js`) featuring:
- **In-Browser Compiler & Editor** — Write, compile, and run `.story` scripts directly in the browser.
- **2.5D Procedural Stage** — Dynamic canvas environments (`Forest`, `City`, `Castle`, etc.) with articulated characters, dialogue bubbles, emotes, and GIF export (`gif.js`).
- **3D Skeletal Prototype (`src/components/`)** — React Three Fiber + GSAP skeletal character renderer (`ParsiaScene.tsx`, `SkeletalCharacter.tsx`).

### 3. Backend API (`api/main.py`)
FastAPI service (configured for Vercel via `vercel.json`) providing:
- `POST /compile` — Compiles `.story` source into animation JSON.
- `POST /translate` & `POST /translate-and-compile` — Translates plain-English stories into Parsia DSL using Google Gemini (`api/translator.py`).
- `POST /generate-assets` — Generates scene backgrounds and character sprites via Hugging Face Stable Diffusion (`api/asset_generator.py`).
- `/auth/*`, `/feedback`, `/report`, `/checkout` — SQLite-backed user auth/OTP, feedback, issue reporting, and Stripe checkout (`api/auth.py`).

---

## Getting Started

### Prerequisites
- **Python 3.10+** (for the CLI compiler and test suite — no external packages required)
- **FastAPI / Uvicorn** (optional, only needed to run the backend API)
- A modern web browser

### 1. Compile a `.story` Script (CLI)
```bash
# Compile to animation.json
python story_compiler.py story.story -o animation.json

# Verbose mode (prints tokens, AST, IR, and optimization passes)
python story_compiler.py story.story -v

# Print only the AST
python show_ast.py story.story
```

### 2. Run the Test Suite
```bash
python test_edge_cases.py
```
Or run the full demonstration script on Windows PowerShell:
```powershell
.\run_all_tests.ps1
```

### 3. Open the Animation Studio
Open `index.html` in your browser, click **"Enter Studio"**, and either:
- Drag and drop a compiled `.json` file (e.g., `animation.json` or from `examples/`), or
- Write and compile `.story` scripts directly in the studio editor.

### 4. Run the Backend API (Optional)
```bash
pip install -r api/requirements.txt
cp api/.env.example api/.env   # Fill in your API keys
uvicorn api.main:app --reload
```

---

## `.story` Language Reference

```story
SCENE Forest
CHARACTER Hero
CHARACTER Shadow

task greet:
    Hero EMOTE wave
    Hero SAY "The dawn is breaking..."

ENTER Hero
do greet
WAIT 1

ENTER Shadow
Shadow EMOTE angry
Shadow SAY "It is the last dawn you'll see."

let steps = 2
loop steps:
    Hero MOVE LEFT 1
    Shadow MOVE RIGHT 1

if steps > 1:
    Hero EMOTE happy
    Hero SAY "Watch me!"
else:
    Hero EMOTE thinking

EXIT Hero
EXIT Shadow
```

**Supported Keywords & Constructs:**
- **Declarations:** `SCENE <name>`, `CHARACTER <name>`, `task <name>:`
- **Stage Actions:** `ENTER <char>`, `EXIT <char>`, `<char> SAY "<text>"`, `<char> MOVE LEFT|RIGHT|UP|DOWN <steps>`, `<char> EMOTE happy|sad|angry|scared|surprised|thinking|wave|jump`, `WAIT <seconds>`
- **Variables & Control Flow:** `let`, `set`, `if` / `else`, `loop <count>:`, `repeat:` / `until <cond>`, `do <task>`, `return`, `print`

---

## Project Structure
- `story_compiler.py` — 7-phase CLI compiler
- `show_ast.py` — AST inspection utility
- `test_edge_cases.py` — Automated compiler test suite (20 tests)
- `index.html`, `script.js` — Browser Animation Studio & PWA
- `api/` — FastAPI backend, Gemini translator, asset generator, and auth module
- `src/components/` — React Three Fiber skeletal animation components
- `examples/` — Sample `.story` scripts and compiled `.json` outputs
- `demo_*.story` — Sample feature and error-case demonstration scripts
