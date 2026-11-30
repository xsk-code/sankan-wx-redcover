# 贡献指南 (Contributing Guide)

欢迎参与 **三看·微信红包封面助手 (`sankan-wx-redcover`)** 的共建！无论是新增纯脚本动效预设、扩展分层提示词风格、修复跨平台兼容性问题，还是在微信开放平台更新规格时及时反馈坐标变化，都非常欢迎提交 Issue 或 Pull Request。

---

## 本地开发环境

### 依赖要求
- Python `>= 3.10`
- 推荐使用 [`uv`](https://docs.astral.sh/uv/)，也可以用标准虚拟环境 + `pip`
- 如需测试动态视频（`quick-video` / `transcode-video` / `preview --mp4-out`），请安装 `ffmpeg`（附带 `ffprobe`）
- Linux 环境如需预览图正确渲染中文，请安装中文字体（例如 Ubuntu/Debian：`sudo apt-get install -y fonts-noto-cjk`）

### 安装与运行测试

```bash
# 克隆指定发行版本仓库
git clone --branch v1.4.2 --depth 1 https://github.com/xsk-code/sankan-wx-redcover.git
cd sankan-wx-redcover

# 方式 A：使用 uv 运行全部测试（锁定精确依赖版本，无需手动创建 venv）
uv run --with pillow==11.3.0 --with numpy==2.2.6 python -m unittest discover -s tests -v

# 方式 B：使用 venv + pip
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

---

## 欢迎贡献的方向

1. **微信官方规范同步**：当 `cover.weixin.qq.com` 调整尺寸、大小上限、帧率、码率或禁区坐标时，同步更新 `toolkit/specs.py`、`toolkit/validator.py` 与 `references/wechat-spec.md`。
2. **纯本地动效预设**：在 `toolkit/motion_ops.py` 新增新的 `animate-pendant --motion` 或 `quick-video --preset` 效果（须保证无缝首尾循环、禁区 100% 透明、底图稳固无抖动）。
3. **分层提示词风格**：在 `toolkit/image_ops.py` 与 `references/prompt-playbook.md` 新增更多高视觉冲击风格范式。
4. **文档、样例与跨平台修复**：改进 Windows / Linux 体验、补全测试覆盖或修复边界 Case。

---

## 提交 PR 前检查清单

- [ ] **保持代码与文档一致**：新增子命令/参数/预设时，同步更新 `SKILL.md`、`references/` 与 `tests/`。
- [ ] **全部测试通过**：运行 `unittest` 全部绿灯，无新增未处理异常。
- [ ] **零隐私与零大文件污染**：严禁提交个人隐私截图、API Key 或超过数 MB 的临时渲染产物。
- [ ] **尊重版权与合规**：不要提交无授权第三方商业插画、字体文件或受版权保护的品牌素材（参考 [NOTICE](NOTICE)）。
- [ ] **清晰的 Commit 规范**：建议使用 Conventional Commits（如 `feat:`、`fix:`、`docs:`、`test:`、`chore:`）。
