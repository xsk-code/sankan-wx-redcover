# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.2.0] - 2026-11-28

### Added
- **Universal Pendant Cutout & Layout (`prep-pendant`)**: Pillow>=10-safe black/white/edge auto background removal, `wings_wrap` anti-bare-corner layout with automatic `y=342` top-edge feathering, and clamped `bubble_top` layout.
- **High-Impact Pure-Script Motion (Zero AE / Zero Paid Video Model)**:
  - `animate-pendant` adds `wing_flap` (non-rigid mesh wing flapping), procedural `firework_burst` (`none` + `--static-out` dual output for 3-sided full-width silk fireworks), and `gold_explosion` (3D out-of-frame gold foil burst).
  - `quick-video` adds `burst_gold`, rock-steady full-screen `firework_blast` with subject relighting, and `angel_radiance` volumetric light rays.
- **5 High-Impact Prompt Playbook Styles**: `packaging`, `obsidian_gold`, `peek_interact`, `night_firework`, and `angel_wings`.
- **1080p MP4 Live Preview & 2.4× Bubble Loupe**: Added `--mp4-out` to `preview`, fixed transparent outer-glow backdrop compositing, and added zoomed bubble-pendant inspection panel to the 4-in-1 board.
- **Stricter QA Validation Gates**: Added automated bare-corner warnings and hard-blocking checks for severed edges or unremoved background blocks in pendants.
- **Open-Source Readiness**: Added MIT `LICENSE`, third-party `NOTICE`, `CHANGELOG.md`, `CONTRIBUTING.md`, GitHub issue templates, CLI `--version`, smoke test suite (`tests/`), and GitHub Actions CI.

### Changed
- Calibrated 2026 official open-packet coordinates (`y=98.4%` / `1258px` "開" button center, top text band `y=250~465`, and top corner markers).
- Streamlined `README.md` into a visual-first showcase landing page with direct Agent prompt usage.

## [1.1.0] - 2026-11-27

### Added
- Unified CLI entry point `scripts/hb.py` (PEP 723 zero-setup `uv run`) backed by modular `toolkit/` package (`specs`, `image_ops`, `motion_ops`, `preview_ops`, `validator`, `cli`).
- Official 2026 1:1 UI masks (`assets/masks/`) and alignment guides (`assets/guides/`).
- Full-modality workflow supporting static cover, shaped cover/bubble pendants, 24fps animated pendant ZIP (`animate-pendant`, `pack-sequence`), FFmpeg compliant video transcoding (`transcode-video`), and quick static-to-video generation (`quick-video`).
- 9-modality `validate` preflight scanner and one-click `package` builder for clean `dist/` submission bundles and upload checklists.

### Removed
- Superseded v0 standalone scripts in favor of unified `scripts/hb.py` CLI.

## [1.0.0] - 2026-11-27

### Added
- Initial release of 三看·微信红包封面助手 (`sankan-wx-redcover`) Agent Skill, reference specifications, and `examples/demo-spring-2027` end-to-end sample.
