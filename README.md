# ExoKomodo Workspace

Umbrella git-submodule workspace pinning every active engineering repository under
[ExoKomodo](https://github.com/exokomodo).

## Submodules

| Path         | Repository                                                   | Purpose                                                    |
| ------------ | ------------------------------------------------------------ | ---------------------------------------------------------- |
| `summa/`     | [exokomodo/summa](https://github.com/exokomodo/summa)        | C23 headers (`dron`, `spirv`, `scheme`), `komodo`, `bred`, `daybreak` |
| `rhema/`     | [exokomodo/rhema](https://github.com/exokomodo/rhema)        | Common Lisp Datalog, rollback, DRON, Obsidian, Clython, MCP |
| `clython/`   | [exokomodo/clython](https://github.com/exokomodo/clython)    | Python syntax bridge inside Common Lisp                    |
| `arcade/`    | [exokomodo/arcade](https://github.com/exokomodo/arcade)      | Playable games (`rogue-type` LÖVE2D + `komodo-demo`)       |
| `templates/` | [exokomodo/templates](https://github.com/exokomodo/templates)| Multi-language project templates + scaffolder              |
| `skills/`    | [exokomodo/skills](https://github.com/exokomodo/skills)      | Reusable AI agent skills and plugins                       |
| `exokomodo.com/` | [exokomodo/exokomodo.com](https://github.com/exokomodo/exokomodo.com) | `.NET 10` Blazor WebAssembly site + custom C# P5 wrapper   |

## Usage

```sh
git clone --recurse-submodules https://github.com/exokomodo/workspace.git
cd workspace

# Or initialize / update submodules later
make init
make update

# Run tests
make test-rhema
make test-summa
make test-all
```
