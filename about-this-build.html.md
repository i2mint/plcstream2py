# About this build

This documentation was built on **2026-12-24 09:54 UTC** from commit 82cfb6a on branch master, for **plcstream2py 0.0.7** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.7) is behind the latest release on PyPI (0.0.8): `pip install plcstream2py` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 82cfb6a35c36d427e372265659162351113911ac |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/plcstream2py   |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/plcstream2py                                                           |
| Run          | 51559884034                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 82cfb6a35c36d427e372265659162351113911ac (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.32  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                           |
|---------------|---------------------------|
| theme         | auto (Sphinx theme furo)  |
| accent        | #753c86                   |
| api_generator | autosummary               |
| ignore        | tests/, scrap/, examples/ |
| agent_outputs | true                      |
| aggregates    | md                        |
| ai_artifacts  | true                      |

## Package on PyPI

Latest release: 0.0.8, newer than the documented version (0.0.7).

## Reproduce

```bash
git clone https://github.com/i2mint/plcstream2py && cd plcstream2py
git checkout 82cfb6a35c36d427e372265659162351113911ac
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
